"""Build the DuckDB warehouse: extract pinned files, load raw tables, run the SQL
models in dependency order, run the data tests, export the marts.

    python -m warehouse.pipeline                     # full build into warehouse/build/
    python -m warehouse.pipeline --raw DIR --db PATH # other locations (tests use this)

Models are plain SQL files in warehouse/models/. A model refers to another with
{{ ref('name') }}; the runner reads those references, orders the models so that
every model runs after the ones it uses, and fails on a cycle. Every model is
materialised as a table, so a rebuild from the same files gives the same tables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

import duckdb
import pandas as pd
import yaml

from .sources import SPLITS, fetch

HERE = Path(__file__).parent
MODELS = HERE / "models"
REF = re.compile(r"\{\{\s*ref\('(\w+)'\)\s*\}\}")
EXPORT = ["mart_data_quality", "mart_label_distribution", "mart_transitions", "mart_dynamics", "mart_leakage", "quarantine_dialogues"]


# ------------------------------------------------------------------ models

def read_models(folder: Path = MODELS) -> dict[str, str]:
    return {p.stem: p.read_text() for p in sorted(folder.glob("*.sql"))}


def dependencies(models: dict[str, str]) -> dict[str, set[str]]:
    deps = {}
    for name, sql in models.items():
        refs = set(REF.findall(sql))
        unknown = refs - models.keys()
        if unknown:
            raise ValueError(f"{name} refers to unknown model(s) {sorted(unknown)}")
        deps[name] = refs
    return deps


def build_order(deps: dict[str, set[str]]) -> list[str]:
    """Topological order (Kahn), alphabetical among ready models so the order is stable."""
    remaining = {k: set(v) for k, v in deps.items()}
    order = []
    while remaining:
        ready = sorted(k for k, v in remaining.items() if not v)
        if not ready:
            raise ValueError(f"dependency cycle among {sorted(remaining)}")
        for k in ready:
            order.append(k)
            del remaining[k]
        for v in remaining.values():
            v.difference_update(ready)
    return order


def compile_sql(sql: str) -> str:
    return REF.sub(lambda m: f"main.{m.group(1)}", sql)


# ------------------------------------------------------------------ load

def load_raw(con: duckdb.DuckDBPyConnection, paths: dict[str, Path]) -> dict[str, int]:
    con.execute("create schema if not exists raw")
    counts = {}
    for kind, table in (("", "dd_text"), ("_emotion", "dd_emotion"), ("_act", "dd_act")):
        rows = []
        for split in SPLITS:
            lines = paths[f"dialogues{kind}_{split}.txt"].read_text(encoding="utf-8").rstrip("\n").split("\n")
            rows += [(split, i, line) for i, line in enumerate(lines)]
        frame = pd.DataFrame(rows, columns=["split", "line_no", "line"]).astype({"line_no": "int32"})
        con.register("incoming", frame)
        con.execute(f"create or replace table raw.{table} as select * from incoming")
        con.unregister("incoming")
        counts[table] = len(rows)
    con.execute("create or replace table raw.predictions as select * from read_csv(?, header = true, "
                "all_varchar = false, nullstr = '\\N')", [str(paths["predictions_test.csv"])])
    counts["predictions"] = con.execute("select count(*) from raw.predictions").fetchone()[0]
    return counts


# ------------------------------------------------------------------ tests

def compile_tests(spec: list[dict]) -> list[dict]:
    """Turn tests.yml into named queries that return failing rows."""
    tests = []
    for block in spec:
        m, sev = block["model"], block.get("severity", "error")
        def add(name, sql):
            tests.append({"model": m, "name": block.get("name", name), "severity": sev, "sql": sql})
        for cols in block.get("unique", []):
            cols = [cols] if isinstance(cols, str) else cols
            c = ", ".join(cols)
            add(f"unique({c})", f"select {c}, count(*) as n from main.{m} group by {c} having count(*) > 1")
        for c in block.get("not_null", []):
            add(f"not_null({c})", f"select * from main.{m} where {c} is null")
        for c, values in block.get("accepted_values", {}).items():
            vals = ", ".join("'" + v.replace("'", "''") + "'" for v in values)
            add(f"accepted_values({c})", f"select {c}, count(*) as n from main.{m} where {c} not in ({vals}) group by {c}")
        if "expression" in block:
            add(f"expression({block['expression']})", f"select * from main.{m} where not ({block['expression']})")
        if "row_count_max" in block:
            add(f"row_count <= {block['row_count_max']}",
                f"select * from main.{m} offset {int(block['row_count_max'])}")
        if "row_count_equals" in block:
            other = block["row_count_equals"]
            add(f"row_count = {other}",
                f"select a.n, b.n from (select count(*) n from main.{m}) a, (select count(*) n from main.{other}) b where a.n <> b.n")
    return tests


def run_tests(con, tests: list[dict]) -> list[dict]:
    results = []
    for t in tests:
        n = con.execute(f"select count(*) from ({t['sql']})").fetchone()[0]
        results.append({"model": t["model"], "test": t["name"], "severity": t["severity"],
                        "failing_rows": int(n), "status": "pass" if n == 0 else ("warn" if t["severity"] == "warn" else "fail")})
    return results


# ------------------------------------------------------------------ build

def table_fingerprint(con, table: str) -> str:
    """Order-independent hash of a table's contents, to check that rebuilds are identical."""
    rows = con.execute(f"select md5(string_agg(h, '' order by h)) from "
                       f"(select md5(cast(t as varchar)) as h from main.{table} t)").fetchone()[0]
    return rows or hashlib.md5(b"").hexdigest()


def build(raw_dir: Path, db_path: Path | str, models_dir: Path = MODELS, tests_file: Path = HERE / "tests.yml",
          verify: bool = True, export_dir: Path | None = None) -> dict:
    timings = {}
    t0 = time.perf_counter()
    paths = fetch(raw_dir, verify=verify) if verify else {p.name: p for p in raw_dir.iterdir()}
    timings["extract_s"] = time.perf_counter() - t0
    if isinstance(db_path, Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if db_path.exists():
            db_path.unlink()
    con = duckdb.connect(str(db_path))
    t0 = time.perf_counter()
    raw_counts = load_raw(con, paths)
    timings["load_s"] = time.perf_counter() - t0

    models = read_models(models_dir)
    order = build_order(dependencies(models))
    model_s, rows = {}, {}
    for name in order:
        t0 = time.perf_counter()
        con.execute(f"create or replace table main.{name} as {compile_sql(models[name])}")
        model_s[name] = round(time.perf_counter() - t0, 4)
        rows[name] = con.execute(f"select count(*) from main.{name}").fetchone()[0]
    timings["transform_s"] = sum(model_s.values())

    t0 = time.perf_counter()
    tests = run_tests(con, compile_tests(yaml.safe_load(tests_file.read_text())))
    timings["test_s"] = time.perf_counter() - t0

    report = {"raw_rows": raw_counts, "build_order": order, "model_rows": rows, "model_seconds": model_s,
              "timings_s": {k: round(v, 3) for k, v in timings.items()}, "tests": tests,
              "fingerprints": {n: table_fingerprint(con, n) for n in order}}
    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        for name in EXPORT:
            con.execute(f"copy (select * from main.{name}) to '{export_dir / (name + '.csv')}' (header, delimiter ',')")
    report["con"] = con
    failed = [t for t in tests if t["status"] == "fail"]
    if failed:
        raise RuntimeError(f"{len(failed)} data test(s) failed: {[(t['model'], t['test']) for t in failed]}")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=HERE / "data")
    ap.add_argument("--db", type=Path, default=HERE / "build" / "warehouse.duckdb")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    args = ap.parse_args()
    t0 = time.perf_counter()
    report = build(args.raw, args.db, export_dir=args.out)
    report.pop("con").close()
    report["total_s"] = round(time.perf_counter() - t0, 3)
    (args.out / "run_report.json").write_text(json.dumps(report, indent=2) + "\n")
    for t in report["tests"]:
        print(f"{t['status']:>4}  {t['model']}: {t['test']}  ({t['failing_rows']} rows)")
    print(json.dumps({k: report[k] for k in ("raw_rows", "model_rows", "timings_s", "total_s")}, indent=2))


if __name__ == "__main__":
    main()

"""The warehouse build split into small steps, so an orchestrator can run them one by one.

pipeline.build() runs everything in one call. Here each step works on a DuckDB file on disk
and can run in its own process: extract, load, one step per SQL model, the data tests of one
model, export. dags/warehouse_dag.py turns these into an Airflow DAG whose task graph is the
SQL dependency graph, with every model's tests between it and the models that use it.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import yaml

from .pipeline import (EXPORT, HERE, MODELS, build_order, compile_sql, compile_tests, dependencies,
                       load_raw, read_models, run_tests, table_fingerprint)
from .sources import fetch


def plan(models_dir: Path = MODELS, tests_file: Path = HERE / "tests.yml") -> dict:
    """Models, their dependencies, and which models have data tests (error severity blocks)."""
    models = read_models(models_dir)
    deps = dependencies(models)
    tests = compile_tests(yaml.safe_load(tests_file.read_text()))
    tested = sorted({t["model"] for t in tests})
    return {"order": build_order(deps), "deps": {k: sorted(v) for k, v in deps.items()}, "tested": tested}


def extract(raw_dir: Path, verify: bool = True) -> list[str]:
    """Download missing files; with verify, every file must match its pinned SHA-256."""
    if not verify:
        return sorted(p.name for p in Path(raw_dir).iterdir())
    return sorted(fetch(Path(raw_dir)))


def load(raw_dir: Path, db_path: Path) -> dict:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    raw_dir = Path(raw_dir)
    with duckdb.connect(str(db_path)) as con:
        return load_raw(con, {p.name: p for p in raw_dir.iterdir()})


def build_model(name: str, db_path: Path, models_dir: Path = MODELS) -> int:
    sql = (Path(models_dir) / f"{name}.sql").read_text()
    with duckdb.connect(str(db_path)) as con:
        con.execute(f"create or replace table main.{name} as {compile_sql(sql)}")
        return con.execute(f"select count(*) from main.{name}").fetchone()[0]


def check_model(name: str, db_path: Path, tests_file: Path = HERE / "tests.yml") -> list[dict]:
    """Run the data tests of one model. Raises if an error-severity test fails."""
    tests = [t for t in compile_tests(yaml.safe_load(Path(tests_file).read_text())) if t["model"] == name]
    with duckdb.connect(str(db_path), read_only=True) as con:
        results = run_tests(con, tests)
    failed = [r for r in results if r["status"] == "fail"]
    if failed:
        raise RuntimeError(f"{name}: {len(failed)} data test(s) failed: {[r['test'] for r in failed]}")
    return results


def export(db_path: Path, out_dir: Path, names: list[str] = EXPORT) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path), read_only=True) as con:
        for n in names:
            con.execute(f"copy (select * from main.{n}) to '{out_dir / (n + '.csv')}' (header, delimiter ',')")
        return {n: table_fingerprint(con, n) for n in names}


def fingerprints(db_path: Path) -> dict:
    with duckdb.connect(str(db_path), read_only=True) as con:
        names = [r[0] for r in con.execute(
            "select table_name from information_schema.tables where table_schema = 'main' order by 1").fetchall()]
        return {n: table_fingerprint(con, n) for n in names}


def write_json(obj, path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2) + "\n")

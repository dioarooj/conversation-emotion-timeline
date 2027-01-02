"""Run the warehouse on Google BigQuery and check it against the DuckDB build.

    pip install google-cloud-bigquery pyarrow db-dtypes
    python -m warehouse.pipeline                               # local DuckDB build (the reference)
    python -m warehouse.bigquery --project YOUR_PROJECT        # same models in BigQuery

Works in the free BigQuery sandbox (no billing): it only uses load jobs and
CREATE TABLE ... AS SELECT, no streaming inserts. Authentication is Google's default
credentials (for example Cloud Shell, or `gcloud auth application-default login`).

Dialect: a model in models_bigquery/ replaces the DuckDB model of the same name; every other
model runs unchanged. The raw tables are built with the same Python code as the DuckDB build
and uploaded, so both warehouses start from identical rows. At the end every model is
compared with the DuckDB table, row by row, and the data tests run in BigQuery too.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import duckdb
import pandas as pd
import yaml

from .pipeline import EXPORT, HERE, MODELS, REF, build_order, compile_tests, dependencies, load_raw, read_models
from .sources import fetch

BQ_MODELS = HERE / "models_bigquery"


def bigquery_models() -> dict[str, str]:
    models = read_models(MODELS)
    models.update(read_models(BQ_MODELS))
    return models


def compile_bq(sql: str, dataset: str) -> str:
    sql = REF.sub(lambda m: f"`{dataset}.{m.group(1)}`", sql)
    return re.sub(r"\braw\.(\w+)", lambda m: f"`{dataset}.raw_{m.group(1)}`", sql)


def compile_test_bq(sql: str, dataset: str) -> str:
    sql = re.sub(r"\bmain\.(\w+)", lambda m: f"`{dataset}.{m.group(1)}`", sql)
    # BigQuery needs a LIMIT before OFFSET
    return re.sub(r"\boffset (\d+)$", r"limit 9223372036854775807 offset \1", sql.strip())


def raw_frames(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """The raw tables exactly as the DuckDB build loads them."""
    con = duckdb.connect()
    load_raw(con, fetch(raw_dir))
    names = [r[0] for r in con.execute(
        "select table_name from information_schema.tables where table_schema = 'raw'").fetchall()]
    return {n: con.execute(f"select * from raw.{n}").df() for n in names}


def canonical(df: pd.DataFrame) -> pd.DataFrame:
    """Same columns, rows sorted, arrays as tuples, floats rounded: comparable across engines."""
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object and len(df) and hasattr(df[c].iloc[0], "__len__") and not isinstance(df[c].iloc[0], str):
            # numpy scalars print as np.int32(1) vs np.int64(1): compare plain Python values
            df[c] = df[c].map(lambda v: tuple(x.item() if hasattr(x, "item") else x for x in v) if v is not None else ())
        elif pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].round(9)
        elif pd.api.types.is_integer_dtype(df[c]) or str(df[c].dtype) == "Int64":
            df[c] = df[c].astype("float64")
        elif pd.api.types.is_bool_dtype(df[c]) or str(df[c].dtype) == "boolean":
            df[c] = df[c].astype(object)
    df = df[sorted(df.columns)]
    return df.sort_values(list(df.columns)).reset_index(drop=True)


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    a, b = canonical(a), canonical(b)
    if list(a.columns) != list(b.columns):
        return {"equal": False, "why": f"columns {list(a.columns)} vs {list(b.columns)}"}
    if len(a) != len(b):
        return {"equal": False, "why": f"rows {len(a)} vs {len(b)}"}
    diff = [c for c in a.columns if not a[c].astype(str).equals(b[c].astype(str))]
    return {"equal": not diff, "rows": len(a), **({"columns_differ": diff} if diff else {})}


def main() -> None:
    from google.cloud import bigquery

    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--dataset", default="emotion_warehouse")
    ap.add_argument("--location", default="EU")
    ap.add_argument("--raw", type=Path, default=HERE / "data")
    ap.add_argument("--duckdb", type=Path, default=HERE / "build" / "warehouse.duckdb")
    ap.add_argument("--out", type=Path, default=HERE / "results" / "bigquery_check.json")
    a = ap.parse_args()

    client = bigquery.Client(project=a.project, location=a.location)
    ds = f"{a.project}.{a.dataset}"
    client.create_dataset(bigquery.Dataset(ds), exists_ok=True)
    timings, report = {}, {"project_dataset": f"{a.dataset} ({a.location})"}

    t0 = time.perf_counter()
    for name, frame in raw_frames(a.raw).items():
        job = client.load_table_from_dataframe(
            frame, f"{ds}.raw_{name}", job_config=bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE"))
        job.result()
    timings["load_s"] = round(time.perf_counter() - t0, 2)

    models = bigquery_models()
    order = build_order(dependencies(models))
    model_s, bytes_processed = {}, 0
    for name in order:
        t0 = time.perf_counter()
        job = client.query(f"create or replace table `{ds}.{name}` as\n{compile_bq(models[name], ds)}")
        job.result()
        model_s[name] = round(time.perf_counter() - t0, 2)
        bytes_processed += job.total_bytes_processed or 0
    timings["transform_s"] = round(sum(model_s.values()), 2)

    tests = compile_tests(yaml.safe_load((HERE / "tests.yml").read_text()))
    results = []
    for t in tests:
        n = list(client.query(f"select count(*) as n from ({compile_test_bq(t['sql'], ds)})").result())[0].n
        status = "pass" if n == 0 else ("warn" if t["severity"] == "warn" else "fail")
        results.append({"model": t["model"], "test": t["name"], "failing_rows": n, "status": status})

    local = duckdb.connect(str(a.duckdb), read_only=True)
    checks = {}
    for name in order:
        bq = client.query(f"select * from `{ds}.{name}`").to_dataframe()
        dd = local.execute(f"select * from main.{name}").df()
        checks[name] = compare(bq, dd)

    report.update({
        "models": order, "bigquery_only_sql": sorted(read_models(BQ_MODELS)),
        "timings_s": timings, "model_seconds": model_s, "bytes_processed": int(bytes_processed),
        "tests": {s: sum(r["status"] == s for r in results) for s in ("pass", "warn", "fail")},
        "test_results": results,
        "same_as_duckdb": checks,
        "all_tables_identical": all(c["equal"] for c in checks.values()),
        "exported_marts_identical": all(checks[n]["equal"] for n in EXPORT),
    })
    a.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("timings_s", "tests", "all_tables_identical")}, indent=2))
    print(json.dumps({k: v for k, v in checks.items() if not v["equal"]}, indent=2))


if __name__ == "__main__":
    main()

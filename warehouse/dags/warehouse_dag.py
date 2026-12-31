"""Airflow DAG for the DuckDB warehouse.

The task graph is generated from the SQL models: one task per model, wired by its
{{ ref() }} dependencies. A model with data tests gets a check task right after it, and the
models that use it wait for that check, so bad data stops where it is found while unrelated
branches of the warehouse still build. Retries cover the downloads.

    export AIRFLOW_HOME=/tmp/airflow AIRFLOW__CORE__DAGS_FOLDER=$PWD/warehouse/dags
    airflow dags test emotion_warehouse
Settings (environment): WAREHOUSE_RAW, WAREHOUSE_DB, WAREHOUSE_OUT, WAREHOUSE_VERIFY=0 to skip
the pinned hashes (for files that are meant to change).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow.sdk import DAG, task

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from warehouse import steps  # noqa: E402
from warehouse.pipeline import EXPORT  # noqa: E402

RAW = Path(os.environ.get("WAREHOUSE_RAW", ROOT / "warehouse" / "data"))
DB = Path(os.environ.get("WAREHOUSE_DB", ROOT / "warehouse" / "build" / "airflow.duckdb"))
VERIFY = os.environ.get("WAREHOUSE_VERIFY", "1") != "0"
OUT = Path(os.environ.get("WAREHOUSE_OUT", ROOT / "warehouse" / "build" / "airflow_results"))

PLAN = steps.plan()

with DAG(
    dag_id="emotion_warehouse",
    description="DailyDialog + model predictions -> DuckDB marts, with data tests as gates",
    schedule="@weekly",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_tasks=1,  # one DuckDB file, one writer at a time
    default_args={"retries": 0},
    tags=["warehouse", "duckdb", "emotion"],
) as dag:

    @task(retries=3, retry_delay=timedelta(seconds=10))
    def extract():
        return steps.extract(RAW, VERIFY)

    @task
    def load(files):
        return steps.load(RAW, DB)

    loaded = load(extract())

    built, gate = {}, {}
    for name in PLAN["order"]:
        b = task(task_id=f"build__{name}")(steps.build_model).override()(name, DB)
        built[name] = b
        parents = [gate[p] for p in PLAN["deps"][name]] or [loaded]
        for p in parents:
            p >> b
        if name in PLAN["tested"]:
            c = task(task_id=f"check__{name}")(steps.check_model)(name, DB)
            b >> c
            gate[name] = c
        else:
            gate[name] = b

    @task
    def export():
        return steps.export(DB, OUT, EXPORT)

    @task
    def fingerprint():
        fp = steps.fingerprints(DB)
        steps.write_json(fp, OUT / "fingerprints.json")
        return fp

    done = export()
    for name in EXPORT:
        gate[name] >> done
    done >> fingerprint()

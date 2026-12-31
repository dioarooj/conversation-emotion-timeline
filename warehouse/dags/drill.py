"""Run the Airflow DAG on clean data and on data with one planted fault, and record task states.

    python -m warehouse.dags.drill            # needs apache-airflow; writes results/airflow_drill.json

Fault: one prediction row whose probabilities no longer sum to 1. With the pinned hashes on,
extract already refuses the changed file (after 3 retries). With them off, as for a source
that is meant to change, the data tests have to catch it. The monolithic
pipeline.build() runs every model first and its tests at the end, so the faulty row is already in
every mart when the build fails. In the DAG, check__stg_predictions
fails, everything that uses the predictions is marked upstream_failed, and the branches that
don't (label distribution, data quality, quarantine) still build.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(raw: Path, work: Path, verify: bool = True) -> dict:
    os.environ.update(WAREHOUSE_RAW=str(raw), WAREHOUSE_DB=str(work / "w.duckdb"), WAREHOUSE_OUT=str(work / "out"),
                      WAREHOUSE_VERIFY="1" if verify else "0")
    sys.modules.pop("warehouse_dag", None)
    sys.path.insert(0, str(Path(__file__).parent))
    import warehouse_dag  # noqa: E402  (reads the settings above at import)
    t0 = time.perf_counter()
    dr = warehouse_dag.dag.test()
    seconds = time.perf_counter() - t0
    states = {ti.task_id: str(ti.state) for ti in dr.get_task_instances()}
    return {"run_state": str(dr.state), "seconds": round(seconds, 2), "tasks": dict(sorted(states.items()))}


def main() -> None:
    from warehouse.sources import fetch
    raw = ROOT / "warehouse" / "data"
    fetch(raw)
    out = {}
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        out["clean"] = run(raw, d / "clean")
        bad = d / "raw_bad"
        shutil.copytree(raw, bad)
        p = bad / "predictions_test.csv"
        lines = p.read_text().splitlines()
        f = lines[1].split(",")
        f[4] = "0.9"
        lines[1] = ",".join(f)
        p.write_text("\n".join(lines) + "\n")
        out["fault_hash_checked"] = run(bad, d / "fault_hash", verify=True)
        out["fault"] = run(bad, d / "fault", verify=False)
    for k, v in out.items():
        counts = {}
        for s in v["tasks"].values():
            counts[s] = counts.get(s, 0) + 1
        v["counts"] = counts
    (ROOT / "warehouse" / "results" / "airflow_drill.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: (v["run_state"], v["counts"]) for k, v in out.items()}, indent=2))
    print({t: s for t, s in out["fault"]["tasks"].items() if s != "success"})
    f = out["fault"]["tasks"]
    ok = (out["clean"]["run_state"] == "success" and out["fault_hash_checked"]["tasks"]["extract"] == "failed"
          and f["check__stg_predictions"] == "failed" and f["build__int_turns_scored"] == "upstream_failed"
          and f["build__mart_label_distribution"] == "success" and f["build__mart_data_quality"] == "success")
    if not ok:
        raise SystemExit("the DAG did not stop the fault where expected")


if __name__ == "__main__":
    main()

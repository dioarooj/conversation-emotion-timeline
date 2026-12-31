"""The step-by-step build gives the same tables as pipeline.build(), and the DAG mirrors the SQL graph."""
import pytest

from warehouse import steps
from warehouse.pipeline import build
from warehouse.test_warehouse import raw  # noqa: F401  (fixture)


def run_steps(raw_dir, db):
    p = steps.plan()
    steps.load(raw_dir, db)
    for name in p["order"]:
        steps.build_model(name, db)
        if name in p["tested"]:
            steps.check_model(name, db)
    return p


def test_steps_match_the_one_shot_build(raw, tmp_path):  # noqa: F811
    raw_dir, _, _ = raw
    ref = build(raw_dir, tmp_path / "ref.duckdb", verify=False)
    ref["con"].close()
    run_steps(raw_dir, tmp_path / "steps.duckdb")
    fp = steps.fingerprints(tmp_path / "steps.duckdb")
    assert fp == ref["fingerprints"]
    out = steps.export(tmp_path / "steps.duckdb", tmp_path / "out")
    assert all((tmp_path / "out" / f"{n}.csv").exists() for n in out)


def test_a_failing_check_raises_for_its_model_only(raw, tmp_path):  # noqa: F811
    raw_dir, _, _ = raw
    p = raw_dir / "predictions_test.csv"
    lines = p.read_text().splitlines()
    f = lines[1].split(",")
    f[4] = "0.9"
    lines[1] = ",".join(f)
    p.write_text("\n".join(lines) + "\n")
    db = tmp_path / "w.duckdb"
    steps.load(raw_dir, db)
    order = steps.plan()["order"]
    for name in order[: order.index("stg_turns") + 1] + ["stg_predictions"]:
        steps.build_model(name, db)
    steps.check_model("stg_turns", db)  # unaffected
    with pytest.raises(RuntimeError, match="stg_predictions"):
        steps.check_model("stg_predictions", db)


def test_plan():
    p = steps.plan()
    assert p["deps"]["int_turns_scored"] == ["int_split_overlap", "stg_predictions", "stg_turns"]
    assert "stg_predictions" in p["tested"] and "mart_leakage" not in p["tested"]


def test_dag_mirrors_the_sql_graph():
    pytest.importorskip("airflow")
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("warehouse_dag", Path(__file__).parent / "dags" / "warehouse_dag.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dag, p = mod.dag, steps.plan()
    ids = set(dag.task_ids)
    assert {f"build__{m}" for m in p["order"]} <= ids and {f"check__{m}" for m in p["tested"]} <= ids
    up = lambda t: dag.get_task(t).upstream_task_ids
    # a model waits for the checks of the models it uses
    assert up("build__int_turns_scored") == {"check__int_split_overlap", "check__stg_predictions", "check__stg_turns"}
    assert up("check__stg_predictions") == {"build__stg_predictions"}
    assert up("build__mart_leakage") == {"check__int_turns_scored"}
    assert up("build__stg_dialogues") == {"load"}

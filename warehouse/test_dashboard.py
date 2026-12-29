"""Dashboard metrics checked against plain Python, and the Streamlit app run headless."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from warehouse import metrics as m
from warehouse.analysis import macro_f1
from warehouse.test_warehouse import raw, run  # noqa: F401  (raw is a fixture)

APP = Path(__file__).with_name("dashboard.py")


@pytest.fixture
def built(raw, tmp_path):  # noqa: F811
    raw_dir, _, _ = raw
    rep = run(raw_dir, tmp_path)
    rep["con"].close()
    report = tmp_path / "run_report.json"
    report.write_text(json.dumps({"tests": rep["tests"]}))
    con = m.connect(tmp_path / "w.duckdb")
    turns = con.execute("select * from int_turns_scored").df()
    yield con, turns, tmp_path / "w.duckdb", report
    con.close()


def subset_rows(turns, subset):
    return {"all": turns, "clean": turns[~turns.in_train], "leaked": turns[turns.in_train]}[subset]


@pytest.mark.parametrize("subset", ["all", "clean", "leaked"])
def test_kpis_and_per_emotion_match_python(built, subset):
    con, turns, _, _ = built
    t = subset_rows(turns, subset)
    k = m.kpis(con, subset)
    assert k["turns"] == len(t) and k["dialogues"] == t.dialog_key.nunique()
    assert k["accuracy"] == pytest.approx((t.gold == t.pred).mean())
    assert k["macro_f1_emotions"] == pytest.approx(macro_f1(t.gold.to_numpy(), t.pred.to_numpy()))
    assert k["pred_emotional_share"] == pytest.approx((t.pred != "neutral").mean())
    per = m.per_emotion(con, subset).set_index("label")
    assert list(per.index) == m.LABELS
    for label in m.LABELS:
        tp = ((t.pred == label) & (t.gold == label)).sum()
        assert per.loc[label, "support"] == (t.gold == label).sum()
        assert per.loc[label, "predicted"] == (t.pred == label).sum()
        if (t.pred == label).any():
            assert per.loc[label, "precision"] == pytest.approx(tp / (t.pred == label).sum())


def test_clean_macro_f1_equals_the_leakage_mart(built):
    con, _, _, _ = built
    mart = dict(con.execute("select in_train, macro_f1_emotions from mart_leakage").fetchall())
    assert m.kpis(con, "clean")["macro_f1_emotions"] == pytest.approx(mart[False])
    assert m.kpis(con, "leaked")["macro_f1_emotions"] == pytest.approx(mart[True])


def test_confusion_and_calibration(built):
    con, turns, _, _ = built
    conf = m.confusion(con)
    assert len(conf) == 49 and conf.n.sum() == len(turns)
    expected = pd.crosstab(turns.gold, turns.pred)
    for (g, p), n in expected.stack().items():
        assert conf.query("gold == @g and pred == @p").n.item() == n
    shares = conf.groupby("gold").row_share.sum().dropna()
    assert np.allclose(shares, 1.0)

    cal = m.calibration(con, bins=10)
    assert cal.turns.sum() == len(turns)
    top = turns[[f"p_{l}" for l in m.LABELS]].max(axis=1)
    hit = (turns.gold == turns.pred).astype(float)
    b = np.minimum(np.floor(top * 10), 9)
    ece = sum(len(g) / len(turns) * abs(top[g.index].mean() - g.mean()) for _, g in hit.groupby(b))
    assert m.expected_calibration_error(cal) == pytest.approx(ece)


def test_threshold_sweep(built):
    con, turns, _, _ = built
    sweep = m.neutral_threshold_sweep(con, thresholds=[0.0, 0.3, 0.6, 0.9, 1.01])
    k = m.kpis(con)
    assert sweep.macro_f1_emotions[0] == pytest.approx(k["macro_f1_emotions"])
    assert sweep.accuracy[0] == pytest.approx(k["accuracy"])
    assert sweep.pred_emotional_share.is_monotonic_decreasing
    assert sweep.pred_emotional_share.iloc[-1] == 0.0  # nothing reaches p >= 1.01
    # t = 0.6 by hand
    p_pred = turns.apply(lambda r: r[f"p_{r.pred}"], axis=1)
    pred = turns.pred.where((turns.pred != "neutral") & (p_pred >= 0.6), "neutral")
    assert sweep.macro_f1_emotions[2] == pytest.approx(macro_f1(turns.gold.to_numpy(), pred.to_numpy()))


def test_threshold_cross_validation(built):
    con, _, _, _ = built
    a = m.threshold_cross_validation(con, repeats=3, thresholds=[0.0, 0.5])
    assert a == m.threshold_cross_validation(con, repeats=3, thresholds=[0.0, 0.5])  # seeded
    assert a["splits"] == 6 and 0 <= a["share_positive"] <= 1
    # with only t = 0 to choose from there is never a gain
    assert m.threshold_cross_validation(con, repeats=2, thresholds=[0.0])["mean_gain"] == 0.0


def test_dialogues_and_timeline(built):
    con, turns, _, _ = built
    d = m.dialogues(con)
    assert d.turns.sum() == len(turns) and d.dialog_key.is_unique
    key = d.dialog_key[0]
    tl = m.timeline(con, key)
    assert list(tl.turn) == sorted(turns[turns.dialog_key == key].turn)
    with pytest.raises(ValueError, match="subset"):
        m.kpis(con, "everything")


def test_dashboard_runs_and_reacts(built, monkeypatch):
    from streamlit.testing.v1 import AppTest
    con, turns, db, report = built
    monkeypatch.setenv("WAREHOUSE_DB", str(db))
    monkeypatch.setenv("WAREHOUSE_REPORT", str(report))
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    metrics = {x.label: x.value for x in at.metric}
    assert metrics["Turns"] == f"{len(turns):,}"
    assert metrics["Failed"] == "0"
    at.segmented_control(key="subset").set_value("clean").run()
    assert not at.exception
    assert at.metric[1].value == f"{(~turns.in_train).sum():,}"
    at.slider(key="threshold").set_value(0.5).run()
    at.radio(key="sort").set_value("Lowest accuracy").run()
    assert not at.exception


def test_dashboard_without_a_warehouse(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("WAREHOUSE_DB", str(tmp_path / "missing.duckdb"))
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert at.error and "Build it first" in at.error[0].value

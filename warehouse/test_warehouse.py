"""Tests for the DuckDB warehouse on small synthetic files (no downloads)."""
import sys
from pathlib import Path

import numpy as np
import pytest

from warehouse.analysis import macro_f1
from warehouse.pipeline import build, build_order, compile_tests, dependencies, read_models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
from dynamics import LABELS, intensity, lag_pairs, one_hot, pearson, valence  # noqa: E402

CODES = {l: i for i, l in enumerate(LABELS)}


def write_split(raw, split, dialogues):
    """dialogues: list of (turn texts, emotion labels, act codes)."""
    (raw / f"dialogues_{split}.txt").write_text(
        "\n".join(" __eou__ ".join(t) + " __eou__ " for t, _, _ in dialogues) + "\n", encoding="utf-8")
    (raw / f"dialogues_emotion_{split}.txt").write_text(
        "\n".join(" ".join(str(CODES[l]) for l in e) + " " for _, e, _ in dialogues) + "\n")
    (raw / f"dialogues_act_{split}.txt").write_text(
        "\n".join(" ".join(str(a) for a in acts) + " " for _, _, acts in dialogues) + "\n")


def random_dialogue(rng, i, n=None):
    n = n or int(rng.integers(3, 9))
    labels = [LABELS[j] for j in rng.choice(7, n, p=[.6, .05, .03, .03, .19, .05, .05])]
    return [f"dialogue {i} turn {t} words" for t in range(n)], labels, list(rng.integers(1, 5, n))


@pytest.fixture
def raw(tmp_path):
    rng = np.random.default_rng(0)
    train = [random_dialogue(rng, i) for i in range(20)]
    train.append((["a", "b", "c"], ["joy", "neutral"], [1, 2]))  # broken: 3 turns, 2 labels
    test = [random_dialogue(rng, 100 + i) for i in range(60)]
    test[0] = train[3]  # an exact copy of a training dialogue
    write_split(tmp_path, "train", train)
    write_split(tmp_path, "validation", [random_dialogue(rng, 900)])
    write_split(tmp_path, "test", test)
    rows = ["dialog_id,turn,gold,pred," + ",".join(f"p_{l}" for l in LABELS) + ",context,text"]
    probs = {}
    for d, (turns, labels, _) in enumerate(test):
        for t, (u, g) in enumerate(zip(turns, labels)):
            p = rng.dirichlet(np.ones(7) * 0.5)
            probs[(d, t)] = p
            rows.append(f"{d},{t},{g},{LABELS[p.argmax()]}," + ",".join(f"{x:.10f}" for x in p) + f',"","{u}"')
    (tmp_path / "predictions_test.csv").write_text("\n".join(rows) + "\n")
    return tmp_path, test, probs


def run(raw_dir, tmp_path):
    return build(raw_dir, tmp_path / "w.duckdb", verify=False)


def test_turns_quarantine_and_overlap(raw, tmp_path):
    raw_dir, test, _ = raw
    rep = run(raw_dir, tmp_path)
    con = rep["con"]
    q = con.execute("select split, reason from quarantine_dialogues").fetchall()
    assert q == [("train", "turn count differs from emotion labels")]
    assert rep["model_rows"]["stg_turns"] == con.execute("select sum(len(turns)) from stg_dialogues "
                                                         "where dialog_key not in (select dialog_key from quarantine_dialogues)").fetchone()[0]
    assert con.execute("select count(*) from int_split_overlap where in_train").fetchone()[0] == 1
    assert con.execute("select in_train from int_split_overlap where dialog_key = 'test-00000'").fetchone()[0]
    status = {t["test"]: t["status"] for t in rep["tests"]}
    assert status["no test or validation dialogue also in train"] == "warn"
    assert status["row_count <= 0"] == "warn"
    assert all(s in ("pass", "warn") for s in status.values())


def test_sql_dynamics_match_the_python_research_code(raw, tmp_path):
    raw_dir, test, probs = raw
    con = run(raw_dir, tmp_path)["con"]
    sql = {(m, k, s): (r, w) for m, s, k, r, w, _ in con.execute("select * from mart_dynamics").fetchall()}
    for measure, f in (("valence", valence), ("intensity", intensity)):
        for source in ("gold", "soft", "hard"):
            for kind, name in (("cross", "contagion"), ("self", "inertia")):
                for within in (False, True):
                    pairs = []
                    for d, (turns, labels, _) in enumerate(test):
                        soft = np.array([probs[(d, t)] for t in range(len(turns))])
                        p = {"gold": one_hot(labels), "soft": soft, "hard": one_hot([LABELS[i] for i in soft.argmax(1)])}[source]
                        x = f(p)
                        x = x - x.mean() if within else x
                        pairs += lag_pairs(["A" if t % 2 == 0 else "B" for t in range(len(turns))], x, kind)
                    expected = pearson(pairs)
                    got = sql[(measure, name, source)][1 if within else 0]
                    assert got == pytest.approx(expected, abs=1e-6), (measure, source, kind, within)


def test_rebuild_is_identical(raw, tmp_path):
    raw_dir, _, _ = raw
    a = build(raw_dir, tmp_path / "a.duckdb", verify=False)
    b = build(raw_dir, tmp_path / "b.duckdb", verify=False)
    assert a["fingerprints"] == b["fingerprints"]


def test_a_failing_data_test_stops_the_build(raw, tmp_path):
    raw_dir, _, _ = raw
    p = raw_dir / "predictions_test.csv"
    lines = p.read_text().splitlines()
    f = lines[1].split(",")
    f[4] = "0.9"  # probabilities no longer sum to 1
    lines[1] = ",".join(f)
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(RuntimeError, match="stg_predictions"):
        run(raw_dir, tmp_path)


def test_build_order_and_cycles():
    order = build_order(dependencies(read_models()))
    assert order.index("stg_dialogues") < order.index("stg_turns") < order.index("int_turns_scored") < order.index("mart_dynamics")
    with pytest.raises(ValueError, match="cycle"):
        build_order({"a": {"b"}, "b": {"a"}, "c": set()})
    with pytest.raises(ValueError, match="unknown"):
        dependencies({"a": "select * from {{ ref('missing') }}"})


def test_compiled_tests():
    t = compile_tests([{"model": "m", "unique": [["a", "b"]], "accepted_values": {"x": ["it's"]}}])
    assert "group by a, b having count(*) > 1" in t[0]["sql"]
    assert "'it''s'" in t[1]["sql"]


def test_macro_f1():
    g = np.array(["joy", "joy", "anger", "neutral"])
    p = np.array(["joy", "neutral", "anger", "joy"])
    # joy: tp1 fp1 fn1 -> 0.5; anger: 1.0; others 0
    assert macro_f1(g, p) == pytest.approx((0.5 + 1.0) / 6)

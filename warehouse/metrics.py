"""Metric definitions for the dashboard: one place where each number is defined in SQL.

Every function takes an open DuckDB connection to the warehouse and a subset of the test
dialogues ("all", "clean" = not also in train, "leaked" = verbatim in train) and returns a
pandas DataFrame. The dashboard only calls these functions, and the tests check them against
independent Python computations, so a number on the dashboard means the same thing everywhere.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

LABELS = ["neutral", "anger", "disgust", "fear", "joy", "sadness", "surprise"]
EMOTIONS = LABELS[1:]
SUBSETS = {"all": "true", "clean": "not in_train", "leaked": "in_train"}


def _where(subset: str) -> str:
    if subset not in SUBSETS:
        raise ValueError(f"subset must be one of {sorted(SUBSETS)}, got {subset!r}")
    return SUBSETS[subset]


def connect(db_path: Path | str) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path), read_only=True)


def kpis(con, subset: str = "all") -> dict:
    """Headline numbers: size, accuracy, macro-F1 over the six emotions, emotional share."""
    w = _where(subset)
    row = con.execute(f"""
        select count(distinct dialog_key), count(*),
               avg(case when pred = gold then 1.0 else 0.0 end),
               avg(case when gold <> 'neutral' then 1.0 else 0.0 end),
               avg(case when pred <> 'neutral' then 1.0 else 0.0 end)
        from int_turns_scored where {w}""").fetchone()
    per = per_emotion(con, subset)
    f1 = float(per.loc[per.label.isin(EMOTIONS), "f1"].mean()) if row[1] else float("nan")
    return {"dialogues": int(row[0]), "turns": int(row[1]), "accuracy": row[2],
            "macro_f1_emotions": f1, "gold_emotional_share": row[3], "pred_emotional_share": row[4]}


def per_emotion(con, subset: str = "all") -> pd.DataFrame:
    """Precision, recall, F1 and support for each of the seven labels."""
    w = _where(subset)
    labels = ", ".join(f"'{l}'" for l in LABELS)
    return con.execute(f"""
        with l as (select unnest([{labels}]) as label, generate_subscripts([{labels}], 1) as ord),
        t as (select gold, pred from int_turns_scored where {w}),
        c as (
            select l.ord, l.label,
                   count(*) filter (where t.pred = l.label and t.gold = l.label) as tp,
                   count(*) filter (where t.pred = l.label and t.gold <> l.label) as fp,
                   count(*) filter (where t.pred <> l.label and t.gold = l.label) as fn
            from l left join t on true group by l.ord, l.label)
        select label, tp + fn as support, tp + fp as predicted,
               case when tp + fp = 0 then 0.0 else tp / (tp + fp) end as precision,
               case when tp + fn = 0 then 0.0 else tp / (tp + fn) end as recall,
               case when 2 * tp + fp + fn = 0 then 0.0 else 2.0 * tp / (2 * tp + fp + fn) end as f1
        from c order by ord""").df()


def confusion(con, subset: str = "all") -> pd.DataFrame:
    """Long table gold x pred with counts and the share of each gold row (zeros included)."""
    w = _where(subset)
    labels = ", ".join(f"'{l}'" for l in LABELS)
    return con.execute(f"""
        with l as (select unnest([{labels}]) as label),
        grid as (select g.label as gold, p.label as pred from l g cross join l p),
        n as (select gold, pred, count(*) as n from int_turns_scored where {w} group by gold, pred)
        select grid.gold, grid.pred, coalesce(n.n, 0) as n,
               coalesce(n.n, 0) / nullif(sum(coalesce(n.n, 0)) over (partition by grid.gold), 0) as row_share
        from grid left join n using (gold, pred)""").df()


def calibration(con, subset: str = "all", bins: int = 10) -> pd.DataFrame:
    """Reliability table: turns binned by the model's top probability, with accuracy per bin."""
    w = _where(subset)
    top = "greatest(" + ", ".join(f"p_{l}" for l in LABELS) + ")"
    return con.execute(f"""
        with t as (select {top} as conf, case when pred = gold then 1.0 else 0.0 end as hit
                   from int_turns_scored where {w})
        select least(floor(conf * {bins}), {bins - 1})::int as bin,
               count(*) as turns, avg(conf) as confidence, avg(hit) as accuracy
        from t group by 1 order by 1""").df()


def expected_calibration_error(table: pd.DataFrame) -> float:
    n = table.turns.sum()
    return float((table.turns / n * (table.confidence - table.accuracy).abs()).sum()) if n else float("nan")


def dialogues(con, subset: str = "all") -> pd.DataFrame:
    """One row per test dialogue, for picking a conversation and spotting the worst ones."""
    w = _where(subset)
    return con.execute(f"""
        select dialog_key, dialog_no, any_value(in_train) as in_train, count(*) as turns,
               avg(case when pred = gold then 1.0 else 0.0 end) as accuracy,
               avg(intensity_gold) as gold_emotional_share, avg(intensity_hard) as pred_emotional_share,
               avg(valence_gold) as mean_valence_gold, avg(valence_soft) as mean_valence_model
        from int_turns_scored where {w} group by dialog_key, dialog_no order by dialog_no""").df()


def timeline(con, dialog_key: str) -> pd.DataFrame:
    return con.execute("""
        select turn, speaker, text, gold, pred, valence_gold, valence_soft, intensity_gold, intensity_soft
        from int_turns_scored where dialog_key = ? order by turn""", [dialog_key]).df()


def label_distribution(con) -> pd.DataFrame:
    return con.execute("select * from mart_label_distribution").df()


def dynamics(con) -> pd.DataFrame:
    return con.execute("select * from mart_dynamics order by measure, kind, source").df()


def data_quality(con) -> pd.DataFrame:
    return con.execute("select * from mart_data_quality").df()


def test_results(report_path: Path | str) -> pd.DataFrame:
    """Data-test outcomes of the last build, from the run report the pipeline writes."""
    p = Path(report_path)
    if not p.exists():
        return pd.DataFrame(columns=["model", "test", "severity", "failing_rows", "status"])
    return pd.DataFrame(json.loads(p.read_text())["tests"])


def neutral_threshold_sweep(con, subset: str = "all", thresholds=None) -> pd.DataFrame:
    """What-if: keep an emotion prediction only when the model gives it probability >= t.

    The model over-predicts emotions; this shows what a stricter rule would do to macro-F1,
    accuracy and the emotional share, without retraining. t = 0 is the model as it is.
    """
    w = _where(subset)
    thresholds = list(thresholds if thresholds is not None else [round(x * 0.05, 2) for x in range(0, 20)])
    pred_p = "case pred " + " ".join(f"when '{l}' then p_{l}" for l in LABELS) + " end"
    rows = []
    for t in thresholds:
        df = con.execute(f"""
            select gold, case when pred <> 'neutral' and {pred_p} >= ? then pred else 'neutral' end as pred
            from int_turns_scored where {w}""", [t]).df()
        rows.append({"threshold": t, "macro_f1_emotions": _macro_f1(df.gold, df.pred),
                     "pred_emotional_share": float((df.pred != "neutral").mean()) if len(df) else float("nan"),
                     "accuracy": float((df.pred == df.gold).mean()) if len(df) else float("nan")})
    return pd.DataFrame(rows)


def threshold_cross_validation(con, subset: str = "all", repeats: int = 20, seed: int = 0, thresholds=None) -> dict:
    """Honest version of the threshold what-if: pick t on half the dialogues, score it on the other half.

    Returns the mean gain in macro-F1 over t = 0 on the held-out halves, its 2.5-97.5 percentile range
    and how often the gain was positive (2 x repeats random halvings, split by dialogue).
    """
    import numpy as np
    w = _where(subset)
    thresholds = list(thresholds if thresholds is not None else [round(x * 0.05, 2) for x in range(0, 20)])
    pred_p = "case pred " + " ".join(f"when '{l}' then p_{l}" for l in LABELS) + " end"
    t = con.execute(f"select dialog_key, gold, pred, {pred_p} as p_pred from int_turns_scored where {w}").df()
    keys = np.array(sorted(t.dialog_key.unique()))
    rng = np.random.default_rng(seed)

    def f1(d, th):
        return _macro_f1(d.gold, d.pred.where((d.pred != "neutral") & (d.p_pred >= th), "neutral"))

    gains, chosen = [], []
    for _ in range(repeats):
        perm = rng.permutation(keys)
        half = set(perm[: len(perm) // 2])
        a, b = t[t.dialog_key.isin(half)], t[~t.dialog_key.isin(half)]
        for fit, held in ((a, b), (b, a)):
            th = max(thresholds, key=lambda x: f1(fit, x))
            chosen.append(th)
            gains.append(f1(held, th) - f1(held, 0.0))
    g = np.array(gains)
    return {"mean_gain": round(float(g.mean()), 4), "gain_95_range": [round(float(q), 4) for q in np.percentile(g, [2.5, 97.5])],
            "share_positive": round(float((g > 0).mean()), 3), "median_threshold": float(np.median(chosen)), "splits": len(g)}


def _macro_f1(gold: pd.Series, pred: pd.Series) -> float:
    f = []
    for e in EMOTIONS:
        tp = int(((pred == e) & (gold == e)).sum())
        fp = int(((pred == e) & (gold != e)).sum())
        fn = int(((pred != e) & (gold == e)).sum())
        f.append(0.0 if 2 * tp + fp + fn == 0 else 2 * tp / (2 * tp + fp + fn))
    return sum(f) / len(f)


def summary(con) -> dict:
    """The dashboard's headline numbers, written to results/ so changes show up in review."""
    out = {}
    for s in SUBSETS:
        k = kpis(con, s)
        cal = calibration(con, s)
        sweep = neutral_threshold_sweep(con, s)
        best = sweep.loc[sweep.macro_f1_emotions.idxmax()]
        out[s] = {**{key: round(float(v), 4) for key, v in k.items()},
                  "expected_calibration_error": round(expected_calibration_error(cal), 4),
                  "best_threshold_on_test": {key: round(float(v), 4) for key, v in best.items()},
                  "threshold_cross_validated": threshold_cross_validation(con, s)}
    per = per_emotion(con, "all")
    out["per_emotion_all"] = {r.label: {"support": int(r.support), "predicted": int(r.predicted),
                                        "precision": round(r.precision, 4), "recall": round(r.recall, 4),
                                        "f1": round(r.f1, 4)} for r in per.itertuples()}
    return out


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=Path(__file__).parent / "build" / "warehouse.duckdb")
    ap.add_argument("--out", default=Path(__file__).parent / "results" / "dashboard_metrics.json")
    a = ap.parse_args()
    con = connect(a.db)
    s = summary(con)
    Path(a.out).write_text(json.dumps(s, indent=2) + "\n")
    print(json.dumps({k: v for k, v in s.items() if k != "per_emotion_all"}, indent=2))


if __name__ == "__main__":
    main()

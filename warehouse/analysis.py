"""Checks on the built warehouse that need more than SQL.

1. Leakage: do the test dialogues that also occur in train get better scores?
   Dialogue-level bootstrap of the macro-F1 difference.
2. Agreement: the SQL dynamics mart against research/results/validation.json.
3. Speed: the dynamics mart in SQL against the same numbers in Python.

    python -m warehouse.analysis      # after python -m warehouse.pipeline
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parent
EMOTIONS = ["anger", "disgust", "fear", "joy", "sadness", "surprise"]


def macro_f1(gold: np.ndarray, pred: np.ndarray) -> float:
    f = []
    for e in EMOTIONS:
        tp = np.sum((pred == e) & (gold == e))
        fp = np.sum((pred == e) & (gold != e))
        fn = np.sum((pred != e) & (gold == e))
        f.append(0.0 if 2 * tp + fp + fn == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f))


def leakage(turns: pd.DataFrame, n_boot: int = 2000, seed: int = 0) -> dict:
    by_dialog = {k: g for k, g in turns.groupby("dialog_key")}
    leaked = [k for k, g in by_dialog.items() if g.in_train.iloc[0]]
    clean = [k for k, g in by_dialog.items() if not g.in_train.iloc[0]]

    def f1(keys):
        g = pd.concat([by_dialog[k] for k in keys])
        return macro_f1(g.gold.to_numpy(), g.pred.to_numpy())

    rng = np.random.default_rng(seed)
    diffs = [f1(rng.choice(leaked, len(leaked))) - f1(rng.choice(clean, len(clean))) for _ in range(n_boot)]
    all_keys = leaked + clean
    return {"leaked_dialogues": len(leaked), "clean_dialogues": len(clean),
            "macro_f1_leaked": round(f1(leaked), 4), "macro_f1_clean": round(f1(clean), 4),
            "macro_f1_all": round(f1(all_keys), 4),
            "difference_95ci": [round(float(q), 4) for q in np.percentile(diffs, [2.5, 97.5])]}


def agreement(con) -> dict:
    ref = json.loads((ROOT / "research/results/validation.json").read_text())["dynamics"]
    sql = con.execute("select measure, kind, source, r, within_r from mart_dynamics").fetchall()
    worst = 0.0
    for measure, kind, source, r, w in sql:
        exp = ref[f"{measure}_{kind}"][source]
        worst = max(worst, abs(round(r, 3) - exp["r"]), abs(round(w, 3) - exp["within_conversation_r"]))
    return {"values_compared": 2 * len(sql), "max_abs_difference_at_3_decimals": worst}


def speed(con, repeats: int = 5) -> dict:
    from .pipeline import compile_sql
    sql = compile_sql((HERE / "models/mart_dynamics.sql").read_text())
    t = []
    for _ in range(repeats):
        t0 = time.perf_counter(); con.execute(sql).fetchall(); t.append(time.perf_counter() - t0)
    sys.path.insert(0, str(ROOT / "research"))
    from dynamics import intensity, lag_pairs, pearson, valence  # noqa: E402
    from validate import load  # noqa: E402
    convs = load()
    p = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        for f in (valence, intensity):
            for src in ("gold", "soft", "hard"):
                for kind in ("cross", "self"):
                    for within in (False, True):
                        pairs = []
                        for c in convs:
                            x = f(c[src]); x = x - x.mean() if within else x
                            pairs += lag_pairs(c["speakers"], x, kind)
                        pearson(pairs)
        p.append(time.perf_counter() - t0)
    return {"sql_ms_median": round(1000 * float(np.median(t)), 1),
            "python_ms_median": round(1000 * float(np.median(p)), 1), "repeats": repeats}


def main() -> None:
    con = duckdb.connect(str(HERE / "build/warehouse.duckdb"), read_only=True)
    turns = con.execute("select dialog_key, gold, pred, in_train from int_turns_scored").df()
    out = {"leakage": leakage(turns), "agreement_with_research": agreement(con), "speed": speed(con)}
    (HERE / "results/analysis.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

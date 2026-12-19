"""Does giving the emotion classifier the previous turns create contagion that is not there?

A context-aware classifier sees the previous turn when it labels the current one,
so its predictions for consecutive turns can become correlated for reasons that
have nothing to do with the speakers. This is a controlled test: the same
TF-IDF + logistic regression classifier is trained on DailyDialog with 0, 1 or 2
previous turns as extra features, then within-conversation contagion and inertia
are measured on its test-set predictions and compared with the human labels.

    python research/context_ablation.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import requests
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

from dynamics import LABELS, intensity, lag_pairs, one_hot, pearson, valence

BASE = "https://raw.githubusercontent.com/gguibon/ProtoSeq/master/data/{split}/dialogues{kind}_{split}.txt"
RAW = Path(__file__).parent / "data" / "dailydialog"
DD = {0: "neutral", 1: "anger", 2: "disgust", 3: "fear", 4: "joy", 5: "sadness", 6: "surprise"}
OUT = Path(__file__).parent / "results"
SEED = 0


def load(split: str):
    convs = []
    texts, labels = [], []
    for kind in ("", "_emotion"):
        path = RAW / f"dialogues{kind}_{split}.txt"
        if not path.exists():
            RAW.mkdir(parents=True, exist_ok=True)
            r = requests.get(BASE.format(split=split, kind=kind), timeout=120)
            r.raise_for_status()
            path.write_bytes(r.content)
    lines = (RAW / f"dialogues_{split}.txt").read_text(encoding="utf-8").strip().split("\n")
    labs = (RAW / f"dialogues_emotion_{split}.txt").read_text().strip().split("\n")
    for line, lab in zip(lines, labs):
        turns = [t.strip() for t in line.split("__eou__") if t.strip()]
        ls = [DD[int(x)] for x in lab.split()]
        if len(turns) == len(ls):
            convs.append((turns, ls))
    return convs


def flatten(convs, k):
    cur, ctx, y = [], [], []
    for turns, ls in convs:
        for t, (u, l) in enumerate(zip(turns, ls)):
            cur.append(u)
            ctx.append(" ".join(turns[max(0, t - k):t]) if k else "")
            y.append(LABELS.index(l))
    return cur, ctx, np.array(y)


def within(convs, probs, source_gold):
    out, i = {}, 0
    pairs = {(m, k): [] for m in ("valence", "intensity") for k in ("cross", "self")}
    for turns, ls in convs:
        n = len(turns)
        p = one_hot(ls) if source_gold else probs[i:i + n]
        i += n
        spk = ["A" if t % 2 == 0 else "B" for t in range(n)]
        for m, f in (("valence", valence), ("intensity", intensity)):
            x = f(p)
            x = x - x.mean()
            for k in ("cross", "self"):
                pairs[(m, k)] += lag_pairs(spk, x, k)
    for (m, k), pr in pairs.items():
        out[f"{m}_{'contagion' if k == 'cross' else 'inertia'}"] = round(pearson(pr), 3)
    return out


def main() -> None:
    train, test = load("train"), load("test")
    report = {"human_labels": within(test, None, True)}
    for k in (0, 1, 2):
        cur_tr, ctx_tr, y_tr = flatten(train, k)
        cur_te, ctx_te, y_te = flatten(test, k)
        vc = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
        xtr, xte = [vc.fit_transform(cur_tr)], [vc.transform(cur_te)]
        if k:
            vx = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
            xtr.append(vx.fit_transform(ctx_tr))
            xte.append(vx.transform(ctx_te))
        clf = LogisticRegression(max_iter=3000, class_weight="balanced", random_state=SEED)
        clf.fit(hstack(xtr).tocsr(), y_tr)
        p = clf.predict_proba(hstack(xte).tocsr())
        pred = p.argmax(1)
        report[f"context_{k}"] = {
            "macro_f1_emotions": round(float(f1_score(y_te, pred, labels=list(range(1, 7)), average="macro")), 3),
            **within(test, p, False)}
        print(k, report[f"context_{k}"], flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / "context_ablation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

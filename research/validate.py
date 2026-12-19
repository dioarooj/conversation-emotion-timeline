"""Can emotion dynamics measured from the model's predictions be trusted?

Uses the 1,000 DailyDialog test conversations, for which there are both gold
emotion labels (one per turn, from human annotators) and the predictions of the
exact model that runs in this app (8-bit ONNX, two turns of context; the file
comes from the emotion-in-dialogue repository). For every measure it compares:

  gold   human labels
  soft   model probabilities (what the app uses)
  hard   model top label only

and adds a null model in which turns are shuffled within each conversation.

    python research/validate.py          # writes research/results/*.json and figures
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from dynamics import IDX, LABELS, intensity, lag_pairs, one_hot, pearson, transitions, valence

URL = ("https://raw.githubusercontent.com/dioarooj/emotion-in-dialogue/main/results/predictions/"
       "onnx-q8_ctx2_test-dailydialog.csv")
HERE = Path(__file__).parent
DATA = HERE / "data" / "predictions_dailydialog_test.csv"
OUT = HERE / "results"
SEED = 0
N_BOOT = 1000


def load() -> list[dict]:
    if not DATA.exists():
        import requests
        DATA.parent.mkdir(exist_ok=True)
        r = requests.get(URL, timeout=120)
        r.raise_for_status()
        DATA.write_bytes(r.content)
    df = pd.read_csv(DATA, keep_default_na=False)
    convs = []
    for _, d in df.sort_values(["dialog_id", "turn"]).groupby("dialog_id"):
        soft = d[[f"p_{l}" for l in LABELS]].to_numpy(float)
        convs.append({
            "speakers": ["A" if t % 2 == 0 else "B" for t in d.turn],  # DailyDialog alternates speakers
            "gold": one_hot(d.gold.tolist()),
            "soft": soft,
            "hard": one_hot([LABELS[i] for i in soft.argmax(1)]),
        })
    return convs


def pooled(convs, source, measure, kind, idx=None, within=False) -> float:
    """Correlation over all (previous, current) pairs of all conversations. With
    within=True each conversation is centred first, which removes differences in
    overall mood between conversations and keeps only turn-to-turn change."""
    f = valence if measure == "valence" else intensity
    pairs = []
    for i in (range(len(convs)) if idx is None else idx):
        c = convs[i]
        x = f(c[source])
        if within:
            x = x - x.mean()
        pairs += lag_pairs(c["speakers"], x, kind)
    return pearson(pairs)


def shuffled(convs, rng):
    out = []
    for c in convs:
        perm = rng.permutation(len(c["speakers"]))
        out.append({**c, **{k: c[k][perm] for k in ("gold", "soft", "hard")}})
    return out


def boot(convs, fn, rng) -> list[float]:
    vals = [fn(rng.integers(0, len(convs), len(convs))) for _ in range(N_BOOT)]
    return [round(float(np.nanpercentile(vals, 2.5)), 3), round(float(np.nanpercentile(vals, 97.5)), 3)]


def main() -> None:
    rng = np.random.default_rng(SEED)
    convs = load()
    OUT.mkdir(exist_ok=True)
    n_turns = sum(len(c["speakers"]) for c in convs)

    # 1. Population-level contagion and inertia
    null = [shuffled(convs, rng) for _ in range(20)]
    dynamics = {}
    for measure in ("valence", "intensity"):
        for kind, name in (("cross", "contagion"), ("self", "inertia")):
            row = {}
            for source in ("gold", "soft", "hard"):
                est = pooled(convs, source, measure, kind)
                ci = boot(convs, lambda idx: pooled(convs, source, measure, kind, idx), rng)
                nul = [pooled(n, source, measure, kind) for n in null]
                w = pooled(convs, source, measure, kind, within=True)
                wci = boot(convs, lambda idx: pooled(convs, source, measure, kind, idx, within=True), rng)
                row[source] = {"r": round(est, 3), "ci": ci, "shuffled_mean": round(float(np.mean(nul)), 3),
                               "within_conversation_r": round(w, 3), "within_ci": wci}
            dynamics[f"{measure}_{name}"] = row

    # 2. How likely is an emotional turn after the other person's emotional turn?
    def lift(source):
        after_emo, after_neu, same_emo, n_emo = [], [], 0, 0
        for c in convs:
            top = c[source].argmax(1)
            for t in range(1, len(top)):
                prev, cur = top[t - 1], top[t]
                (after_neu if prev == IDX["neutral"] else after_emo).append(cur != IDX["neutral"])
                if prev != IDX["neutral"]:
                    n_emo += 1
                    same_emo += int(cur == prev)
        return {"p_emotional_after_emotional": round(float(np.mean(after_emo)), 3),
                "p_emotional_after_neutral": round(float(np.mean(after_neu)), 3),
                "p_same_emotion_after_emotional": round(same_emo / max(n_emo, 1), 3),
                "n_pairs_after_emotional": len(after_emo)}
    reciprocity = {"gold": lift("gold"), "model": lift("hard")}

    # 3. Transition matrices (cross-speaker), gold vs predicted
    tm = {s: sum(transitions(c["speakers"], c[s].argmax(1).tolist())["cross"] for c in convs) for s in ("gold", "hard")}
    norm = {s: tm[s] / np.maximum(tm[s].sum(1, keepdims=True), 1) for s in tm}
    rows_ok = tm["gold"].sum(1) >= 20
    trans = {"row_normalised_correlation": round(float(np.corrcoef(norm["gold"][rows_ok].ravel(),
                                                                    norm["hard"][rows_ok].ravel())[0, 1]), 3),
             "rows_used": [LABELS[i] for i in np.where(rows_ok)[0]],
             "gold_counts": tm["gold"].tolist(), "predicted_counts": tm["hard"].tolist()}

    # 4. Per-conversation agreement: can a single session's numbers be trusted?
    per = []
    for c in convs:
        r = {"turns": len(c["speakers"])}
        for s in ("gold", "soft"):
            r[f"{s}_valence"] = valence(c[s]).mean()
            r[f"{s}_intensity"] = intensity(c[s]).mean()
            r[f"{s}_contagion"] = pearson(lag_pairs(c["speakers"], valence(c[s]), "cross"))
        per.append(r)
    per = pd.DataFrame(per)
    def agree(col, d=per):
        d = d[[f"gold_{col}", f"soft_{col}"]].dropna()
        return {"spearman": round(float(spearmanr(d.iloc[:, 0], d.iloc[:, 1]).statistic), 3), "n": int(len(d))}
    long = per[per.turns >= 10]
    session = {"mean_valence": agree("valence"), "mean_intensity": agree("intensity"),
               "contagion_conversations_with_10_or_more_turns": agree("contagion", long)}

    report = {"conversations": len(convs), "turns": n_turns, "bootstrap": N_BOOT,
              "dynamics": dynamics, "reciprocity": reciprocity, "transitions": trans,
              "per_conversation_agreement": session}
    (OUT / "validation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "transitions"}, indent=1))
    print("transition correlation", trans["row_normalised_correlation"], trans["rows_used"])
    figure(dynamics, norm, rows_ok)


def figure(dynamics, norm, rows_ok) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), gridspec_kw={"width_ratios": [1.4, 1, 1]})
    keys = ["valence_contagion", "valence_inertia", "intensity_contagion", "intensity_inertia"]
    names = ["Valence\ncontagion", "Valence\ninertia", "Intensity\ncontagion", "Intensity\ninertia"]
    colors = {"gold": "#333333", "soft": "#4C72B0", "hard": "#9DB4D8"}
    w = 0.26
    for i, src in enumerate(("gold", "soft", "hard")):
        xs = [k + (i - 1) * w for k in range(len(keys))]
        r = [dynamics[k][src]["r"] for k in keys]
        lo = [dynamics[k][src]["r"] - dynamics[k][src]["ci"][0] for k in keys]
        hi = [dynamics[k][src]["ci"][1] - dynamics[k][src]["r"] for k in keys]
        axes[0].bar(xs, r, w, yerr=[lo, hi], capsize=2, color=colors[src],
                    label={"gold": "Human labels", "soft": "Model probabilities", "hard": "Model top label"}[src])
    for k, key in enumerate(keys):
        axes[0].hlines(dynamics[key]["gold"]["shuffled_mean"], k - 1.5 * w, k + 1.5 * w, colors="#C44E52",
                       linestyles="dashed", label="Shuffled turns" if k == 0 else None)
    axes[0].set_xticks(range(len(keys)), names, fontsize=8)
    axes[0].set_ylabel("Correlation with previous turn")
    axes[0].axhline(0, color="#999", lw=0.6)
    axes[0].legend(fontsize=7, frameon=False, ncol=2, loc="upper center")
    axes[0].set_ylim(0, 0.68)
    axes[0].set_title("Emotion dynamics, DailyDialog test")
    labels = [l for l, ok in zip(LABELS, rows_ok) if ok]
    for ax, key, title in ((axes[1], "gold", "Human labels"), (axes[2], "hard", "Model predictions")):
        m = norm[key][np.ix_(rows_ok, rows_ok)]
        ax.imshow(m, cmap="Blues", vmin=0, vmax=1)
        ax.set_xticks(range(len(labels)), labels, rotation=45, fontsize=7)
        ax.set_yticks(range(len(labels)), labels, fontsize=7)
        for i in range(len(labels)):
            for j in range(len(labels)):
                ax.text(j, i, f"{m[i, j]:.2f}", ha="center", va="center", fontsize=6,
                        color="white" if m[i, j] > 0.5 else "black")
        ax.set_title(f"Next speaker's emotion\n({title})", fontsize=9)
        ax.set_xlabel("Reply", fontsize=8)
        ax.set_ylabel("Previous turn", fontsize=8)
    axes[0].spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "dynamics_validation.png", dpi=150, bbox_inches="tight")


if __name__ == "__main__":
    main()

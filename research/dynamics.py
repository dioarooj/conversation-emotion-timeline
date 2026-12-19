"""Emotion dynamics in conversation: the same measures as src/dynamics.ts, in Python.

All measures take, for one conversation, the speaker of each turn and either a
label or a probability vector per turn.

- valence: P(joy) - P(anger) - P(disgust) - P(fear) - P(sadness), from -1 to 1.
  Surprise and neutral count as 0. With hard labels the probability is 0 or 1.
- intensity: 1 - P(neutral).
- inertia: how much a speaker's state carries over to their own next turn,
  the correlation between x[t] and x[prev turn of the same speaker].
- contagion: how much a turn follows the other person's previous turn,
  the correlation between x[t] and x[t-1] when the speaker changes.
- transitions: counts of top label at t-1 -> top label at t, split into
  same-speaker and cross-speaker pairs.
"""
from __future__ import annotations

import numpy as np

LABELS = ["neutral", "anger", "disgust", "fear", "joy", "sadness", "surprise"]
NEGATIVE = ["anger", "disgust", "fear", "sadness"]
IDX = {l: i for i, l in enumerate(LABELS)}


def one_hot(labels: list[str]) -> np.ndarray:
    p = np.zeros((len(labels), len(LABELS)))
    p[np.arange(len(labels)), [IDX[l] for l in labels]] = 1.0
    return p


def valence(p: np.ndarray) -> np.ndarray:
    return p[:, IDX["joy"]] - p[:, [IDX[l] for l in NEGATIVE]].sum(1)


def intensity(p: np.ndarray) -> np.ndarray:
    return 1.0 - p[:, IDX["neutral"]]


def lag_pairs(speakers: list[str], x: np.ndarray, kind: str) -> list[tuple[float, float]]:
    """(previous, current) pairs. kind='cross': t-1 by the other speaker; 'self': the
    same speaker's previous turn."""
    pairs = []
    last = {}
    for t, s in enumerate(speakers):
        if kind == "cross" and t > 0 and speakers[t - 1] != s:
            pairs.append((x[t - 1], x[t]))
        if kind == "self" and s in last:
            pairs.append((x[last[s]], x[t]))
        last[s] = t
    return pairs


def pearson(pairs) -> float:
    if len(pairs) < 3:
        return float("nan")
    a = np.asarray(pairs, dtype=float)
    if a[:, 0].std() == 0 or a[:, 1].std() == 0:
        return float("nan")
    return float(np.corrcoef(a[:, 0], a[:, 1])[0, 1])


def transitions(speakers: list[str], top: list[int]) -> dict[str, np.ndarray]:
    out = {"same": np.zeros((7, 7), int), "cross": np.zeros((7, 7), int)}
    last = {}
    for t, s in enumerate(speakers):
        if t > 0 and speakers[t - 1] != s:
            out["cross"][top[t - 1], top[t]] += 1
        if s in last:
            out["same"][top[last[s]], top[t]] += 1
        last[s] = t
    return out

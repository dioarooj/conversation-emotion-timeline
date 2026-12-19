"""Run with: python -m pytest research/"""
import json
from pathlib import Path

import numpy as np

from dynamics import LABELS, lag_pairs, one_hot, pearson, transitions, valence

FIX = json.loads((Path(__file__).parent / "fixture.json").read_text())


def test_fixture_matches():
    p = np.array(FIX["probs"])
    v = valence(p)
    assert np.allclose(v, FIX["expected"]["valence"], atol=1e-6)
    assert abs(pearson(lag_pairs(FIX["speakers"], v, "cross")) - FIX["expected"]["contagion"]) < 1e-6
    assert abs(pearson(lag_pairs(FIX["speakers"], v, "self")) - FIX["expected"]["inertia"]) < 1e-6
    t = transitions(FIX["speakers"], p.argmax(1).tolist())
    assert t["cross"].tolist() == FIX["expected"]["transitions_cross"]


def test_pairs():
    assert lag_pairs(["A", "B", "B", "A"], [1, 2, 3, 4], "cross") == [(1, 2), (3, 4)]
    assert lag_pairs(["A", "B", "B", "A"], [1, 2, 3, 4], "self") == [(2, 3), (1, 4)]


def test_one_hot_valence():
    assert valence(one_hot(["joy", "anger", "neutral", "surprise"])).tolist() == [1, -1, 0, 0]
    assert LABELS[0] == "neutral"

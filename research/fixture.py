"""Writes the shared test fixture used by both the Python and TypeScript tests."""
import json
from pathlib import Path

import numpy as np

from dynamics import LABELS, lag_pairs, pearson, transitions, valence

rng = np.random.default_rng(7)
speakers = ["User", "Robot", "User", "User", "Robot", "User", "Robot", "Robot", "User", "Robot"]
p = rng.dirichlet(np.ones(7) * 0.6, size=len(speakers)).round(6)
p = p / p.sum(1, keepdims=True)
v = valence(p)
expected = {
    "valence": v.round(6).tolist(),
    "contagion": round(pearson(lag_pairs(speakers, v, "cross")), 6),
    "inertia": round(pearson(lag_pairs(speakers, v, "self")), 6),
    "transitions_cross": transitions(speakers, p.argmax(1).tolist())["cross"].tolist(),
    "transitions_same": transitions(speakers, p.argmax(1).tolist())["same"].tolist(),
}
fix = {"labels": LABELS, "speakers": speakers, "probs": p.tolist(), "expected": expected}
Path(__file__).with_name("fixture.json").write_text(json.dumps(fix, indent=1))
print(json.dumps(expected, indent=1))

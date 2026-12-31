"""Pinned source files: every download is checked against its SHA-256 hash."""
from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DD = ("https://raw.githubusercontent.com/gguibon/ProtoSeq/"
      "ba224e89fe62378263192ebf5e15ff5a46e98efb/data/{split}/dialogues{kind}_{split}.txt")
PRED = ("https://raw.githubusercontent.com/dioarooj/emotion-in-dialogue/"
        "53a892064256f330a87096dac7054a485e3072a7/results/predictions/onnx-q8_ctx2_test-dailydialog.csv")

SHA256 = {
    "dialogues_train.txt": "2128f3b82140b7d72d8d5bb989e5982a0394e4e40655995270d84c7eeee373b1",
    "dialogues_emotion_train.txt": "5c94e57c6e6c6641f4b1386513085f9d9b934229e732a556424ca7dfae4b6c77",
    "dialogues_act_train.txt": "e910d5cfedc500d03dbedd3bcf8661ae8cf0e44d029e56a291f49a7b67042adf",
    "dialogues_validation.txt": "2ad64701fe3a4449e7a6ee7cdc6c2a71c80f77b8a34f708ac0532395f499081c",
    "dialogues_emotion_validation.txt": "3d4094299a995e998bbc3492ce1755c9abc1e7f56500c840e83b12dd16580596",
    "dialogues_act_validation.txt": "fbeee7a1b2927c9cb33d6fdc384bb3ea55abf040928d2de4dcea57ab4a669682",
    "dialogues_test.txt": "3c323651cdfb09f7b529f850eddf96a638fc6cc9b43330b77956ab248484a1a8",
    "dialogues_emotion_test.txt": "482b7235f91a1441055a09241b2d2709bb1702f4a08d7316c27fa807cba7d3c9",
    "dialogues_act_test.txt": "566649e92babfa528a77757b161deeee91e9c91fe0db71760063747e132d3f4c",
    "predictions_test.csv": "19abdcc8bedadca20dd0be50eb74f7d8523f6ad0d7498131ae30a840a418cfcd",
}
SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class Source:
    name: str
    url: str


def sources() -> list[Source]:
    out = [Source(f"dialogues{k}_{s}.txt", DD.format(split=s, kind=k))
           for s in SPLITS for k in ("", "_emotion", "_act")]
    return out + [Source("predictions_test.csv", PRED)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _download(url: str, path: Path, attempts: int = 5) -> None:
    """Download with backoff: raw.githubusercontent.com answers 429 when several CI jobs fetch at once."""
    for i in range(attempts):
        try:
            urllib.request.urlretrieve(url, path)
            return
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or i == attempts - 1:
                raise
            time.sleep(5 * 2 ** i)


def fetch(raw_dir: Path, verify: bool = True) -> dict[str, Path]:
    """Download missing files into raw_dir and check every file's hash."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for s in sources():
        p = raw_dir / s.name
        if not p.exists():
            _download(s.url, p)
        if verify and sha256(p) != SHA256[s.name]:
            raise ValueError(f"{p} does not match its pinned SHA-256")
        paths[s.name] = p
    return paths

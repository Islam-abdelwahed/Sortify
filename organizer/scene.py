"""Is a photo with nobody in it a scenery shot, a building, or something else?

The picture-understanding model (see vision.py) compares the photo with three
lists of short descriptions: scenery, buildings and everything else. The
answer is three chances that add up to 1: "nature", "built" and the rest.

The descriptions were turned into numbers once and are kept in
models/scene_words.npz, so sorting only needs the image part of the model.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import vision

WORDS_FILE = Path(__file__).parent / "models" / "scene_words.npz"

NATURE = ["a landscape of nature", "the sky with clouds", "a sunset", "the sea", "a beach", "a river", "trees",
          "a garden", "flowers", "mountains", "the desert", "a field of grass", "the night sky"]
BUILT = ["a building", "a mosque", "a tower", "a bridge", "a monument", "a city skyline",
         "a street with buildings", "a fountain"]
OTHER = ["a person", "a person's face", "a hand holding something", "a room indoors", "food on a table",
         "a paper document with text", "a screenshot of a phone screen", "a car", "a shop", "an animal",
         "a product", "a screen", "clothes", "a blurry dark photo", "the floor"]

# Tuned on about 250 real photos so the answers line up with the model this
# replaced: how sharply the best match wins, and a small handicap per list.
SHARPNESS = 60.0
LEAN_NATURE = -0.005
LEAN_BUILT = -0.04

_words = None


def rebuild_words() -> None:
    """Recompute models/scene_words.npz. Run after editing the lists above
    (needs the text part of the model)."""
    np.savez(WORDS_FILE, **{name: np.stack([vision.embed_text(t) for t in group]).astype(np.float16)
                            for name, group in (("nature", NATURE), ("built", BUILT), ("other", OTHER))})


def _load_words():
    global _words
    if _words is None:
        z = np.load(WORDS_FILE)
        _words = tuple(z[name].astype(np.float32) for name in ("nature", "built", "other"))
    return _words


def judge(vec: np.ndarray | None) -> dict | None:
    """{"nature": chance, "built": chance} for one photo's numbers."""
    if vec is None:
        return None
    nature, built, other = (float(np.max(group @ vec)) for group in _load_words())
    z = SHARPNESS * np.array([nature + LEAN_NATURE, built + LEAN_BUILT, other])
    p = np.exp(z - z.max())
    p /= p.sum()
    return {"nature": round(float(p[0]), 3), "built": round(float(p[1]), 3)}


def nature_share(m: dict | None, buildings: bool = False) -> float:
    """How sure we are that the photo is scenery, 0..1. With *buildings*,
    architecture (a mosque, a tower, a skyline) counts as scenery too."""
    if not m:
        return 0.0
    return m["nature"] + (m["built"] if buildings else 0.0)


def measure_many(paths: list[Path], progress=None, cancelled=None) -> dict[Path, dict | None]:
    """Judge many photos. Raises vision.ModelMissing if the image part of the
    model has not been downloaded."""
    vecs = vision.embed_images(paths, progress=progress, cancelled=cancelled)
    return {p: judge(vecs.get(p)) for p in paths}

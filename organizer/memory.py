"""The app's face memory: people seen before, kept so old faces are not lost.

Crops are copied into the user's AppData Sortify folder, and the face prints stay on this computer.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

from . import faces, people

MEMORY_FILE = faces.CACHE_DIR / "memory.json"
MEMORY_DIR = faces.CACHE_DIR / "memory"
KEEP_PHOTOS = 3


def _unit(v: np.ndarray) -> np.ndarray:
    return v / (float(np.linalg.norm(v)) or 1.0)


def load() -> list[dict]:
    try:
        rows = json.loads(MEMORY_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for row in rows:
        try:
            out.append({
                "name": str(row.get("name") or ""),
                "photos": int(row.get("photos") or 0),
                "crop": str(row.get("crop") or ""),
                "print": np.asarray(row["print"], dtype=np.float32),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save(rows: list[dict]) -> None:
    faces.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps([
        {
            "name": row["name"],
            "photos": int(row["photos"]),
            "crop": row["crop"],
            "print": [round(float(x), 4) for x in row["print"]],
        }
        for row in rows
    ], ensure_ascii=False), "utf-8")


def _keep_crop(src: Path, key: str) -> str:
    if not src.exists():
        return ""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    dest = MEMORY_DIR / f"{key}.jpg"
    shutil.copyfile(src, dest)
    return str(dest)


def remember_people(persons: list[people.Person]) -> None:
    """Add or refresh faces from a folder that was just read."""
    rows = load()
    for person in persons:
        if len(person.photos) < KEEP_PHOTOS and not person.name:
            continue
        centre = _unit(np.asarray(person.centre, dtype=np.float32))
        match = None
        best = people.MERGE
        for row in rows:
            sim = float(_unit(row["print"]) @ centre)
            if sim >= best:
                best = sim
                match = row
        crop_src = person.cover.crop if person.cover is not None else Path()
        if match is None:
            key = "".join(f"{int(abs(x) * 1000):03d}" for x in centre[:6])
            rows.append({
                "name": person.name,
                "photos": len(person.photos),
                "crop": _keep_crop(crop_src, key),
                "print": centre,
            })
        else:
            match["photos"] = max(int(match["photos"]), len(person.photos))
            if person.name:
                match["name"] = person.name
            if crop_src.exists():
                match["crop"] = _keep_crop(crop_src, Path(match["crop"]).stem or "face")
            match["print"] = centre
    rows.sort(key=lambda row: (-int(bool(row["name"])), -int(row["photos"])))
    save(rows)


def rename(index: int, name: str) -> None:
    rows = load()
    if not 0 <= index < len(rows):
        return
    name = name.strip()
    rows[index]["name"] = name
    people.save_name(name, _unit(rows[index]["print"]))
    save(rows)

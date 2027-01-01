"""The people the program has met, across folders.

Every folder read for faces adds its people here: anyone the user named, and
anyone seen in at least KEEP_PHOTOS photos. A person is a face picture, an
average face print, a name if one was given, and a photo count. All of it
stays on this computer, and a person can be forgotten again.

The names themselves live in people.py (they are what tells the sorter who is
who); this module keeps them in step.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import numpy as np

from . import faces, people

MEMORY_FILE = faces.CACHE_DIR / "memory.json"
MEMORY_DIR = faces.CACHE_DIR / "memory"  # the face pictures
KEEP_PHOTOS = 3  # an unnamed face seen less often than this is a passer-by


def load() -> list[dict]:
    """Known people, named ones first, then by photo count. Each: id, name, photos, crop, print."""
    try:
        saved = json.loads(MEMORY_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        saved = []
    rows = []
    for row in saved if isinstance(saved, list) else []:
        try:
            rows.append({"id": str(row["id"]), "name": str(row.get("name") or ""), "photos": int(row.get("photos") or 0),
                         "crop": str(row.get("crop") or ""), "print": people._unit(np.asarray(row["print"], np.float32))})
        except (KeyError, TypeError, ValueError):
            continue
    # A name given before this person was ever remembered still shows, without a picture.
    for name, vec in people.load_names():
        if not any(float(row["print"] @ vec) >= people.MERGE for row in rows):
            rows.append({"id": "name:" + name, "name": name, "photos": 0, "crop": "", "print": vec})
    rows.sort(key=lambda row: (not row["name"], -row["photos"]))
    return rows


def _save(rows: list[dict]) -> None:
    faces.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    kept = [{"id": row["id"], "name": row["name"], "photos": row["photos"], "crop": row["crop"],
             "print": [round(float(x), 4) for x in row["print"]]}
            for row in rows if not row["id"].startswith("name:")]  # those rows are people.py's, not ours
    tmp = MEMORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(kept, ensure_ascii=False), "utf-8")
    os.replace(tmp, MEMORY_FILE)


def _keep_crop(src: Path | None, person_id: str) -> str:
    if src is None or not src.is_file():
        return ""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    dest = MEMORY_DIR / f"{person_id}.jpg"
    shutil.copyfile(src, dest)
    return str(dest)


def remember(persons: list[people.Person]) -> None:
    """Add the people of a folder that was just read, or refresh the ones already known."""
    rows = load()
    for person in persons:
        count = len(person.photos)
        if count < KEEP_PHOTOS and not person.name:
            continue
        centre = people._unit(np.asarray(person.centre, np.float32))
        scores = [float(row["print"] @ centre) for row in rows]
        best = int(np.argmax(scores)) if scores else -1
        cover = person.cover.crop if person.cover is not None and person.cover.has_crop() else None
        if best < 0 or scores[best] < people.MERGE:
            row_id = uuid.uuid4().hex
            rows.append({"id": row_id, "name": person.name, "photos": count, "crop": _keep_crop(cover, row_id),
                         "print": centre})
            continue
        row = rows[best]
        if row["id"].startswith("name:"):  # named earlier, met now: it becomes a full entry
            row["id"] = uuid.uuid4().hex
        # the print is the average of every meeting, weighted by how many photos each had
        row["print"] = people._unit(row["print"] * max(row["photos"], 1) + centre * count)
        row["photos"] = max(row["photos"], count)  # the most seen in one folder; re-reading a folder adds nothing
        row["name"] = person.name or row["name"]
        if not Path(row["crop"]).is_file():
            row["crop"] = _keep_crop(cover, row["id"])
    _save(rows)


def rename(person_id: str, name: str) -> None:
    """Give a person a name ("" takes it away). The sorter and the search learn it too."""
    rows = load()
    row = next((r for r in rows if r["id"] == person_id), None)
    if row is None:
        return
    row["name"] = name.strip()
    people.save_name(row["name"], row["print"])
    _save(rows)


def forget(person_id: str) -> None:
    """Drop a person: the picture, the print and the name."""
    rows = load()
    row = next((r for r in rows if r["id"] == person_id), None)
    if row is None:
        return
    people.save_name("", row["print"])
    if row["crop"]:
        Path(row["crop"]).unlink(missing_ok=True)
    _save([r for r in rows if r is not row])

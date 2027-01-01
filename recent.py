"""The sorts analysed lately: which folder, where to, and what the user decided about its outings.

Opening one again needs no saved copy of the analysis: the dates, faces and
scenery of every file are already cached by the modules that read them, so
the folder is simply analysed again, which is quick and always sees what is
in the folder now. Only the user's own decisions are kept here.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from ui_theme import UI_DIR

STORE = UI_DIR / "recent_sorts.json"
KEEP = 12


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a or ".")) == os.path.normcase(os.path.normpath(b or "."))


def load() -> list[dict]:
    """Newest first. Each: folder, dest, when, shots, rejected, names, places."""
    try:
        rows = json.loads(STORE.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("folder")] if isinstance(rows, list) else []


def _save(rows: list[dict]) -> None:
    UI_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[:KEEP], ensure_ascii=False), "utf-8")
    os.replace(tmp, STORE)


def find(folder: str, dest: str) -> dict | None:
    return next((r for r in load() if _same(r["folder"], folder) and _same(r.get("dest", ""), dest)), None)


def remember(folder: str, dest: str, shots: int, rejected, names: dict, places: dict,
             merged: dict | None = None, moved: dict | None = None) -> None:
    """Put this sort on top of the list, with the decisions made so far."""
    rows = [r for r in load() if not (_same(r["folder"], folder) and _same(r.get("dest", ""), dest))]
    rows.insert(0, {"folder": folder, "dest": dest, "when": time.time(), "shots": shots,
                    "rejected": sorted(rejected), "names": dict(names), "places": dict(places),
                    "merged": dict(merged or {}), "moved": dict(moved or {})})
    _save(rows)


def forget(folder: str, dest: str) -> None:
    rows = load()
    kept = [r for r in rows if not (_same(r["folder"], folder) and _same(r.get("dest", ""), dest))]
    if len(kept) != len(rows):
        _save(kept)


def shown() -> list[dict]:
    """The ones whose folder is still there to open."""
    return [r for r in load() if Path(r["folder"]).is_dir()]

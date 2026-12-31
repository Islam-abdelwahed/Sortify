"""Recently performed operations, so the home page can reopen them.

The list lives in the user's AppData Sortify folder. Only one operation can be
starred; that one stays visible even after newer work pushes it out of the
latest six.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from ui_theme import UI_DIR

STORE = UI_DIR / "recent.json"
KEEP = 40  # stored history; the home page only shows the latest six, plus a pin
SHOW = 6

KINDS = {
    "sort": "ترتيب وتقسيم",
    "clean": "جرد وتنظيف",
    "people": "بحث بالأشخاص",
    "search": "بحث بالكلام",
    "import": "استيراد من التليفون",
    "backup": "فحص النسخة الاحتياطية",
}


def _empty() -> dict:
    return {"starred": None, "ops": []}


def load() -> dict:
    try:
        data = json.loads(STORE.read_text("utf-8"))
    except (OSError, ValueError):
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    ops = [op for op in data.get("ops", []) if isinstance(op, dict) and op.get("id") and op.get("kind") in KINDS]
    starred = data.get("starred")
    if starred not in {op["id"] for op in ops}:
        starred = None
    return {"starred": starred, "ops": ops}


def save(data: dict) -> None:
    UI_DIR.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def _same(a: dict, b: dict) -> bool:
    return (a.get("kind") == b.get("kind")
            and (a.get("folder") or "") == (b.get("folder") or "")
            and (a.get("dest") or "") == (b.get("dest") or "")
            and (a.get("query") or "") == (b.get("query") or ""))


def record(kind: str, title: str, detail: str = "", folder: str = "", dest: str = "", query: str = "") -> dict:
    """Remember one finished piece of work. The same work done again moves to the top."""
    if kind not in KINDS:
        raise ValueError(kind)
    data = load()
    now = time.time()
    fresh = {
        "id": uuid.uuid4().hex[:12],
        "kind": kind,
        "title": title,
        "detail": detail,
        "folder": folder,
        "dest": dest,
        "query": query,
        "when": now,
    }
    kept = []
    starred = data["starred"]
    for op in data["ops"]:
        if _same(op, fresh):
            if op["id"] == starred:
                fresh["id"] = op["id"]
            continue
        kept.append(op)
    data["ops"] = [fresh] + kept
    data["ops"] = data["ops"][:KEEP]
    if starred and starred not in {op["id"] for op in data["ops"]}:
        data["starred"] = None
    save(data)
    return fresh


def star(op_id: str | None) -> None:
    """Star one operation, or clear the star. Starring another unstars the previous one."""
    data = load()
    ids = {op["id"] for op in data["ops"]}
    data["starred"] = op_id if op_id in ids else None
    save(data)


def recent_scans(limit: int = SHOW) -> list[dict]:
    """The latest sort scans, newest first."""
    return [op for op in load()["ops"] if op.get("kind") == "sort"][:limit]


def visible() -> list[dict]:
    """The latest six, with the starred operation pinned and never duplicated."""
    data = load()
    ops = data["ops"]
    latest = ops[:SHOW]
    starred_id = data["starred"]
    starred = next((op for op in ops if op["id"] == starred_id), None)
    if starred is None:
        return latest
    rest = [op for op in latest if op["id"] != starred_id]
    if starred_id not in {op["id"] for op in latest}:
        return [starred] + latest
    return [starred] + rest


def when_text(stamp: float) -> str:
    age = max(0, int(time.time() - stamp))
    if age < 60:
        return "الآن"
    if age < 3600:
        return f"من {age // 60} د"
    if age < 86400:
        return f"من {age // 3600} س"
    days = age // 86400
    return "أمس" if days == 1 else f"من {days} يوم"


def folder_name(path: str) -> str:
    name = Path(path).name if path else ""
    return name or path

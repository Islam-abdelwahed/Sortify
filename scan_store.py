"""Saved sort scans, so an old scan can open again on the result step."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import date, datetime
from pathlib import Path

from organizer.plan import EVENTS, GROUP, ONE, OTHER, TWO, UNKNOWN_YEAR, Event, Item, Options, _assign_names, join_same_day
from organizer.scan import Asset, MediaFile
from app_paths import app_root

OLD_SCAN_DIR = Path.home() / ".sortify" / "ui" / "scans"


def _scan_dir() -> Path:
    """Previous analyses live in the Windows AppData folder."""
    folder = app_root() / "scans"
    folder.mkdir(parents=True, exist_ok=True)
    if OLD_SCAN_DIR.is_dir():
        for old in OLD_SCAN_DIR.glob("*.json"):
            dest = folder / old.name
            if not dest.exists():
                try:
                    shutil.copy2(old, dest)
                except OSError:
                    pass
    return folder


def _key(folder: str, dest: str) -> str:
    raw = f"{Path(folder).resolve()}|{Path(dest).resolve() if dest else ''}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _path(folder: str, dest: str) -> Path:
    return _scan_dir() / f"{_key(folder, dest)}.json"


def _media_out(item: MediaFile) -> dict:
    return {
        "path": str(item.path),
        "kind": item.kind,
        "taken": item.taken.isoformat(timespec="seconds") if item.taken else None,
        "date_source": item.date_source,
        "is_screenshot": item.is_screenshot,
        "source": item.source,
        "camera": item.camera,
        "selfie": item.selfie,
        "gps": list(item.gps) if item.gps else None,
    }


def _media_in(row: dict) -> MediaFile:
    taken = row.get("taken")
    gps = row.get("gps")
    return MediaFile(
        Path(row["path"]),
        row.get("kind") or "image",
        datetime.fromisoformat(taken) if taken else None,
        row.get("date_source") or "none",
        bool(row.get("is_screenshot")),
        row.get("source") or "",
        row.get("camera") or "",
        bool(row.get("selfie")),
        (float(gps[0]), float(gps[1])) if gps else None,
    )


def save(folder: str, dest: str, assets: list[Asset], faces: dict, scenes: dict,
         extras, already, recursive: bool, items=None, events=None) -> None:
    """Keep the last finished analysis for this source and destination."""
    if not folder:
        return
    _scan_dir()
    blob = {
        "folder": folder,
        "dest": dest,
        "recursive": recursive,
        "assets": [
            {"key": asset.key, "primary": _media_out(asset.primary),
             "members": [_media_out(member) for member in asset.members]}
            for asset in assets
        ],
        "faces": {str(path): rows for path, rows in (faces or {}).items()},
        "scenes": {str(path): row for path, row in (scenes or {}).items()},
        "extras": [str(path) for path in extras or []],
        "already": [str(path) for path in already or []],
    }
    if items is not None:
        blob["plan"] = [
            {"path": str(item.asset.primary.path), "folder": item.folder, "people": item.people}
            for item in items
        ]
    if events is not None:
        blob["events"] = [
            {
                "key": event.key,
                "day": event.day.isoformat(),
                "accepted": event.accepted,
                "folder": event.folder,
                "place": event.place,
                "reliable": event.reliable,
                "paths": [str(asset.primary.path) for asset in event.assets],
            }
            for event in events
        ]
    _path(folder, dest).write_text(json.dumps(blob), "utf-8")


def kept(folder: str, dest: str) -> bool:
    return bool(folder) and _path(folder, dest).is_file()


def load(folder: str, dest: str) -> dict | None:
    """The saved analysis, or None when this scan was never kept or its files moved."""
    path = _path(folder, dest)
    if not path.is_file():
        old = OLD_SCAN_DIR / path.name
        path = old if old.is_file() else path
    try:
        blob = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    assets = []
    missing = 0
    for row in blob.get("assets") or []:
        members = [_media_in(member) for member in row.get("members") or []]
        primary = _media_in(row["primary"])
        if not primary.path.exists():
            missing += 1
            continue
        assets.append(Asset(row.get("key") or primary.path.name, primary, members or [primary]))
    if not assets or missing > len(assets):
        return None
    faces = {Path(path): rows for path, rows in (blob.get("faces") or {}).items()}
    scenes = {Path(path): row for path, row in (blob.get("scenes") or {}).items()}
    return {
        "assets": assets,
        "faces": faces,
        "scenes": scenes,
        "extras": frozenset(Path(path) for path in blob.get("extras") or []),
        "already": frozenset(Path(path) for path in blob.get("already") or []),
        "recursive": bool(blob.get("recursive", True)),
        "plan": blob.get("plan") or [],
        "events": blob.get("events") or [],
    }


def restore_plan(saved: dict) -> tuple[list[Item], list[Event]] | None:
    """Rebuild the saved folder tree without reading the photos again."""
    rows = saved.get("plan") or []
    if not rows:
        return None
    by_path = {asset.primary.path: asset for asset in saved["assets"]}
    items = []
    for row in rows:
        asset = by_path.get(Path(row.get("path") or ""))
        if asset is None:
            continue
        items.append(Item(asset, row.get("folder") or "", int(row.get("people", -1)), []))
    if not items:
        return None
    _assign_names(items)
    events = []
    for row in saved.get("events") or []:
        shots = [by_path[Path(path)] for path in row.get("paths") or [] if Path(path) in by_path]
        if not shots:
            continue
        try:
            day = date.fromisoformat(row.get("day") or "")
        except ValueError:
            day = date.today()
        event = Event(row.get("key") or "", day, shots, bool(row.get("accepted", True)))
        event.folder = row.get("folder") or ""
        event.place = row.get("place") or ""
        event.reliable = bool(row.get("reliable", True))
        events.append(event)
    # The saved tree already decided whether extra copies were set aside.
    # Older scans can still list extras even when duplicates were left off,
    # and those photos stayed in the sort. Passing extras here would hide
    # them from the outing join. already_there stays out: the library has it.
    opts = Options(already_there=saved.get("already") or frozenset())
    faces = saved.get("faces") or {}
    events = join_same_day(events, saved["assets"], opts, faces)
    from organizer.smart import gather_undated_runs

    events = gather_undated_runs(saved["assets"], opts, faces, events)
    # Recompute this from the shots. A new undated group must not keep the
    # default reliable=True, or its folder would be named with today's date.
    for event in events:
        event.reliable = any(
            asset.primary.date_source in ("exif", "video", "name") for asset in event.assets
        )
    _name_joined_days(events)
    _name_undated(events)
    by_path = {}
    for event in events:
        if not event.accepted:
            continue
        for asset in event.assets:
            by_path[asset.primary.path] = event
    for item in items:
        event = by_path.get(item.asset.primary.path)
        if event is not None:
            year = str(event.day.year) if event.reliable else UNKNOWN_YEAR
            item.folder = f"{year}/{EVENTS}/{event.folder}"
            continue
        # Opening an old scan should not leave a people photo in Other.
        _leave_other(item, faces)
    _assign_names(items)
    return items, events


def _leave_other(item: Item, faces: dict) -> None:
    """A photo of people does not stay in Other. Screenshots and non-photos can.

    This only moves leftovers that no outing claimed. The people folders are
    the fallback when the shot has a face but no group.
    """
    from organizer.faces import count_people

    asset = item.asset
    if asset.kind != "image" or asset.primary.is_screenshot:
        return
    if OTHER not in item.folder.split("/"):
        return
    people = item.people if item.people > 0 else count_people(faces.get(asset.primary.path))
    if people <= 0:
        return
    year = item.folder.split("/", 1)[0]
    if people == 1:
        sub = ONE
    elif people == 2:
        sub = TWO
    else:
        sub = GROUP
    item.folder = f"{year}/{sub}"
    item.people = people


def _name_joined_days(events: list[Event]) -> None:
    """Give each joined day one folder name, keeping a place they already shared."""
    for event in events:
        if not event.reliable or not event.accepted:
            continue
        name = event.day.isoformat()
        if event.place:
            name += f" {event.place}"
        event.folder = f"{name} ({len(event.assets)})"


def _name_undated(events: list[Event]) -> None:
    """Undated outings keep a plain name, and the count follows the photos now in them."""
    undated = [event for event in events if event.accepted and not event.reliable]
    for index, event in enumerate(undated, 1):
        label = "خروجة" if len(undated) == 1 else f"خروجة {index}"
        if event.place:
            label += f" {event.place}"
        event.folder = f"{label} ({len(event.assets)})"

"""Deleting photos: to the Windows Recycle Bin, or to the program's own bin.

The program's bin is a folder. Unless the user chose one, it is a
"_sortify_trash" folder beside the photo: a delete is then a rename on the same
drive, never a copy, and every scan skips the folder like the other "_sortify"
folders. A folder the user chose holds everything in one place; a photo from
another drive is copied there. What the bin holds is listed in one index in the
data folder, so a photo is put back where it came from either way.

Files of one shot (the edited copy, the live clip, a sidecar) travel together.
"""
from __future__ import annotations

from lang import T

import json
import os
import threading
import time
from pathlib import Path

from .apply import _free_name, move_file
from .faces import CACHE_DIR, thumb_path
from .scan import shot_files

FOLDER = "_sortify_trash"
INDEX = CACHE_DIR / "trash.json"
TO_RECYCLE, TO_APP = "recycle", "app"
_lock = threading.Lock()  # deletes run off the window thread


def delete(paths: list[Path], to: str = TO_RECYCLE, folder: Path | None = None) -> list[str]:
    """Delete photos with the files that belong to them. Returns what went wrong, one line each.
    *folder* is where the program's bin is kept, or None for a folder beside each photo."""
    shots = shot_files([Path(p) for p in paths])
    if to == TO_APP:
        return _to_app_bin(shots, folder)
    try:
        to_recycle_bin([f for shot in shots for f in shot])
    except OSError as e:
        return [str(e)]
    return [T("{0}: لسه في مكانه.").format(shot[0].name) for shot in shots if shot[0].exists()]


def to_recycle_bin(files: list[Path]) -> None:
    """Send files to the Windows Recycle Bin, where Restore puts them back."""
    existing = [str(Path(f).resolve()) for f in files if Path(f).exists()]
    if not existing:
        return
    import pythoncom
    from win32com.shell import shell, shellcon

    pythoncom.CoInitialize()
    try:
        # FOF_WANTNUKEWARNING: a drive with no Recycle Bin (a USB stick, a network share) deletes for
        # good, so there Windows asks first instead of doing it silently.
        flags = (shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT
                 | shellcon.FOF_WANTNUKEWARNING)
        code, aborted = shell.SHFileOperation((0, shellcon.FO_DELETE, "\0".join(existing) + "\0", None, flags))
    finally:
        pythoncom.CoUninitialize()
    if code or aborted:
        raise OSError(T("ويندوز ما نقلش الملفات لسلة المحذوفات."))


# ------------------------------------------------------- the program's bin

def _load() -> list[dict]:
    try:
        rows = json.loads(INDEX.read_text("utf-8"))
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    tmp = INDEX.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    os.replace(tmp, INDEX)


def _to_app_bin(shots: list[list[Path]], folder: Path | None = None) -> list[str]:
    errors, new = [], []
    for shot in shots:
        try:
            thumb = str(thumb_path(shot[0]))  # the cached thumbnail is named after where the file is now
        except OSError:
            thumb = ""
        moved: list[dict] = []
        try:
            for src in shot:
                bin_dir = Path(folder) if folder else src.parent / FOLDER
                bin_dir.mkdir(parents=True, exist_ok=True)
                dst = _free_name(bin_dir / src.name)
                move_file(src, dst)
                moved.append({"from": str(src), "at": str(dst)})
        except OSError as e:
            errors.append(f"{shot[0].name}: {e}")
            for rec in moved:  # a shot is deleted whole or not at all
                try:
                    move_file(Path(rec["at"]), Path(rec["from"]))
                except OSError:
                    pass
            continue
        new.append({"name": shot[0].name, "when": time.time(), "thumb": thumb, "files": moved})
    if new:
        with _lock:
            _save(_load() + new)
    return errors


def held() -> list[dict]:
    """What the program's bin holds, newest first. Rows whose files are gone are forgotten."""
    with _lock:
        rows = _load()
        kept = []
        for row in rows:
            files = [f for f in row.get("files") or [] if Path(f.get("at", "")).is_file()]
            if files:
                kept.append({**row, "files": files})
        if kept != rows:
            _save(kept)
    return sorted(kept, key=lambda r: -r.get("when", 0))


def restore(rows: list[dict]) -> list[str]:
    """Put shots back where they were deleted from (under a free name if that one is taken now)."""
    errors = []
    for row in rows:
        for rec in row["files"]:
            src, dst = Path(rec["at"]), Path(rec["from"])
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                move_file(src, _free_name(dst))
            except OSError as e:
                errors.append(f"{src.name}: {e}")
    _tidy(rows)
    return errors


def purge(rows: list[dict]) -> list[str]:
    """Send shots on from the program's bin to the Windows Recycle Bin."""
    try:
        to_recycle_bin([Path(rec["at"]) for row in rows for rec in row["files"]])
    except OSError as e:
        return [str(e)]
    _tidy(rows)
    return []


def _tidy(rows: list[dict]) -> None:
    """Remove bin folders that were just emptied. A folder the user chose is theirs and stays."""
    for folder in {Path(rec["at"]).parent for row in rows for rec in row["files"]}:
        if folder.name != FOLDER:
            continue
        try:
            folder.rmdir()  # fails, as it should, while anything is still in it
        except OSError:
            pass

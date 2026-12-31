"""Carry out a plan (move or copy) and undo it.

Safety rules:
* an existing file is never overwritten;
* every completed operation is written to a log file as it happens, so a
  run that is interrupted half way can still be undone;
* file contents are never modified.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from .plan import Item

LOG_DIR = "_sortify_log"


def _free_name(target: Path) -> Path:
    if not target.exists():
        return target
    n = 2
    while True:
        cand = target.with_name(f"{target.stem} ({n}){target.suffix}")
        if not cand.exists():
            return cand
        n += 1


def move_file(src: Path, dst: Path) -> None:
    """Move so that the file is never left in both places.

    On the same drive this is a rename, which either happens or does not. If
    another program has the file open, wait a moment and retry, then give up
    with the file still where it was. Only a move to another drive copies,
    and there the copy is removed again if the original cannot be deleted."""
    last: OSError | None = None
    for _ in range(5):
        try:
            os.rename(src, dst)
            return
        except PermissionError as e:  # open elsewhere (viewer, antivirus, ...)
            last = e
            time.sleep(0.5)
        except OSError as e:
            if os.path.splitdrive(os.path.abspath(src))[0].lower() == \
                    os.path.splitdrive(os.path.abspath(dst))[0].lower():
                raise
            last = None
            break
    if last is not None:
        raise last
    shutil.copy2(src, dst)
    try:
        if os.path.getsize(dst) != os.path.getsize(src):
            raise OSError("copy is incomplete")
        os.unlink(src)
    except OSError:
        try:
            os.unlink(dst)
        except OSError:
            pass
        raise


def place_of(folder: str, root: Path, places: dict[str, str] | None) -> Path:
    """Where a plan folder really goes. *places* sends a folder (and everything
    under it) into another directory, keeping the folder's own name:
    {"2024/1 - Events": "E:/Trips"} puts "2024/1 - Events/x" in "E:/Trips/1 - Events/x"."""
    best = ""
    for key in places or {}:
        if (folder == key or folder.startswith(key + "/")) and len(key) > len(best):
            best = key
    if not best:
        return root / folder
    return Path(places[best]) / best.rsplit("/", 1)[-1] / folder[len(best):].lstrip("/")


def apply_plan(items: list[Item], dest_root: str | os.PathLike, mode: str = "move",
               progress=None, cancelled=None, places: dict[str, str] | None = None,
               fix_dates: bool = False) -> Path:
    """Move or copy every file of the plan. Returns the log file path.
    fix_dates stamps each file with the date its shot was taken, when that is known
    from the picture itself or its name; the old stamp goes in the log for undo."""
    if mode not in ("move", "copy"):
        raise ValueError(mode)
    root = Path(dest_root)
    log_dir = root / LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{mode}.jsonl"

    total = sum(len(it.moves) for it in items)
    done = 0
    with open(log_path, "w", encoding="utf-8") as log:
        used = sorted({str(Path(place)) for key, place in (places or {}).items()
                       if any(it.folder == key or it.folder.startswith(key + "/") for it in items)})
        log.write(json.dumps({"mode": mode, "dest": str(root), "total": total, "places": used},
                             ensure_ascii=False) + "\n")
        for it in items:
            folder = place_of(it.folder, root, places)
            folder.mkdir(parents=True, exist_ok=True)
            for src, name in it.moves:
                if cancelled and cancelled():
                    return log_path
                rec = {"src": str(src)}
                try:
                    dst = _free_name(folder / name)
                    if mode == "move":
                        move_file(src, dst)
                    else:
                        shutil.copy2(str(src), str(dst))
                    rec["dst"] = str(dst)
                    taken = getattr(it.asset, "taken", None)
                    if fix_dates and taken and it.asset.primary.date_source in ("exif", "video", "name"):
                        try:
                            old = dst.stat().st_mtime
                            stamp = taken.timestamp()
                            if abs(old - stamp) > 2:
                                os.utime(dst, (stamp, stamp))
                                rec["mtime"] = old
                        except (OSError, OverflowError, ValueError):
                            pass
                except OSError as e:
                    rec["error"] = str(e)
                log.write(json.dumps(rec, ensure_ascii=False) + "\n")
                log.flush()
                done += 1
                if progress:
                    progress(done, total)
    return log_path


def last_log(dest_root: str | os.PathLike) -> Path | None:
    logs = sorted((Path(dest_root) / LOG_DIR).glob("*.jsonl"))
    logs = [p for p in logs if not p.name.endswith(".undone.jsonl")]
    return logs[-1] if logs else None


def undo(log_path: str | os.PathLike, progress=None) -> tuple[int, int]:
    """Reverse a run: moved files go back, copied files are removed.
    Returns (restored, skipped)."""
    log_path = Path(log_path)
    lines = [json.loads(x) for x in log_path.read_text("utf-8").splitlines() if x.strip()]
    head, recs = lines[0], [r for r in lines[1:] if "dst" in r]
    restored = skipped = 0
    folders: set[Path] = set()
    for i, r in enumerate(reversed(recs), 1):
        src, dst = Path(r["src"]), Path(r["dst"])
        try:
            if not dst.exists():
                skipped += 1
            elif head["mode"] == "move":
                if src.exists():
                    skipped += 1
                else:
                    src.parent.mkdir(parents=True, exist_ok=True)
                    move_file(dst, src)
                    if "mtime" in r:
                        try:
                            os.utime(src, (r["mtime"], r["mtime"]))
                        except OSError:
                            pass
                    restored += 1
            else:
                if src.exists() and src.stat().st_size == dst.stat().st_size:
                    dst.unlink()
                    restored += 1
                else:
                    skipped += 1  # the original is gone: keep the only copy
            folders.add(dst.parent)
        except OSError:
            skipped += 1
        if progress:
            progress(i, len(recs))

    # empty folders the run left behind go, up to (never including) the place they were put in
    roots = [Path(head["dest"])] + [Path(p) for p in head.get("places", [])]
    for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        d = folder
        inside = [r for r in roots if r in d.parents]
        if not inside:
            continue
        root = max(inside, key=lambda r: len(r.parts))
        while d != root and root in d.parents:
            try:
                d.rmdir()  # only succeeds when empty
            except OSError:
                break
            d = d.parent
    os.replace(log_path, log_path.with_suffix(".undone.jsonl"))  # two runs in one second share a name
    return restored, skipped

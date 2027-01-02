"""Carry out a plan (move or copy) and undo it.

Safety rules:
* an existing file is never overwritten unless the user chose to replace it, and
  then it is kept in the run's log folder, so undo puts it back;
* every completed operation is written to a log file as it happens, so a
  run that is interrupted half way can still be undone;
* file contents are never modified.

When a file would land on a name already taken (in the folder, or by a photo this
same run put there), the caller says what to do, as Explorer asks: REPLACE, SKIP
(the photo stays where it is) or RENAME (keep both, "IMG_0001 (2).jpg"). A photo
and the files that go with it (RAW, edited copy, live clip) are decided together.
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
REPLACE, SKIP, RENAME = "replace", "skip", "rename"


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def _clashes(pairs: list[tuple[Path, Path]], claimed: set[str]) -> bool:
    """Whether any file of a photo would land on a name taken by another file."""
    return any((dst.exists() and not _same_file(src, dst)) or str(dst).lower() in claimed for src, dst in pairs)


def _targets(it: Item, root: Path, places: dict[str, str] | None) -> tuple[Path, list[tuple[Path, Path]]]:
    folder = place_of(it.folder, root, places)
    return folder, [(Path(src), folder / name) for src, name in it.moves]


def clashes(items: list[Item], dest_root: str | os.PathLike, places: dict[str, str] | None = None) -> list[Item]:
    """The photos of the plan that would land on a name already taken, looked at before
    anything moves, so the user can be asked once."""
    root, claimed, out = Path(dest_root), set(), []
    for it in items:
        _folder, pairs = _targets(it, root, places)
        if _clashes(pairs, claimed):
            out.append(it)
        claimed.update(str(dst).lower() for _src, dst in pairs)
    return out


def _free_name(target: Path) -> Path:
    """*target*, or the first "name (n)" beside it that no file has. The bin uses it to put a photo back."""
    if not target.exists():
        return target
    n = 2
    while True:
        cand = target.with_name(f"{target.stem} ({n}){target.suffix}")
        if not cand.exists():
            return cand
        n += 1


def _free_suffix(pairs: list[tuple[Path, Path]], claimed: set[str]) -> list[tuple[Path, Path]]:
    """The same files under the first free " (n)" name: one n for the whole photo, so its files stay paired."""
    n = 2
    while True:
        renamed = [(src, dst.with_name(f"{dst.stem} ({n}){dst.suffix}")) for src, dst in pairs]
        if not _clashes(renamed, claimed):
            return renamed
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
               fix_dates: bool = False, on_clash: str = RENAME) -> Path:
    """Move or copy every file of the plan. Returns the log file path.
    fix_dates stamps each file with the date its shot was taken, when that is known
    from the picture itself or its name; the old stamp goes in the log for undo.
    on_clash is what to do with a photo whose name is taken: REPLACE, SKIP or RENAME."""
    if mode not in ("move", "copy"):
        raise ValueError(mode)
    if on_clash not in (REPLACE, SKIP, RENAME):
        raise ValueError(on_clash)
    root = Path(dest_root)
    log_dir = root / LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{mode}.jsonl"
    kept_dir = log_path.with_suffix("")  # a folder beside the log, holding the files that were replaced

    total = sum(len(it.moves) for it in items)
    done, kept = 0, 0
    claimed: set[str] = set()  # names this run has given, lower case
    with open(log_path, "w", encoding="utf-8") as log:
        used = sorted({str(Path(place)) for key, place in (places or {}).items()
                       if any(it.folder == key or it.folder.startswith(key + "/") for it in items)})
        log.write(json.dumps({"mode": mode, "dest": str(root), "total": total, "places": used},
                             ensure_ascii=False) + "\n")
        for it in items:
            if cancelled and cancelled():
                return log_path
            folder, pairs = _targets(it, root, places)
            folder.mkdir(parents=True, exist_ok=True)
            clash = _clashes(pairs, claimed)
            if clash and on_clash == SKIP:  # left where it is; the log says so
                for src, _dst in pairs:
                    log.write(json.dumps({"src": str(src), "skipped": True}, ensure_ascii=False) + "\n")
                log.flush()
                done += len(pairs)
                if progress:
                    progress(done, total)
                continue
            if clash and on_clash == RENAME:
                pairs = _free_suffix(pairs, claimed)
            for src, dst in pairs:
                rec = {"src": str(src), "dst": str(dst)}  # dst stays in the log even when the write fails
                try:
                    if clash and on_clash == REPLACE and dst.exists() and not _same_file(src, dst):
                        kept_dir.mkdir(parents=True, exist_ok=True)  # the file replaced is kept, for undo
                        kept += 1
                        aside = kept_dir / f"{kept}_{dst.name}"
                        move_file(dst, aside)
                        rec["replaced"] = str(aside)
                    if _same_file(src, dst):
                        pass  # already there: the plan points a file at itself
                    elif mode == "move":
                        move_file(src, dst)
                    else:
                        shutil.copy2(str(src), str(dst))
                    claimed.add(str(dst).lower())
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
                    if "replaced" not in rec:
                        del rec["dst"]  # nothing of this run is at dst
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
    head, recs = lines[0], [r for r in lines[1:] if "dst" in r or "replaced" in r]
    restored = skipped = 0
    folders: set[Path] = set()
    for i, r in enumerate(reversed(recs), 1):
        src = Path(r["src"])
        dst = Path(r["dst"]) if "dst" in r else None
        back = False  # the file this run put at dst is gone from there again
        try:
            if dst is None:
                back = True  # the run set the old file aside and then failed: only that is put back
            elif not dst.exists():
                if "replaced" in r and not Path(r["replaced"]).exists():
                    skipped += 1
                back = "replaced" in r  # this run's file is not there: the one it replaced can go back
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
                    back = True
            else:
                if src.exists() and src.stat().st_size == dst.stat().st_size:
                    dst.unlink()
                    restored += 1
                    back = True
                else:
                    skipped += 1  # the original is gone: keep the only copy
            if "replaced" in r:
                aside, where = Path(r["replaced"]), Path(r["dst"])
                if back and aside.exists() and not where.exists():
                    move_file(aside, where)  # the file that was replaced goes back to its place
                    folders.add(where.parent)
                elif aside.exists():
                    skipped += 1
            if dst is not None:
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
    kept_dir = log_path.with_suffix("")
    try:
        kept_dir.rmdir()  # only when every replaced file went back
    except OSError:
        pass
    os.replace(log_path, log_path.with_suffix(".undone.jsonl"))  # two runs in one second share a name
    return restored, skipped

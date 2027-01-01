"""The library: a destination folder that earlier runs already sorted into.

Sorting into it again should feel like adding to one collection, not starting
over: shots it already holds are left out, and a shot taken during an outing
that already has a folder joins that folder. The library is described by an
index kept in its own log folder, rebuilt cheaply from the files' sizes and
times, so moving or deleting things by hand never leaves it wrong."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .apply import LOG_DIR
from .plan import EVENTS
from .scan import MediaFile, kind_of, program_owned, read_date

INDEX_NAME = "library.json"
INDEX_VERSION = 1


@dataclass
class Outing:
    folder: str  # relative to the library root, "/"-separated
    start: datetime
    end: datetime
    shots: int


@dataclass
class Library:
    root: Path
    files: dict[str, dict] = field(default_factory=dict)  # relative path -> {"size", "mtime", "taken", "source", "sha"}
    outings: list[Outing] = field(default_factory=list)
    _by_size: dict[int, list[str]] = field(default_factory=dict)
    _dirty: bool = False

    def __len__(self) -> int:
        return len(self.files)

    def _sha(self, rel: str) -> str:
        row = self.files[rel]
        if not row.get("sha"):
            try:
                row["sha"] = _sha1(self.root / rel)
            except OSError:
                row["sha"] = "?"
            self._dirty = True
        return row["sha"]

    def has(self, path: Path) -> bool:
        """Is a file with exactly these bytes already somewhere in the library?"""
        try:
            size = path.stat().st_size
        except OSError:
            return False
        twins = self._by_size.get(size)
        if not twins:
            return False
        try:
            want = _sha1(path)
        except OSError:
            return False
        return any(self._sha(rel) == want for rel in twins)

    def outing_for(self, taken: datetime, gap_minutes: int) -> str | None:
        """Folder of the outing this moment belongs to.

        A known day joins that day's folder. An undated outing still joins
        when the shot falls inside it, or within the gap of its edges.
        """
        # The library day follows the same 04:00 boundary as a new sort.
        # Matching only the clock gap would split a day the library already joined.
        day = (taken - timedelta(hours=4)).date().isoformat()
        for outing in self.outings:
            name = outing.folder.rsplit("/", 1)[-1]
            if name.startswith(day):
                return outing.folder
        gap = timedelta(minutes=gap_minutes)
        best, best_far = None, None
        for o in self.outings:
            if o.start - gap <= taken <= o.end + gap:
                far = max(o.start - taken, taken - o.end, timedelta(0))
                if best is None or far < best_far:
                    best, best_far = o.folder, far
        return best

    def save(self) -> None:
        if not self._dirty:
            return
        target = self.root / LOG_DIR / INDEX_NAME
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": INDEX_VERSION, "files": self.files}, ensure_ascii=False), "utf-8")
            os.replace(tmp, target)
            self._dirty = False
        except OSError:
            pass  # a read-only library still works, it is just read again next time


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def looks_like_one(root: Path) -> bool:
    """Has this folder been sorted into before? Trash alone does not count."""
    try:
        if not root.is_dir():
            return False
        folders = [
            p for p in root.iterdir()
            if p.is_dir() and not p.name.startswith("_") and p.name.lower() != "trash"
        ]
        if not folders:
            return False
        if (root / LOG_DIR).is_dir():
            return True
        return any(p.name[:4].isdigit() for p in folders)
    except OSError:
        return False


def load(root: Path, progress=lambda done, total: None, cancelled=lambda: False) -> Library:
    """Read the library, reusing what the index already knows about unchanged files."""
    root = Path(root)
    lib = Library(root)
    old: dict[str, dict] = {}
    try:
        blob = json.loads((root / LOG_DIR / INDEX_NAME).read_text("utf-8"))
        if blob.get("version") == INDEX_VERSION:
            old = blob["files"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        paths = [p for p in root.rglob("*") if p.is_file() and not program_owned(p, root)]
    except OSError:
        paths = []
    for n, p in enumerate(paths):
        if cancelled():
            break
        if n % 50 == 0:
            progress(n, len(paths))
        rel = p.relative_to(root).as_posix()
        try:
            st = p.stat()
        except OSError:
            continue
        row = old.get(rel)
        if not row or row.get("size") != st.st_size or abs(row.get("mtime", 0) - st.st_mtime) > 2:
            mf = MediaFile(p, kind_of(p))
            if mf.kind in ("image", "video"):
                read_date(mf)
            row = {"size": st.st_size, "mtime": st.st_mtime,
                   "taken": mf.taken.isoformat() if mf.taken else None, "source": mf.date_source}
            lib._dirty = True
        lib.files[rel] = row
        lib._by_size.setdefault(st.st_size, []).append(rel)
    if set(old) - set(lib.files):
        lib._dirty = True
    progress(len(paths), len(paths))

    spans: dict[str, list[datetime]] = {}
    for rel, row in lib.files.items():
        parts = rel.split("/")
        if EVENTS in parts[:-1] and parts.index(EVENTS) + 1 < len(parts) - 1 and row.get("taken") \
                and row.get("source") in ("exif", "video"):
            folder = "/".join(parts[:parts.index(EVENTS) + 2])
            spans.setdefault(folder, []).append(datetime.fromisoformat(row["taken"]))
    lib.outings = [Outing(folder, min(times), max(times), len(times)) for folder, times in spans.items()]
    lib.save()
    return lib

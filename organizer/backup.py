"""Is everything in one place also in another? For checking a backup before deleting.

Two folders are compared by content: a file counts as backed up when a file
with the same bytes exists anywhere in the backup, whatever its name or
sub-folder. A phone is compared by name and size, because hashing files over
the cable would take hours. Nothing is changed by a comparison."""
from __future__ import annotations

from lang import T

import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Report:
    total: int = 0
    found: int = 0
    renamed: int = 0  # found, but under another name or in another sub-folder
    missing: list[tuple[str, int]] = field(default_factory=list)  # (path inside the source, bytes)
    unreadable: list[str] = field(default_factory=list)
    by_content: bool = True
    stopped: bool = False

    @property
    def missing_bytes(self) -> int:
        return sum(size for _name, size in self.missing)


def _files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file()
                  and not any(part.startswith("_sortify") for part in p.relative_to(root).parts))


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def compare_folders(source: Path, backup: Path, progress=lambda text, done, total: None,
                    cancelled=lambda: False) -> Report:
    source, backup = Path(source), Path(backup)
    rep = Report()
    progress(T("بقرا قايمة الملفات…"), 0, 0)
    mine = _files(source)
    by_size: dict[int, list[Path]] = {}
    for p in _files(backup):
        try:
            by_size.setdefault(p.stat().st_size, []).append(p)
        except OSError:
            pass
    hashes: dict[Path, str] = {}

    def digest(p: Path) -> str | None:
        if p not in hashes:
            try:
                hashes[p] = _sha1(p)
            except OSError:
                hashes[p] = ""
        return hashes[p] or None

    rep.total = len(mine)
    for n, p in enumerate(mine):
        if cancelled():
            rep.stopped = True
            break
        if n % 20 == 0:
            progress(T("بقارن الملفات بالنسخة…"), n, len(mine))
        rel = p.relative_to(source).as_posix()
        try:
            size = p.stat().st_size
        except OSError:
            rep.unreadable.append(rel)
            continue
        twins = by_size.get(size, [])
        if not twins:
            rep.missing.append((rel, size))
            continue
        want = digest(p)
        if want is None:
            rep.unreadable.append(rel)
            continue
        twins.sort(key=lambda t: t.name.lower() != p.name.lower())  # the same name is the likeliest match
        match = next((t for t in twins if digest(t) == want), None)
        if match is None:
            rep.missing.append((rel, size))
        else:
            rep.found += 1
            if match.relative_to(backup).as_posix().lower() != rel.lower():
                rep.renamed += 1
    progress(T("بقارن الملفات بالنسخة…"), len(mine), len(mine))
    return rep


def compare_phone(backup: Path, progress=lambda text, done, total: None, cancelled=lambda: False) -> Report:
    """Which files on the plugged-in phone are not in *backup* (by name and size)."""
    from . import iphone

    rep = Report(by_content=False)
    progress(T("بقرا قايمة ملفات النسخة…"), 0, 0)
    have: dict[int, list[str]] = {}
    for p in _files(Path(backup)):
        try:
            have.setdefault(p.stat().st_size, []).append(p.stem.lower())
        except OSError:
            pass
    listed = iphone.list_files(progress, cancelled)
    if listed is None:
        rep.stopped = True
        return rep
    for folder, name, size in listed:
        rep.total += 1
        stem = os.path.splitext(name)[0].lower()
        # an import renames a clashing file "IMG_0001 (2)": same size, name starts the same
        if size and any(s == stem or s.startswith(stem + " (") for s in have.get(size, [])):
            rep.found += 1
        else:
            rep.missing.append((f"{folder}/{name}", size or 0))
    return rep


def copy_missing(source: Path, backup: Path, missing: list[tuple[str, int]],
                 progress=lambda text, done, total: None, cancelled=lambda: False) -> tuple[int, list[str]]:
    """Copy the missing files into the backup, at the same sub-path they have in the source.
    Returns (copied, names that failed)."""
    source, backup = Path(source), Path(backup)
    copied, failed = 0, []
    for n, (rel, _size) in enumerate(missing):
        if cancelled():
            break
        progress(T("بنسخ الناقص للنسخة…"), n, len(missing))
        src = source / rel
        target = backup / rel
        k = 2
        while target.exists():  # another file already has this name: keep both
            target = (backup / rel).with_name(f"{Path(rel).stem} ({k}){Path(rel).suffix}")
            k += 1
        part = target.with_name(target.name + ".part")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, part)
            if part.stat().st_size != src.stat().st_size:
                raise OSError("size differs after the copy")
            os.replace(part, target)
            copied += 1
        except OSError as err:
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
            failed.append(f"{rel} — {err}")
    progress(T("بنسخ الناقص للنسخة…"), len(missing), len(missing))
    return copied, failed

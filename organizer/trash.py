"""Deleted photos wait in the library trash until they are restored or sent on.

The folder is created only when the first photo is deleted. Files that belong
together travel with the photo. A Recycle Bin delete starts from this folder,
so Restore in Windows puts the files back here.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .apply import _free_name, move_file
from .scan import IMAGE_EXTS, VIDEO_EXTS, scan

FOLDER = "trash"
INDEX = ".sortify_trash.json"
TO_TRASH = "trash"
TO_RECYCLE = "recycle"


class Trash:
    """The app trash that lives inside the default save folder."""

    def __init__(self, library: Path):
        self.library = Path(library)

    @property
    def folder(self) -> Path:
        return self.library / FOLDER

    @property
    def index_file(self) -> Path:
        return self.folder / INDEX

    def holds(self, path: Path) -> bool:
        try:
            Path(path).resolve().relative_to(self.folder.resolve())
            return self.folder.exists()
        except (OSError, ValueError):
            return False

    def _ensure(self) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.index_file.read_text("utf-8"))
            rows = data.get("items") if isinstance(data, dict) else data
            return list(rows) if isinstance(rows, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, items: list[dict]) -> None:
        self._ensure()
        self.index_file.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2), "utf-8")

    def _bundles(self, paths: list[Path]) -> list[list[Path]]:
        groups: list[list[Path]] = []
        seen: set[Path] = set()
        scanned: dict[Path, list] = {}
        for raw in paths:
            path = Path(raw)
            if not path.is_file():
                continue
            key = _resolved(path)
            if key in seen:
                continue
            parent = path.parent
            if parent not in scanned:
                try:
                    scanned[parent] = scan(parent, recursive=False)
                except OSError:
                    scanned[parent] = []
            members = [path]
            for asset in scanned[parent]:
                if key in {_resolved(m) for m in asset.paths} or path in asset.paths:
                    members = [m for m in asset.paths if m.is_file()]
                    break
            kept = []
            for member in members:
                mk = _resolved(member)
                if mk in seen:
                    continue
                seen.add(mk)
                kept.append(member)
            if kept:
                groups.append(kept)
        return groups

    def put(self, paths: list[Path]) -> tuple[int, list[str]]:
        """Move photos into trash. Returns (photos moved, errors)."""
        folder = self._ensure()
        items = self._load()
        moved, errors = 0, []
        for members in self._bundles(paths):
            if any(self.holds(m) for m in members):
                errors.append(f"{members[0].name}: الصورة دي في سلة المهملات أصلًا.")
                continue
            stored = []
            try:
                for src in members:
                    dst = _free_name(folder / src.name)
                    move_file(src, dst)
                    stored.append({"original": str(src), "stored": str(dst)})
            except OSError as e:
                errors.append(f"{members[0].name}: {e}")
                for rec in stored:
                    src, dst = Path(rec["original"]), Path(rec["stored"])
                    try:
                        if dst.exists() and not src.exists():
                            src.parent.mkdir(parents=True, exist_ok=True)
                            move_file(dst, src)
                    except OSError:
                        pass
                continue
            items.append({
                "name": Path(stored[0]["original"]).name,
                "original": stored[0]["original"],
                "stored": stored[0]["stored"],
                "members": stored,
                "when": time.time(),
            })
            moved += 1
        if moved or items:
            self._save(items)
        return moved, errors

    def items(self) -> list[dict]:
        """Groups whose files are still in the trash folder."""
        if not self.folder.is_dir():
            return []
        known, claimed = [], set()
        for row in self._load():
            members = [m for m in row.get("members") or [] if Path(m.get("stored", "")).is_file()]
            if not members:
                continue
            row = dict(row)
            row["members"] = members
            row["stored"] = members[0]["stored"]
            known.append(row)
            claimed.update(str(_resolved(Path(m["stored"]))) for m in members)
        extras = []
        try:
            files = sorted(p for p in self.folder.iterdir() if p.is_file() and p.name != INDEX)
        except OSError:
            files = []
        for path in files:
            if path.suffix.lower() not in IMAGE_EXTS | VIDEO_EXTS:
                continue
            if str(_resolved(path)) in claimed:
                continue
            extras.append({
                "name": path.name,
                "original": "",
                "stored": str(path),
                "members": [{"original": "", "stored": str(path)}],
                "when": path.stat().st_mtime,
            })
        return known + extras

    def restore(self, rows: list[dict]) -> tuple[int, list[str]]:
        restored, errors = 0, []
        for row in rows:
            members = row.get("members") or [{"original": row.get("original"), "stored": row.get("stored")}]
            ok = True
            for rec in members:
                src = Path(rec.get("stored") or "")
                original = rec.get("original") or ""
                if not src.is_file():
                    continue
                if original:
                    dest = Path(original)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists():
                        dest = _free_name(dest)
                else:
                    dest = _free_name(self.library / src.name)
                try:
                    move_file(src, dest)
                except OSError as e:
                    errors.append(f"{src.name}: {e}")
                    ok = False
            if ok:
                restored += 1
        self._forget_gone()
        return restored, errors

    def recycle(self, rows: list[dict]) -> tuple[int, list[str]]:
        """Send trash groups to the Recycle Bin. The index stays, so a Windows restore returns here."""
        sent, errors = 0, []
        for row in rows:
            files = [Path(m["stored"]) for m in row.get("members") or [] if m.get("stored")]
            try:
                send_to_recycle(files)
                sent += 1
            except OSError as e:
                name = row.get("name") or (files[0].name if files else "?")
                errors.append(f"{name}: {e}")
        return sent, errors

    def recycle_from(self, paths: list[Path]) -> tuple[int, list[str]]:
        """Send photos to the Recycle Bin from where they are. Nothing is copied into trash first."""
        return delete_now(paths)

    def _forget_gone(self) -> None:
        if not self.folder.is_dir():
            return
        kept = []
        for row in self._load():
            left = [m for m in row.get("members") or [] if Path(m.get("stored", "")).is_file()]
            if left:
                row = dict(row)
                row["members"] = left
                row["stored"] = left[0]["stored"]
                kept.append(row)
        self._save(kept)


def _resolved(path: Path) -> Path:
    try:
        return Path(path).resolve()
    except OSError:
        return Path(path)


def delete_now(paths: list[Path]) -> tuple[int, list[str]]:
    """Delete photos from their folder into the Windows Recycle Bin.

    Companion files of the same shot go with it. Nothing is moved into the
    app trash folder first, so a large photo is not copied across drives.
    """
    import pythoncom

    pythoncom.CoInitialize()
    try:
        groups = Trash(Path("."))._bundles([Path(p) for p in paths])
        files = [member for group in groups for member in group]
        if not files:
            return 0, []
        try:
            send_to_recycle(files)
        except OSError as e:
            left = [p.name for p in paths if Path(p).exists()]
            if left:
                return 0, [f"{name}: {e}" for name in left[:8]]
            raise
        gone = sum(1 for raw in paths if not Path(raw).exists())
        errors = [f"{Path(raw).name}: الصورة لسه في مكانها." for raw in paths if Path(raw).exists()]
        return gone, errors
    finally:
        pythoncom.CoUninitialize()


def send_to_recycle(paths: list[Path]) -> None:
    """Send files to the Windows Recycle Bin. Restore puts them back where they were."""
    existing = [str(_resolved(p)) for p in paths if Path(p).exists()]
    if not existing:
        return
    from win32com.shell import shell, shellcon

    packed = "\0".join(existing) + "\0\0"
    result = shell.SHFileOperation((
        0, shellcon.FO_DELETE, packed, None,
        shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT,
    ))
    code = result[0] if isinstance(result, tuple) else result
    aborted = result[1] if isinstance(result, tuple) and len(result) > 1 else 0
    if code or aborted:
        raise OSError("ويندوز ما قدرش ينقل الملفات لسلة المحذوفات.")

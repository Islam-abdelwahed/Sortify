"""Per-user folders. Nothing here is stored in the project or in git."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

_READY = False


def app_root() -> Path:
    """This Windows user's Sortify data, under Local AppData."""
    global _READY
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    root = base / "Sortify"
    root.mkdir(parents=True, exist_ok=True)
    if not _READY:
        _migrate(root)
        _READY = True
    return root


def home_dir() -> Path:
    folder = app_root() / "home"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _migrate(root: Path) -> None:
    """Copy an older ~/.sortify folder into AppData once, without removing the old copy."""
    old = Path.home() / ".sortify"
    if not old.is_dir():
        return
    for item in old.iterdir():
        dest = root / item.name
        if dest.exists():
            continue
        try:
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
        except OSError:
            pass

"""The small picture of a photo or a video, for the photo grids.

A thumbnail already on disk is read; one that is missing is made from the file and kept, so
the next time it is only read. This runs on the grids' loader thread, never on the window's.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtGui import QImage

from organizer import faces
from organizer import scan as _scan


def load(path: str) -> QImage | None:
    """The thumbnail of the file at *path*, or None when it cannot be read as a picture."""
    source = Path(path)
    thumb = faces.thumb_path(source)
    if not thumb.exists() and not _make(source, thumb):
        return None
    image = QImage(str(thumb))
    return None if image.isNull() else image


def _make(source: Path, thumb: Path) -> bool:
    try:
        if source.suffix.lower() in _scan.VIDEO_EXTS:
            im = faces._video_frame(source)
            if im is None:
                return False
        else:
            with Image.open(source) as src:
                src.draft("RGB", (faces.THUMB_SIDE * 2, faces.THUMB_SIDE * 2))  # fast path for JPEG
                im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((faces.THUMB_SIDE, faces.THUMB_SIDE))
        thumb.parent.mkdir(parents=True, exist_ok=True)
        part = thumb.with_suffix(".part")  # written whole, then named: a reader never sees half a file
        im.save(part, "JPEG", quality=80)
        part.replace(thumb)
        return True
    except Exception:
        return False


def install() -> None:
    """Tell the photo grids where their pictures come from."""
    import ui_theme as ui

    ui.thumb_source = load

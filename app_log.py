"""Plain text log for this copy of Sortify.

The file lives in the app's own folder, next to the rest of this user's data.
"""
from __future__ import annotations

import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

from app_paths import app_root

_LOCK = threading.Lock()
_MAX_BYTES = 1_000_000
_INSTALLED = False


def log_path() -> Path:
    return app_root() / "log.txt"


def write(message: str) -> None:
    """Add one stamped line. A failure to write must never stop the app."""
    text = " ".join(str(message).split())
    if not text:
        return
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n"
    try:
        path = log_path()
        with _LOCK:
            if path.exists() and path.stat().st_size > _MAX_BYTES:
                path.replace(path.with_name("log.old.txt"))
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass


def write_error(title: str, detail: str) -> None:
    write(title)
    for line in str(detail).splitlines():
        write("  " + line)


def install() -> Path:
    """Create the log and catch errors that would otherwise disappear."""
    global _INSTALLED
    path = log_path()
    if not _INSTALLED:
        sys.excepthook = _hook
        threading.excepthook = _thread_hook
        _INSTALLED = True
    write("Sortify started")
    return path


def _hook(kind, value, tb) -> None:
    write_error("Uncaught error", "".join(traceback.format_exception(kind, value, tb)))
    sys.__excepthook__(kind, value, tb)


def _thread_hook(args) -> None:
    detail = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    write_error("Background error", detail)

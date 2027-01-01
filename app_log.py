"""A plain text log beside the rest of the program's data: what was started, how big it was, and
every error, including the ones that would otherwise vanish with a background thread.

It holds folder paths, counts and error text. It stays on this computer.
"""
from __future__ import annotations

import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

NAME = "log.txt"
MAX_BYTES = 1_000_000  # then the file becomes log.old.txt and a new one starts
_lock = threading.Lock()


def log_path() -> Path:
    from organizer.faces import CACHE_DIR  # read when used, so it follows the data folder

    return CACHE_DIR / NAME


def write(message: str) -> None:
    """Add one stamped line. Failing to write must never stop the program."""
    text = " ".join(str(message).split())
    if not text:
        return
    try:
        path = log_path()
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > MAX_BYTES:
                path.replace(path.with_name("log.old.txt"))
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")
    except OSError:
        pass


def write_error(title: str, detail: str) -> None:
    write(title)
    for line in str(detail).splitlines():
        write("  " + line)


def install() -> None:
    """Log errors nothing else catches, on the window thread and on any other."""
    def on_error(kind, value, tb):
        write_error("Uncaught error", "".join(traceback.format_exception(kind, value, tb)))
        sys.__excepthook__(kind, value, tb)

    def on_thread_error(args):
        write_error("Background error",
                    "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))

    sys.excepthook = on_error
    threading.excepthook = on_thread_error
    write("Sortify started")

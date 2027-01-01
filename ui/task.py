"""Work done off the interface's thread, with progress and a way to stop it."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QThread, Signal

import app_log


class Task(QThread):
    """Run fn(progress, cancelled) off the UI thread."""

    progress = Signal(str, int, int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.done.emit(self.fn(self.progress.emit, lambda: self._cancel))
        except Exception:
            tb = traceback.format_exc()
            app_log.write_error("Task failed", tb)
            self.failed.emit(tb)

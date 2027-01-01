"""The looks of pictures, kept in one table.

A look is a tiny colour-neutral copy of a photo, as a row of numbers of length 1 (see smart.py).
Comparing every photo of a big folder with every other needs all of them at hand, so they are
kept as half-size numbers in one table and handed out a slice at a time: memory stays at one
copy of the looks whatever is being compared.
"""
from __future__ import annotations

import numpy as np

LOOK_SIDE = 48
LOOK_SIZE = LOOK_SIDE * LOOK_SIDE * 3


class Looks:
    """path -> look. Used like a dict by the code that reads looks; the comparisons take rows."""

    def __init__(self):
        self.table = np.zeros((0, LOOK_SIZE), np.float16)
        self.rows: dict = {}  # path -> its row in the table, or -1 for a picture that could not be read
        self.used = 0

    def __contains__(self, path) -> bool:
        return path in self.rows

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, path) -> np.ndarray | None:
        row = self.rows[path]
        return None if row < 0 else self.table[row].astype(np.float32)

    def __setitem__(self, path, vec) -> None:
        if vec is None or getattr(vec, "shape", None) != (LOOK_SIZE,):
            self.rows[path] = -1
            return
        if self.used == len(self.table):
            self.reserve(max(256, len(self.table)))
        self.table[self.used] = vec
        self.rows[path] = self.used
        self.used += 1

    def reserve(self, more: int) -> None:
        """Make room for *more* looks at once, so a big folder does not grow the table bit by bit."""
        if self.used + more > len(self.table):
            # a little at a time after a lot: grow by a quarter, so the table is not copied for every few
            size = max(self.used + more, len(self.table) + len(self.table) // 4)
            table = np.zeros((size, LOOK_SIZE), np.float16)
            table[:self.used] = self.table[:self.used]
            self.table = table

    def row(self, path) -> int:
        return self.rows.get(path, -1)

    def take(self, rows: np.ndarray) -> np.ndarray:
        """The looks in these rows as one matrix; row -1 (no picture) is a row of zeros."""
        rows = np.asarray(rows, dtype=np.int64)
        if not len(self.table):
            return np.zeros((len(rows), LOOK_SIZE), np.float32)
        out = self.table[np.maximum(rows, 0)].astype(np.float32)
        out[rows < 0] = 0.0
        return out

    def clear(self) -> None:
        self.table = np.zeros((0, LOOK_SIZE), np.float16)
        self.rows = {}
        self.used = 0

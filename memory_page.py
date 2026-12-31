"""Face memory gallery: the people Sortify already knows."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

import ui_theme as ui
from organizer import memory

INDEX = Qt.ItemDataRole.UserRole


class MemoryPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(
            "ذاكرة الوشوش",
            "هنا بتتحفظ الوشوش القديمة. لما البرنامج يقرا فولدر، الأشخاص اللي ظهروا بيتسجلوا هنا عشان يفضل فاكرهم."))
        self.grid = ui.HintList()
        self.grid.hint = "لسه مفيش وشوش محفوظة. افتح البحث واختار فولدر فيه أشخاص، والذاكرة هتتملي لوحدها."
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setIconSize(QSize(96, 96))
        self.grid.setGridSize(QSize(124, 142))
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.grid.itemDoubleClicked.connect(self._rename)
        lay.addWidget(self.grid, 1)
        self.refresh()

    def refresh(self):
        self.grid.clear()
        for i, row in enumerate(memory.load()):
            crop = Path(row["crop"])
            icon = QIcon(QPixmap(str(crop))) if crop.exists() else QIcon()
            name = row["name"] or f"شخص {i + 1}"
            item = QListWidgetItem(icon, f"{name}\n{row['photos']} صورة")
            item.setData(INDEX, i)
            item.setToolTip("دبل كليك عشان تسمّي الوش ده")
            self.grid.addItem(item)

    def _rename(self, item: QListWidgetItem):
        index = item.data(INDEX)
        rows = memory.load()
        if not 0 <= index < len(rows):
            return
        text, ok = QInputDialog.getText(self, "تسمية", "اسم الشخص:", text=rows[index]["name"])
        if ok:
            memory.rename(index, text)
            self.refresh()

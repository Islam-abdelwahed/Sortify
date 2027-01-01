"""The people the program knows: name them, or have one forgotten."""
from __future__ import annotations

from lang import T

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QMenu, QMessageBox, QWidget

import ui_theme as ui
from organizer import memory

PERSON = Qt.ItemDataRole.UserRole


class MemoryPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(
            T("الأشخاص"),
            T("الناس اللي البرنامج قابلهم في الفولدرات اللي قراها. دبل كليك على أي وش عشان تسمّيه، "
            "وكليك يمين عشان ينساه. كل ده محفوظ على جهازك بس.")))
        self.grid = ui.HintList()
        self.grid.hint = T("لسه مفيش حد. أول ما تفتح فولدر في صفحة «بحث»، اللي فيه هيظهروا هنا.")
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setIconSize(QSize(96, 96))
        self.grid.setGridSize(QSize(128, 146))
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.grid.itemDoubleClicked.connect(self.rename)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.menu)
        ui.easy_deselect(self.grid)
        lay.addWidget(self.grid, 1)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        self.grid.clear()
        for row in memory.load():
            icon = QIcon(row["crop"]) if row["crop"] and Path(row["crop"]).is_file() else ui.glyph_icon(ui.ICON_PEOPLE, 48)
            seen = T("\n{0} صورة").format(row['photos']) if row["photos"] else ""
            item = QListWidgetItem(icon, (row["name"] or T("من غير اسم")) + seen)
            item.setData(PERSON, row)
            self.grid.addItem(item)

    def menu(self, pos):
        item = self.grid.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        name, forget = menu.addAction(T("تسمية…")), menu.addAction(T("انسى الشخص ده"))
        picked = menu.exec(self.grid.viewport().mapToGlobal(pos))
        if picked is name:
            self.rename(item)
        elif picked is forget:
            self.forget(item)

    def rename(self, item: QListWidgetItem):
        row = item.data(PERSON)
        text, ok = QInputDialog.getText(self, T("تسمية"), T("الاسم (سيبه فاضي عشان تشيل الاسم):"), text=row["name"])
        if ok:
            memory.rename(row["id"], text)
            self.refresh()

    def forget(self, item: QListWidgetItem):
        row = item.data(PERSON)
        who = f"«{row['name']}»" if row["name"] else T("الشخص ده")
        ok = QMessageBox.question(self, T("نسيان شخص"), T("البرنامج هينسى {0}: صورة وشه واسمه وبصمته. صوره نفسها زي ما هي في فولدراتها. نكمل؟").format(who))
        if ok == QMessageBox.StandardButton.Yes:
            memory.forget(row["id"])
            self.refresh()

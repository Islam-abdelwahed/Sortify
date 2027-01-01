"""The people the program knows: name them, or have one forgotten."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QMenu, QMessageBox, QWidget

from lang import T
import ui
from organizer import memory

PERSON = Qt.ItemDataRole.UserRole


class PeoplePage(QWidget):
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
        self.count_tag = ui.selectable(self.grid)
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
        if not item.isSelected():  # like Explorer: right-click picks what is under the mouse
            self.grid.clearSelection()
            item.setSelected(True)
        items = self.grid.selectedItems()
        menu = QMenu(self)
        name = menu.addAction(T("تسمية…")) if len(items) == 1 else None
        forget = menu.addAction(T("انسى الشخص ده") if len(items) == 1 else T("انسى المحددين ({0})").format(len(items)))
        picked = menu.exec(self.grid.viewport().mapToGlobal(pos))
        if picked is None:
            return
        if picked is name:
            self.rename(item)
        elif picked is forget:
            self.forget(items)

    def rename(self, item: QListWidgetItem):
        row = item.data(PERSON)
        text, ok = QInputDialog.getText(self, T("تسمية"), T("الاسم (سيبه فاضي عشان تشيل الاسم):"), text=row["name"])
        if ok:
            memory.rename(row["id"], text)
            self.refresh()

    def forget(self, items: list[QListWidgetItem]):
        rows = [item.data(PERSON) for item in items]
        if len(rows) == 1:
            who = f"«{rows[0]['name']}»" if rows[0]["name"] else T("الشخص ده")
            ask = T("البرنامج هينسى {0}: صورة وشه واسمه وبصمته. صوره نفسها زي ما هي في فولدراتها. نكمل؟").format(who)
        else:
            ask = T("البرنامج هينسى {0} أشخاص: صور وشوشهم وأساميهم وبصماتهم. صورهم نفسها زي ما هي في فولدراتها. نكمل؟").format(len(rows))
        if rows and QMessageBox.question(self, T("نسيان شخص"), ask) == QMessageBox.StandardButton.Yes:
            for row in rows:
                memory.forget(row["id"])
            self.refresh()

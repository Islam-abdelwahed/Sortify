"""App trash page, and the one-time question of where deleted photos go."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidgetItem, QMessageBox, QPushButton, QWidget

import ui_theme as ui
from organizer import faces
from organizer.trash import TO_RECYCLE, TO_TRASH, Trash, delete_now

ROW = Qt.ItemDataRole.UserRole


def current() -> Trash:
    return Trash(ui.default_sort_dest())


def saved_choice() -> str | None:
    value = str(ui.load_settings().get("delete_to") or "").strip()
    return value if value in (TO_TRASH, TO_RECYCLE) else None


def ask_choice(parent) -> str | None:
    """Asked the first time a photo is deleted. Settings can change it later."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("حذف الصور")
    box.setText("الصور المحذوفة تروح فين؟")
    box.setInformativeText(
        "السؤال ده هيظهر مرة واحدة، وتقدر تغيّر الاختيار بعدين من الإعدادات.\n\n"
        f"سلة مهملات البرنامج: فولدر trash جوه مكان الحفظ:\n{ui.default_sort_dest()}\n\n"
        "سلة محذوفات ويندوز: لو رجّعت الصورة من هناك، هترجع لفولدر trash بتاع البرنامج.")
    to_app = box.addButton("انقلها لسلة مهملات البرنامج", QMessageBox.ButtonRole.AcceptRole)
    to_win = box.addButton("امسحها لسلة محذوفات ويندوز", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("إلغاء", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    if clicked is to_app:
        ui.save_setting("delete_to", TO_TRASH)
        return TO_TRASH
    if clicked is to_win:
        ui.save_setting("delete_to", TO_RECYCLE)
        return TO_RECYCLE
    return None


class _DeleteJob(QThread):
    """Delete off the window thread, so the photo view stays usable."""

    finished_delete = Signal(int, list)

    def __init__(self, paths: list[Path]):
        super().__init__()
        self.paths = paths

    def run(self):
        try:
            done, errors = delete_now(self.paths)
        except OSError as e:
            done, errors = 0, [str(e)]
        except Exception as e:
            done, errors = 0, [str(e)]
        self.finished_delete.emit(done, errors)


_delete_jobs: list[_DeleteJob] = []
_delete_queue: list[tuple] = []


def ask_delete(parent, paths: list, after=None) -> bool:
    """Delete the photos now, into the Windows Recycle Bin. The window does not wait."""
    paths = [Path(p) for p in paths if p]
    if not paths:
        return False
    _delete_queue.append((parent, paths, after))
    _start_next_delete()
    return True


def _start_next_delete() -> None:
    if _delete_jobs and _delete_jobs[-1].isRunning():
        return
    if not _delete_queue:
        return
    parent, paths, after = _delete_queue.pop(0)
    job = _DeleteJob(paths)
    _delete_jobs.append(job)

    def finished(done, errors):
        if job in _delete_jobs:
            _delete_jobs.remove(job)
        try:
            if after is not None:
                after(paths)
        except RuntimeError:
            pass
        try:
            if errors:
                QMessageBox.warning(parent, "بعض الصور ما اتحذفتش", "\n".join(errors[:8]))
        except RuntimeError:
            pass
        _start_next_delete()

    job.finished_delete.connect(finished)
    job.start()


class TrashPage(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(
            "سلة المهملات",
            "الصور اللي اتشالت من البرنامج. راجعها هنا، رجّع اللي محتاجه، أو أكّد المسح لسلة محذوفات ويندوز."))
        self.where = ui.label("", "status")
        lay.addWidget(self.where)
        self.grid = ui.PhotoGrid(path_of=self._path, extra=self._menu, allow_cut=False, allow_delete=False)
        self.grid.hint = "السلة فاضية. الصور اللي هتتحذف هتظهر هنا."
        self.grid.setIconSize(QSize(160, 160))
        self.grid.setGridSize(QSize(180, 196))
        self.grid.setMinimumHeight(180)
        lay.addWidget(self.grid, 1)
        row = QHBoxLayout()
        self.b_restore = ui.kind(QPushButton("رجّع المحدد"), "primary")
        self.b_restore.clicked.connect(self.restore_selected)
        self.b_recycle = QPushButton("أكّد المسح للمحدد")
        self.b_recycle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_recycle.clicked.connect(self.recycle_selected)
        self.b_empty = ui.kind(QPushButton("فضّي السلة"), "quiet")
        self.b_empty.clicked.connect(self.empty)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        row.addWidget(self.b_restore)
        row.addWidget(self.b_recycle)
        row.addWidget(self.b_empty)
        row.addStretch(1)
        row.addWidget(self.count)
        lay.addLayout(row)
        self.grid.itemSelectionChanged.connect(self._sync)
        self.rows: list[dict] = []

    def _path(self, item):
        if item is None:
            return None
        row = item.data(ROW)
        return Path(row["stored"]) if row else None

    def refresh(self):
        bin_ = current()
        self.where.setText(f"المكان: {bin_.folder}")
        self.rows = bin_.items()
        self.grid.clear()
        for row in self.rows:
            path = Path(row["stored"])
            icon = QIcon()
            thumb = faces.thumb_path(path)
            if thumb.exists():
                icon = QIcon(QPixmap(str(thumb)))
            elif path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}:
                pix = QPixmap(str(path))
                if not pix.isNull():
                    icon = QIcon(pix)
            original = row.get("original") or "مكان أصلي غير معروف"
            item = QListWidgetItem(icon, row.get("name") or path.name)
            item.setData(ROW, row)
            item.setToolTip(f"{path}\nكانت في:\n{original}")
            self.grid.addItem(item)
        n = len(self.rows)
        self.count.setText("السلة فاضية" if not n else f"{n} صورة في السلة")
        self._sync()
        self.changed.emit()

    def _selected(self) -> list[dict]:
        return [it.data(ROW) for it in self.grid.selectedItems() if it.data(ROW)]

    def _sync(self):
        n = len(self._selected())
        self.b_restore.setEnabled(n > 0)
        self.b_recycle.setEnabled(n > 0)
        self.b_empty.setEnabled(bool(self.rows))
        self.b_restore.setText(f"رجّع المحدد ({n})" if n else "رجّع المحدد")
        self.b_recycle.setText(f"أكّد المسح للمحدد ({n})" if n else "أكّد المسح للمحدد")

    def _menu(self, menu, _item) -> dict:
        if not self._selected():
            return {}
        return {
            menu.addAction("رجّع لمكانها"): self.restore_selected,
            menu.addAction("أكّد المسح لسلة محذوفات ويندوز"): self.recycle_selected,
        }

    def restore_selected(self):
        rows = self._selected()
        if not rows:
            return
        done, errors = current().restore(rows)
        self.refresh()
        if errors:
            QMessageBox.warning(self, "بعض الصور ما رجعتش", "\n".join(errors[:8]))
        elif done:
            self.count.setText(f"رجع {done} صورة لمكانها.")

    def recycle_selected(self):
        rows = self._selected()
        if not rows:
            return
        ok = QMessageBox.question(
            self, "تأكيد المسح",
            f"هيتنقل {len(rows)} صورة من سلة البرنامج لسلة محذوفات ويندوز.\n"
            "لو رجّعتها من هناك، هترجع لفولدر trash بتاع البرنامج.\nنكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        done, errors = current().recycle(rows)
        self.refresh()
        if errors:
            QMessageBox.warning(self, "بعض الصور ما اتمسحتش", "\n".join(errors[:8]))
        elif done:
            self.count.setText(f"اتنقل {done} صورة لسلة محذوفات ويندوز.")

    def empty(self):
        if not self.rows:
            return
        ok = QMessageBox.question(
            self, "تفريغ السلة",
            f"كل الـ {len(self.rows)} صورة في السلة هتروح لسلة محذوفات ويندوز.\n"
            "لو رجّعتها من هناك، هترجع لفولدر trash بتاع البرنامج.\nنكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        done, errors = current().recycle(list(self.rows))
        self.refresh()
        if errors:
            QMessageBox.warning(self, "بعض الصور ما اتمسحتش", "\n".join(errors[:8]))
        elif done:
            self.count.setText("اتفضّت السلة.")

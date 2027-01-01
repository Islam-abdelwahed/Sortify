"""Deleting a photo from any panel, and the page of the program's own bin."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QListWidgetItem, QMessageBox, QPushButton, QWidget

from lang import T
import ui
from organizer import trash

ROW = Qt.ItemDataRole.UserRole
ASK_ABOVE = 1  # one photo goes without a question, like in Explorer; more than that is asked once


def target() -> str:
    """Where deleted photos go: the user's choice in the settings, the Recycle Bin unless they changed it."""
    return trash.TO_APP if ui.store.load_settings().get("delete_to") == trash.TO_APP else trash.TO_RECYCLE


def folder() -> Path | None:
    """The folder chosen for the program's bin, or None: then it is a folder beside each photo."""
    text = str(ui.store.load_settings().get("delete_folder") or "").strip().strip('"')
    return Path(text) if text else None


def confirm(parent, count: int, to: str) -> bool:
    chosen = folder()
    where = T("لسلة محذوفات ويندوز") if to != trash.TO_APP else \
        T("لفولدر «{0}» (وتفضل ظاهرة في صفحة «المحذوفات»)").format(chosen) if chosen else T("لسلة البرنامج (صفحة «المحذوفات»)")
    answer = QMessageBox.question(parent, T("حذف الصور"), T("{0} صورة هتتنقل {1}، وتقدر ترجّعها من هناك.\nنكمل؟").format(count, where))
    return answer == QMessageBox.StandardButton.Yes


class _Job(QThread):
    """The delete runs off the window thread, so a big selection does not freeze the window."""

    finished_with = Signal(list)

    def __init__(self, paths: list[Path], to: str, folder: Path | None):
        super().__init__()
        self.paths, self.to, self.folder = paths, to, folder

    def run(self):
        try:
            errors = trash.delete(self.paths, self.to, self.folder)
        except Exception as e:  # whatever went wrong is shown to the user, not lost with the thread
            errors = [str(e)]
        self.finished_with.emit(errors)


_jobs: list[_Job] = []  # keeps running jobs alive


def ask_delete(parent, paths: list, after=None) -> None:
    """Delete *paths* (asking first when it is more than one), then call *after()*."""
    paths = list(dict.fromkeys(Path(p) for p in paths if p))
    to = target()
    if not paths or (len(paths) > ASK_ABOVE and not confirm(parent, len(paths), to)):
        return
    job = _Job(paths, to, folder())
    _jobs.append(job)

    def finished(errors: list):
        _jobs.remove(job)
        try:
            if after is not None:
                after()
            if errors:
                more = T("\n… و{0} كمان").format(len(errors) - 8) if len(errors) > 8 else ""
                QMessageBox.warning(parent, T("بعض الصور ما اتحذفتش"), "\n".join(errors[:8]) + more)
        except RuntimeError:  # the panel was closed while the delete ran
            pass

    job.finished_with.connect(finished)
    job.start()


class TrashPage(QWidget):
    """What the program's bin holds: put it back, or send it on to the Recycle Bin."""

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(
            T("المحذوفات"), T("الصور اللي حذفتها من البرنامج وهي لسه في سلته. رجّع اللي محتاجه، أو ابعتها لسلة محذوفات ويندوز.")))
        self.grid = ui.PhotoGrid(path_of=lambda item: item.data(ROW)["files"][0]["at"], extra=self.menu,
                                 allow_cut=False, allow_delete=False)
        lay.addWidget(self.grid, 1)
        self.summary = ui.label("", "status", wrap=False)
        self.b_empty = ui.kind(QPushButton(T("ابعت الكل لسلة ويندوز")), "quiet")
        self.b_empty.clicked.connect(lambda: self.purge(self.rows()))
        self.b_restore = ui.kind(QPushButton(T("رجّع لمكانها")), "primary")
        self.b_restore.clicked.connect(self.restore)
        foot = ui.bottom_row(self.b_restore, self.b_empty, summary=self.summary,
                             end=[ui.thumb_slider(self.grid, "thumb_trash", 150, 66)])
        lay.addLayout(foot)
        self.grid.itemSelectionChanged.connect(self.sync)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def rows(self) -> list[dict]:
        return [self.grid.item(i).data(ROW) for i in range(self.grid.count())]

    def chosen(self) -> list[dict]:
        return [item.data(ROW) for item in self.grid.selectedItems()]

    def refresh(self):
        self.grid.clear()
        for row in trash.held():
            thumb = row.get("thumb") or ""
            icon = QIcon(thumb) if thumb and Path(thumb).is_file() else ui.glyph_icon(ui.ICON_PHOTO)
            item = QListWidgetItem(icon, row["name"])
            item.setData(ROW, row)
            item.setToolTip(T("كانت في:\n{0}\nاتحذفت: {1:%Y-%m-%d %H:%M}").format(Path(row['files'][0]['from']).parent, datetime.fromtimestamp(row['when'])))
            self.grid.addItem(item)
        self.grid.hint = (T("السلة فاضية.") if target() == trash.TO_APP else
                          T("الصور اللي بتحذفها بتروح لسلة محذوفات ويندوز على طول.\n"
                          "لو عايزها تستنى هنا الأول، غيّر «الصور اللي بتحذفها» من الإعدادات."))
        self.sync()

    def sync(self):
        total, picked = self.grid.count(), len(self.chosen())
        self.summary.setText("" if not total else T("{0} صورة في السلة").format(total) + (T("، محدد {0}").format(picked) if picked else ""))
        self.b_empty.setVisible(bool(total))
        self.b_restore.setVisible(bool(total))
        self.b_restore.setEnabled(bool(picked))

    def menu(self, menu, _item) -> dict:
        rows = self.chosen()
        if not rows:
            return {}
        return {menu.addAction(T("رجّع لمكانها")): self.restore,
                menu.addAction(T("ابعت لسلة محذوفات ويندوز")): lambda: self.purge(rows)}

    def restore(self):
        self.report(trash.restore(self.chosen()), T("بعض الصور ما رجعتش"))

    def purge(self, rows: list[dict]):
        if rows:
            self.report(trash.purge(rows), T("بعض الصور ما اتبعتتش"))

    def report(self, errors: list[str], title: str):
        self.refresh()
        if errors:
            QMessageBox.warning(self, title, "\n".join(errors[:8]))

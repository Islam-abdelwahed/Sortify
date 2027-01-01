"""The "search by words" tab: type what you are looking for, see the photos."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QSlider,
    QWidget,
)

import ui_theme as ui
from organizer import faces, search, vision
from organizer.scan import scan

PATH = Qt.ItemDataRole.UserRole
SHOWN = 600  # thumbnails drawn at once


class SearchTab(QWidget):
    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        self.index: search.Index | None = None
        self.scores = None
        self.results: list[Path] = []

        outer = ui.page_layout(self)
        outer.addWidget(ui.header(
            "بحث بالكلام",
            "اكتب اللي بتدوّر عليه بالعربي أو الإنجليزي (قطة، بحر، تورتة عيد ميلاد، فاتورة) والبرنامج يطلّع الصور "
            "اللي فيها. كله على جهازك."))

        row = QHBoxLayout()
        row.setSpacing(10)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("الفولدر اللي عايز تدوّر فيه")
        ui.browse(self.folder, self.pick)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.b_cancel = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_cancel.hide()
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        row.addWidget(ui.row_label("الفولدر", 60))
        row.addWidget(self.folder, 1)
        for w in (self.chk_sub, self.b_cancel):
            row.addWidget(w)
        self.folder_err = ui.FieldError(self.folder)
        self.folder.returnPressed.connect(self.read)
        self.folder.textChanged.connect(self.folder_changed)
        outer.addWidget(ui.card(row, self.folder_err))

        ask = QHBoxLayout()
        ask.setSpacing(10)
        self.query = QLineEdit()
        self.query.setPlaceholderText("اكتب اللي بتدوّر عليه…")
        ui.search_field(self.query, self.run_search)  # Enter searches; the first search prepares the folder
        self.strict = QSlider(Qt.Orientation.Horizontal)
        self.strict.setRange(35, 90)
        self.strict.setFixedWidth(150)
        self.strict.setValue(int(ui.load_settings().get("search_strict", 60)))
        self.strict.setToolTip("ناحية «أكتر»: صور أكتر وفيها غلط أكتر. ناحية «أدق»: صور أقل وأقرب للمطلوب.")
        self.strict.valueChanged.connect(self.show_results)
        self.strict.sliderReleased.connect(lambda: ui.save_setting("search_strict", self.strict.value()))
        ask.addWidget(ui.row_label("البحث", 60))
        ask.addWidget(self.query, 1)
        ask.addSpacing(14)
        ask.addWidget(ui.label("نتايج أكتر", wrap=False))
        ask.addWidget(self.strict)
        ask.addWidget(ui.label("أدق", wrap=False))
        self.query_err = ui.FieldError(self.query)
        outer.addWidget(ui.card(ask, self.query_err))

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.status = QLabel("اختار فولدر، اكتب اللي بتدوّر عليه، واضغط Enter. أول بحث في فولدر جديد بياخد وقت عشان يجهّز صوره.")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        outer.addWidget(self.bar)

        self.photos = ui.PhotoGrid()
        self.photos.files_removed.connect(self.drop_missing)
        self.photos.hint = "نتايج البحث هتظهر هنا"
        self.photos.setIconSize(QSize(170, 170))
        self.photos.setGridSize(QSize(190, 206))
        self.photos.setToolTip("للتحديد: دوس على صورة، Ctrl لإضافة صور، Shift لمجموعة ورا بعض، أو اسحب بالماوس. Ctrl+A للكل.")
        self.photos.itemSelectionChanged.connect(self.selection_changed)
        outer.addWidget(self.photos, 1)

        foot = QHBoxLayout()
        foot.addWidget(ui.thumb_slider(self.photos, "thumb_search", 170, 36))
        foot.addSpacing(12)
        self.summary = QLabel("")
        self.summary.setObjectName("status")
        self.summary.setWordWrap(True)
        self.b_copy = ui.kind(QPushButton("انسخ الصور لفولدر…"), "primary")
        self.b_copy.clicked.connect(self.copy_results)
        ui.steady_footer(self.summary, self.b_copy, "انسخ المحدد (99999)…")
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.b_copy)
        outer.addLayout(foot)
        self.set_ready(False)

    # ------------------------------------------------------------ preparing
    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))

    def folder_changed(self, *_):
        """Another folder was typed: the prepared photos belong to the old one."""
        if self.index is not None:
            self.index = self.scores = None
            self.results = []
            self.photos.clear()
            self.summary.setText("")
            self.set_ready(False)
            self.status.setText("الفولدر اتغيّر. اكتب اللي بتدوّر عليه واضغط Enter.")

    def set_ready(self, ready: bool):
        self.strict.setEnabled(ready)
        self.b_copy.setEnabled(ready and bool(self.results))

    def set_busy(self, busy: bool):
        self.folder.setEnabled(not busy)
        self.query.setEnabled(not busy)
        self.b_cancel.setVisible(busy)
        if busy:
            self.set_ready(False)
        else:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)

    def on_progress(self, text: str, done: int, total: int):
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.status.setText(f"{text}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.status.setText("العملية ما كملتش. " + ui.explain(tb))
        ui.show_failure(self, tb)

    def allow_download(self) -> bool:
        """The model is not on this computer yet: ask before fetching it."""
        mb = round(vision.missing_bytes() / 1e6)
        box = QMessageBox(self)
        box.setWindowTitle("موديل فهم الصور")
        box.setText(
            "البحث بالكلام محتاج موديل بيفهم محتوى الصور والكلام، ولسه مش متحمّل على الجهاز ده.\n\n"
            f"الباقي منه {mb} ميجا وبيتحمّل مرة واحدة بس من النت. بعد كده البحث بيشتغل من غير نت، "
            "وصورك ما بتطلعش من جهازك في أي وقت.")
        get = box.addButton(f"حمّله ({mb} ميجا)", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("إلغاء", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is get

    def read(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        if not vision.ready() and not self.allow_download():
            return
        recursive = self.chk_sub.isChecked()

        def work(progress, cancelled):
            if not vision.ready():
                if not vision.download(cancelled=cancelled, progress=lambda d, n: progress(
                        "تحميل موديل فهم الصور (ميجا)…", d >> 20, n >> 20)):
                    return None
            assets = scan(root, recursive=recursive, progress=lambda d, n: progress("قراءة الملفات…", d, n))
            photos = [a.primary.path for a in assets if a.kind == "image"]
            vecs = vision.embed_images(photos, cancelled=cancelled,
                                       progress=lambda d, n: progress("تجهيز الصور للبحث…", d, n))
            if cancelled():
                return None
            vision.unload()  # the image half is not needed any more; the text half loads next
            progress("تحميل جزء الكلام من الموديل…", 0, 1)
            vision.embed_text("photo")
            return search.Index(vecs)

        def finished(index):
            self.set_busy(False)
            if index is None:
                self.status.setText("اتوقف. اللي اتجهّز محفوظ، اضغط تاني للتكملة.")
                return
            if not index.paths:
                self.status.setText("")
                self.folder_err.fail("ملقتش صور في الفولدر ده"
                                     + ("." if recursive else ". جرّب تعلّم على «وكل الفولدرات اللي تحته»."))
                return
            self.index = index
            self.set_ready(True)
            skipped = f" ({index.unreadable} صورة ما اتقرتش.)" if index.unreadable else ""
            self.status.setText(f"{len(index.paths)} صورة جاهزة للبحث.{skipped}")
            self.query.setFocus()
            if self.query.text().strip():
                self.run_search()

        self.task = self.Task(work)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(finished)
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    # --------------------------------------------------------------- search
    def run_search(self):
        text = self.query.text().strip()
        if not text:
            self.query_err.fail("اكتب كلمة أو جملة الأول، زي: قطة، بحر، تورتة عيد ميلاد.")
            return
        if self.index is None:  # first search in this folder: prepare it, then come back here
            self.read()
            return
        try:
            self.scores = self.index.scores(text)
        except vision.ModelMissing:
            self.query_err.fail("موديل فهم الصور مش موجود على الجهاز. حمّله من صفحة الإعدادات.")
            return
        self.show_results()

    def show_results(self, *_):
        if self.index is None or self.scores is None:
            return
        found, weak = search.pick(self.index.paths, self.scores, self.strict.value() / 100)
        self.results = [p for p, _s in found]
        self.photos.clear()
        for p in self.results[:SHOWN]:
            t = faces.thumb_path(p)
            item = QListWidgetItem(QIcon(QPixmap(str(t))) if t.exists() else QIcon(), p.name)
            item.setData(PATH, str(p))
            item.setToolTip(f"{p}\nدبل كليك للفتح، كليك يمين للنسخ والقص والفتح")
            self.photos.addItem(item)
        more = f" (معروض أول {SHOWN})" if len(self.results) > SHOWN else ""
        text = f"«{self.query.text().strip()}»: {len(self.results)} صورة{more}، الأقرب أولًا. حدّد صور لو عايز تنسخ بعضها بس."
        if weak:
            text += " التطابق ضعيف: غالبًا مفيش صور للكلمة دي في الفولدر، ودي أقرب حاجة ليها."
        self.summary.setText(text)
        self.b_copy.setEnabled(bool(self.results))

    def picked(self) -> list[Path]:
        """The photos to copy: the ones selected, or all the results if none is."""
        return self.photos.paths() or self.results

    def selection_changed(self):
        n = len(self.photos.selectedItems())
        self.b_copy.setText(f"انسخ المحدد ({n})…" if n else "انسخ الصور لفولدر…")

    def copy_results(self):
        todo = self.picked()
        if not todo:
            return
        dest = QFileDialog.getExistingDirectory(self, "انسخ الصور لفولدر")
        if not dest:
            return
        copied = 0
        for p in todo:
            target = Path(dest) / p.name
            n = 2
            while target.exists():
                target = Path(dest) / f"{p.stem} ({n}){p.suffix}"
                n += 1
            try:
                shutil.copy2(p, target)
                copied += 1
            except OSError:
                pass
        self.status.setText(f"اتنسخ {copied} صورة إلى {dest}. الأصل زي ما هو في مكانه.")

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

    def drop_missing(self):
        """Photos were deleted from the results: they leave the list that gets copied too."""
        self.results = [p for p in self.results if p.exists()]

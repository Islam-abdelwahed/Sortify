"""The "people" tab: list the faces in a folder, pick one or more, see their photos."""
from __future__ import annotations

import shutil
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QSpinBox, QSplitter, QWidget,
)

import ui_theme as ui
from organizer import faces, people
from organizer.scan import scan

INDEX = Qt.ItemDataRole.UserRole
MAX_RESULTS = 1500


class PeopleTab(QWidget):
    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        self.face_data: dict[Path, list | None] = {}
        self.persons: list[people.Person] = []
        self.results: list[Path] = []

        outer = ui.page_layout(self)
        outer.addWidget(ui.header(
            "بحث بالأشخاص",
            "بيقرا الوشوش اللي في الفولدر ويجمّعها لأشخاص. دوس على وش أو أكتر عشان تشوف صورهم. كله على جهازك."))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("الفولدر اللي عايز تدوّر فيه")
        b_pick = QPushButton("اختيار…")
        b_pick.clicked.connect(self.pick)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.b_read = ui.kind(QPushButton("اقرا الوشوش"), "primary")
        self.b_cancel = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_cancel.setEnabled(False)
        self.b_read.clicked.connect(self.read)
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        row.addWidget(ui.row_label("الفولدر", 60))
        row.addWidget(self.folder, 1)
        for w in (b_pick, self.chk_sub, self.b_read, self.b_cancel):
            row.addWidget(w)
        self.folder_err = ui.FieldError(self.folder)
        self.folder.returnPressed.connect(self.read)
        outer.addWidget(ui.card(row, self.folder_err))

        opts = QHBoxLayout()
        self.min_photos = QSpinBox()
        self.min_photos.setRange(1, 500)
        self.min_photos.setValue(3)
        self.min_photos.valueChanged.connect(self.fill_people)
        self.rb_all = QRadioButton("كلهم مع بعض في نفس الصورة")
        self.rb_any = QRadioButton("أي واحد منهم")
        self.rb_all.setChecked(True)
        self.chk_only = QCheckBox("هما بس، من غير حد تاني في الصورة")
        self.rb_all.toggled.connect(self.search)
        self.chk_only.toggled.connect(self.search)
        opts.addWidget(QLabel("اعرض اللي ظهر في"))
        opts.addWidget(self.min_photos)
        opts.addWidget(QLabel("صورة أو أكتر"))
        opts.addSpacing(30)
        opts.addWidget(QLabel("لما أختار أكتر من وش:"))
        opts.addWidget(self.rb_all)
        opts.addWidget(self.rb_any)
        opts.addSpacing(20)
        opts.addWidget(self.chk_only)
        opts.addStretch(1)
        outer.addWidget(ui.card(opts))

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.status = QLabel("اختار فولدر واضغط «اقرا الوشوش».")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        outer.addWidget(self.bar)

        split = QSplitter()
        self.faces_list = self._grid(96, 124, 150)
        self.faces_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self.faces_list.itemSelectionChanged.connect(self.search)
        self.faces_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.faces_list.customContextMenuRequested.connect(self.face_menu)
        self.photos = self._grid(170, 190, 206)
        self.photos.itemDoubleClicked.connect(
            lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(INDEX))))
        split.addWidget(self.faces_list)
        split.addWidget(self.photos)
        split.setStretchFactor(1, 1)
        ui.remember_split(split, "split_people", [430, 720])
        outer.addWidget(split, 1)

        foot = QHBoxLayout()
        foot.addWidget(ui.thumb_slider(self.faces_list, "thumb_faces", 96, 54, "حجم الوشوش"))
        foot.addSpacing(12)
        foot.addWidget(ui.thumb_slider(self.photos, "thumb_people", 170, 36))
        foot.addSpacing(12)
        self.summary = QLabel("")
        self.summary.setObjectName("status")
        self.b_name = QPushButton("سمّي الوش المحدد…")
        self.b_name.setToolTip("اختار وش واحد ودوس هنا عشان تكتب اسمه. نفس الاسم لوشّين بيدمجهم كشخص واحد.")
        self.b_name.clicked.connect(self.name_selected)
        self.b_name.setEnabled(False)
        self.b_folders = QPushButton("فولدر لكل شخص متسمّي…")
        self.b_folders.setToolTip("ينسخ صور كل شخص سمّيته في فولدر باسمه، جوه مكان تختاره.")
        self.b_folders.clicked.connect(self.copy_named)
        self.b_folders.setEnabled(False)
        self.b_clear = ui.kind(QPushButton("شيل الاختيار"), "quiet")
        self.b_copy = ui.kind(QPushButton("انسخ الصور دي لفولدر…"), "go")
        self.b_clear.clicked.connect(self.faces_list.clearSelection)
        self.b_copy.clicked.connect(self.copy_results)
        self.b_copy.setEnabled(False)
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.b_name)
        foot.addWidget(self.b_folders)
        foot.addWidget(self.b_clear)
        foot.addWidget(self.b_copy)
        outer.addLayout(foot)

    @staticmethod
    def _grid(icon: int, cell_w: int, cell_h: int) -> QListWidget:
        lw = QListWidget()
        lw.setViewMode(QListWidget.ViewMode.IconMode)
        lw.setIconSize(QSize(icon, icon))
        lw.setGridSize(QSize(cell_w, cell_h))
        lw.setResizeMode(QListWidget.ResizeMode.Adjust)
        lw.setMovement(QListWidget.Movement.Static)
        lw.setWordWrap(True)
        lw.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        return lw

    # ------------------------------------------------------------ reading
    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))

    def set_busy(self, busy: bool):
        self.b_read.setEnabled(not busy)
        self.folder.setEnabled(not busy)
        self.b_cancel.setEnabled(busy)
        if not busy:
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

    def read(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        recursive = self.chk_sub.isChecked()

        def work(progress, cancelled):
            assets = scan(root, recursive=recursive, progress=lambda d, n: progress("قراءة الملفات…", d, n))
            photos = [a.primary.path for a in assets if a.kind == "image" and not a.primary.is_screenshot]
            found = faces.detect_many(photos, progress=lambda d, n: progress("قراءة الوشوش…", d, n),
                                      cancelled=cancelled)
            if cancelled():
                return None
            progress("تجميع الوشوش لأشخاص…", 0, 1)
            return found, people.cluster(people.collect(found))

        def finished(result):
            self.set_busy(False)
            if result is None:
                self.status.setText("اتوقف. اللي اتقرا محفوظ، اضغط تاني للتكملة.")
                return
            self.face_data, self.persons = result
            if not self.persons:
                self.status.setText("")
                self.folder_err.fail("ملقتش وشوش واضحة في الفولدر ده"
                                     + ("." if recursive else ". جرّب تعلّم على «وكل الفولدرات اللي تحته»."))
                return
            self.fill_people()

        self.task = self.Task(work)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(finished)
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    # ------------------------------------------------------------- people
    def label(self, index: int) -> str:
        p = self.persons[index]
        return f"{p.name or f'شخص {index + 1}'}\n{len(p.photos)} صورة"

    def fill_people(self):
        self.faces_list.blockSignals(True)
        self.faces_list.clear()
        shown = 0
        for i, p in enumerate(self.persons):
            if len(p.photos) < self.min_photos.value():
                continue
            icon = QIcon(QPixmap(str(p.cover.crop))) if p.cover and p.cover.crop.exists() else QIcon()
            item = QListWidgetItem(icon, self.label(i))
            item.setData(INDEX, i)
            item.setToolTip("دوس عشان تختاره (تقدر تختار أكتر من واحد). للتسمية: اختاره ودوس «سمّي الوش المحدد».")
            self.faces_list.addItem(item)
            shown += 1
        self.faces_list.blockSignals(False)
        self.b_folders.setEnabled(any(p.name and p.name != "أنا" for p in self.persons))
        self.search()
        if self.persons:
            photos = sum(1 for v in self.face_data.values() if v)
            self.status.setText(
                f"اتلقى {len(self.persons)} شخص مختلف في {photos} صورة فيها وشوش؛ معروض منهم {shown}. "
                f"دوس على وش أو أكتر. لو نفس الشخص ظهر مرتين، سمّيهم بنفس الاسم وهيتدمجوا.")

    def chosen(self) -> list[people.Person]:
        return [self.persons[it.data(INDEX)] for it in self.faces_list.selectedItems()]

    def face_menu(self, pos):
        item = self.faces_list.itemAt(pos)
        if item is None:
            return
        person = self.persons[item.data(INDEX)]
        menu = QMenu(self)
        act = menu.addAction("تسمية…")
        if menu.exec(self.faces_list.mapToGlobal(pos)) != act:
            return
        self.ask_name(person)

    def name_selected(self):
        chosen = self.chosen()
        if len(chosen) == 1:
            self.ask_name(chosen[0])

    def ask_name(self, person):
        text, ok = QInputDialog.getText(self, "تسمية", "الاسم (نفس الاسم لوشّين = نفس الشخص):", text=person.name)
        if not ok:
            return
        people.save_name(text.strip(), person.centre)
        all_faces = [f for p in self.persons for f in p.faces]
        self.persons = people.cluster(all_faces)
        self.fill_people()

    # ------------------------------------------------------------- search
    def search(self):
        chosen = self.chosen()
        self.b_name.setEnabled(len(chosen) == 1)
        self.b_name.setText("سمّي الوش المحدد…" if len(chosen) <= 1 else "للتسمية اختار وش واحد")
        self.results = people.search(chosen, self.rb_all.isChecked(), self.face_data, self.chk_only.isChecked())
        self.photos.clear()
        for p in self.results[:MAX_RESULTS]:
            t = faces.thumb_path(p)
            item = QListWidgetItem(QIcon(QPixmap(str(t))) if t.exists() else QIcon(), p.name)
            item.setData(INDEX, str(p))
            item.setToolTip(f"{p}\nدبل كليك للفتح")
            self.photos.addItem(item)
        if not chosen:
            self.summary.setText("")
        else:
            names = " + ".join(p.name or f"شخص {self.persons.index(p) + 1}" for p in chosen)
            how = "مع بعض" if self.rb_all.isChecked() and len(chosen) > 1 else ""
            more = f" (معروض أول {MAX_RESULTS})" if len(self.results) > MAX_RESULTS else ""
            self.summary.setText(f"{names} {how}: {len(self.results)} صورة{more}")
        self.b_copy.setEnabled(bool(self.results))

    def copy_named(self):
        """One folder per named person, each holding copies of their photos."""
        named = [p for p in self.persons if p.name and p.name != "أنا"]
        if not named:
            return
        dest = QFileDialog.getExistingDirectory(self, "المكان اللي هتتعمل فيه فولدرات الأشخاص")
        if not dest:
            return
        total = sum(len(p.photos) for p in named)
        ok = QMessageBox.question(
            self, "تأكيد", f"هيتعمل {len(named)} فولدر جوه:\n{dest}\n\nوهيتنسخ فيهم {total} صورة "
            "(الصورة اللي فيها شخصين متسمّيين هتتنسخ عند الاتنين). الصور الأصلية مش هتتحرك. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        import shutil
        from organizer.plan import _clean_name

        copied = failed = 0
        for p in named:
            folder = Path(dest) / (_clean_name(p.name) or "Person")
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                failed += len(p.photos)
                continue
            for photo in sorted(p.photos):
                target = folder / photo.name
                n = 2
                while target.exists() and target.stat().st_size != photo.stat().st_size:
                    target = folder / f"{photo.stem} ({n}){photo.suffix}"
                    n += 1
                try:
                    if not target.exists():
                        shutil.copy2(photo, target)
                    copied += 1
                except OSError:
                    failed += 1
        self.status.setText(f"اتنسخ {copied} صورة في {len(named)} فولدر." + (f" {failed} ما اتنسختش." if failed else ""))

    def copy_results(self):
        if not self.results:
            return
        dest = QFileDialog.getExistingDirectory(self, "انسخ الصور لفولدر")
        if not dest:
            return
        copied = 0
        for p in self.results:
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

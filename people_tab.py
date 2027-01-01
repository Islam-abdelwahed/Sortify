"""The "people" tab: list the faces in a folder, pick one or more, see their photos."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QSpinBox, QSplitter, QWidget,
)

import ui_theme as ui
from organizer import faces, memory, people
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
        ui.browse(self.folder, self.pick)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.b_read = ui.kind(QPushButton("اقرا الوشوش"), "primary")
        self.b_cancel = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_cancel.hide()
        self.b_read.clicked.connect(self.read)
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        row.addWidget(ui.row_label("الفولدر", 60))
        row.addWidget(self.folder, 1)
        for w in (self.chk_sub, self.b_read, self.b_cancel):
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
        opts.addStretch(1)
        many = QHBoxLayout()  # on its own row, so the page fits narrow screens
        many.addWidget(QLabel("لما أختار أكتر من وش:"))
        many.addWidget(self.rb_all)
        many.addWidget(self.rb_any)
        many.addSpacing(20)
        many.addWidget(self.chk_only)
        many.addStretch(1)
        outer.addWidget(ui.card(opts, many))

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.status = QLabel("اختار فولدر واضغط «اقرا الوشوش». بعدها: كليك على الوش يعرض صوره، وكليك يمين يسمّيه.")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        outer.addWidget(self.bar)

        split = QSplitter()
        self.faces_list = self._grid(96, 124, 150)
        self.faces_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self.faces_list.itemSelectionChanged.connect(self.search)
        ui.easy_deselect(self.faces_list)  # Esc or a click on empty space drops the chosen faces
        self.faces_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.faces_list.customContextMenuRequested.connect(self.face_menu)
        self.faces_list.itemDoubleClicked.connect(lambda it: self.ask_name(self.persons[it.data(INDEX)]))
        self.photos = ui.PhotoGrid()
        self.photos.files_removed.connect(self.drop_missing)
        self.photos.hint = "اختار وش عشان تشوف صوره"
        self.photos.setIconSize(QSize(170, 170))
        self.photos.setGridSize(QSize(190, 206))
        self.photos.setToolTip("للتحديد: دوس على صورة، Ctrl لإضافة صور، Shift لمجموعة ورا بعض، أو اسحب بالماوس. Ctrl+A للكل.")
        self.photos.itemSelectionChanged.connect(self.selection_changed)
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
        # one action only; naming and clearing live on the faces themselves (right-click, double-click, Esc)
        self.b_folders = ui.kind(QPushButton("فولدر لكل شخص متسمّي…"), "quiet")
        self.b_folders.setToolTip("ينسخ صور كل شخص سمّيته في فولدر باسمه، جوه مكان تختاره.")
        self.b_folders.clicked.connect(self.copy_named)
        self.b_folders.hide()
        self.b_copy = ui.kind(QPushButton("انسخ الصور لفولدر…"), "primary")
        self.b_copy.clicked.connect(self.copy_results)
        self.b_copy.setEnabled(False)
        ui.steady_footer(self.summary, self.b_copy, "انسخ المحدد (99999)…")
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.b_folders)
        foot.addWidget(self.b_copy)
        outer.addLayout(foot)

    @staticmethod
    def _grid(icon: int, cell_w: int, cell_h: int) -> QListWidget:
        lw = ui.HintList()
        lw.hint = "الوشوش هتظهر هنا"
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
        self.b_cancel.setVisible(busy)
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
            memory.remember(self.persons)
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
            item.setToolTip("كليك: اعرض صوره (تقدر تختار أكتر من وش). كليك تاني أو Esc: شيله. دبل كليك أو كليك يمين: سمّيه.")
            self.faces_list.addItem(item)
            shown += 1
        self.faces_list.blockSignals(False)
        self.b_folders.setVisible(any(p.name and p.name != "أنا" for p in self.persons))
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
        menu = QMenu(self)
        name = menu.addAction("تسمية…") if item is not None else None
        clear = menu.addAction(f"إلغاء الاختيار{ui.GAP}\tEsc") if self.faces_list.selectedItems() else None
        if not menu.actions():
            return
        picked = menu.exec(self.faces_list.mapToGlobal(pos))
        if picked is None:
            return
        if picked is name:
            self.ask_name(self.persons[item.data(INDEX)])
        elif picked is clear:
            self.faces_list.clearSelection()

    def ask_name(self, person):
        text, ok = QInputDialog.getText(self, "تسمية", "الاسم (نفس الاسم لوشّين = نفس الشخص):", text=person.name)
        if not ok:
            return
        people.save_name(text.strip(), person.centre)
        all_faces = [f for p in self.persons for f in p.faces]
        self.persons = people.cluster(all_faces)
        memory.remember(self.persons)
        self.fill_people()

    # ------------------------------------------------------------- search
    def search(self):
        chosen = self.chosen()
        self.results = people.search(chosen, self.rb_all.isChecked(), self.face_data, self.chk_only.isChecked())
        self.photos.clear()
        for p in self.results[:MAX_RESULTS]:
            t = faces.thumb_path(p)
            item = QListWidgetItem(QIcon(QPixmap(str(t))) if t.exists() else QIcon(), p.name)
            item.setData(INDEX, str(p))
            item.setToolTip(f"{p}\nدبل كليك للفتح، كليك يمين للنسخ والقص والفتح")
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

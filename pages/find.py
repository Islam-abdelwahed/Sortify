"""One search page: pick a folder, then look for people, for things, or for both at once.

Clicking faces shows their photos; typing words shows the photos that match;
doing both shows the chosen people in photos that match the words.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSlider, QSpinBox, QSplitter,
    QVBoxLayout, QWidget,
)

from lang import T
from ui.task import Task
import app_log
import ui
from pages.steps_page import StepsPage
from organizer import faces, memory, people, search, trash, vision
from pages import trash as trash_page
from organizer.plan import _clean_name
from organizer.scan import scan


def already_there(photo: Path, target: Path, move: bool) -> bool:
    """A copy of this same photo is already at *target* (same size). A move never counts as
    already there: the photo has to leave its place, and a look-alike is not it."""
    try:
        return not move and target.exists() and target.stat().st_size == photo.stat().st_size
    except OSError:
        return False

DATA = Qt.ItemDataRole.UserRole
SHOWN = 20000  # photos drawn at once; copying still takes every result


class FindPage(StepsPage):
    HINTS = ("", "")  # no step has a standing hint, and what was said is kept from one to the next

    def __init__(self):
        # Like the sort: the folder first, then the reading, then the faces and the search.
        super().__init__(
            T("بحث"),
            T("دوس على وش عشان تشوف صوره، أو اكتب اللي بتدوّر عليه (قطة، بحر، تورتة عيد ميلاد)، أو الاتنين مع بعض: "
            "فلان على البحر. كله على جهازك."),
            [T("الفولدر"), T("البحث")],
            loading_hint=T("أول مرة على فولدر جديد بتاخد وقت. اللي بيتقرا بيتحفظ، فالمرة الجاية بتبقى أسرع."),
            status_below=False)  # it sits above the photos, level with the row above the faces
        self.face_data: dict[Path, list | None] = {}
        self.persons: list[people.Person] = []
        self.cover_job = None  # cuts face pictures behind the window
        self.no_cover: set[int] = set()
        self.index: search.Index | None = None
        self.scores = None  # how well each indexed photo matches the words searched, or None
        self.results: list[Path] = []
        self.read_for = None  # (folder, with sub-folders) the faces were read for
        self.busy = False
        self.moved_note = ""  # what a move did, said again once the folder has been read afresh

        self.folder = QLineEdit()
        self.folder.setPlaceholderText(T("الفولدر اللي عايز تدوّر فيه"))
        ui.browse(self.folder, self.pick)
        self.folder.returnPressed.connect(self.read_people)
        self.folder.textChanged.connect(self.forget_folder)
        self.folder_err = ui.FieldError(self.folder)
        self.chk_sub = ui.Toggle(T("وكل الفولدرات اللي تحته"))
        self.chk_sub.setChecked(True)
        self.chk_sub.toggled.connect(self.forget_folder)
        self.b_stop = ui.kind(QPushButton(T("إيقاف")), "quiet")
        self.b_stop.hide()
        self.b_stop.clicked.connect(lambda: self.task and self.task.cancel())
        # On the result the folder is a link named after it: it goes back to the folder step.
        self.b_folder = ui.kind(QPushButton(""), "quiet")
        self.b_folder.clicked.connect(lambda: (self.go(0), self.folder.setFocus()))
        self.folder_row = QWidget()
        row = QHBoxLayout(self.folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(ui.row_label(T("الفولدر"), 60))
        row.addWidget(self.folder, 1)
        row.addWidget(self.folder._browse)
        row.addWidget(self.chk_sub)

        self.query = QLineEdit()
        self.query.setPlaceholderText(T("اكتب اسم شخص سمّيته، أو حاجة في الصورة…"))
        ui.search_field(self.query, self.run_search)  # Enter searches; the first search prepares the folder
        self.query_err = ui.FieldError(self.query)
        self.strict = QSlider(Qt.Orientation.Horizontal)
        self.strict.setRange(35, 90)
        self.strict.setFixedWidth(150)
        self.strict.setValue(int(ui.store.load_settings().get("search_strict", 60)))
        self.strict.setToolTip(T("ناحية «أكتر»: صور أكتر وفيها غلط أكتر. ناحية «أدق»: صور أقل وأقرب للمطلوب."))
        self.strict.valueChanged.connect(self.show_results)
        self.strict.sliderReleased.connect(lambda: ui.store.save_setting("search_strict", self.strict.value()))
        self.strict_box = QWidget()
        strict_lay = QHBoxLayout(self.strict_box)
        strict_lay.setContentsMargins(4, 0, 0, 0)
        for w in (ui.label(T("نتايج أكتر"), wrap=False), self.strict, ui.label(T("أدق"), wrap=False)):
            strict_lay.addWidget(w)
        self.ring = ui.Ring()  # beside the search box, and only while something is being read
        self.ring.hide()
        ask = QHBoxLayout()
        ask.setSpacing(10)
        ask.addWidget(ui.row_label(T("البحث"), 60))
        ask.addWidget(self.query, 1)
        ask.addWidget(self.ring)
        ask.addWidget(self.strict_box)
        ask.addWidget(self.b_folder)
        ask.addWidget(self.b_stop)
        self.opening = T("اختار فولدر. البرنامج هيقرا الوشوش اللي فيه، وأول بحث بالكلام هيجهّز صوره.")
        self.b_read = ui.kind(QPushButton(T("اقرا الفولدر")), "primary")
        self.b_read.clicked.connect(self.read_people)
        self.note = QLabel(self.opening)  # what the folder step has to say: the way in, a stop, a failure
        self.note.setObjectName("status")
        self.note.setWordWrap(True)
        nav1 = ui.bottom_row(self.b_read)
        step1, lay1 = self.new_step()
        lay1.addWidget(ui.card(self.folder_row, self.folder_err))
        lay1.addLayout(nav1)
        lay1.addWidget(self.note)
        lay1.addStretch(1)

        step2, res = self.new_step()
        res.addWidget(ui.card(ask, self.query_err))
        self.set_pages(step1, step2)


        # ---- people on one side, photos on the other
        self.min_photos = QSpinBox()
        self.min_photos.setRange(1, 500)
        self.min_photos.setValue(3)
        self.min_photos.valueChanged.connect(self.fill_people)
        self.faces_list = ui.HintList()
        self.faces_list.hint = T("الوشوش اللي في الفولدر هتظهر هنا")
        self.faces_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.faces_list.setIconSize(QSize(96, 96))
        self.faces_list.setGridSize(QSize(124, 150))
        self.faces_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.faces_list.setMovement(QListWidget.Movement.Static)
        self.faces_list.setWordWrap(True)
        self.faces_list.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.faces_count = ui.selectable(self.faces_list, sticky=True)  # each click adds or takes a face
        self.faces_list.itemSelectionChanged.connect(self.show_results)
        self.faces_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.faces_list.customContextMenuRequested.connect(self.face_menu)
        self.faces_list.itemDoubleClicked.connect(lambda it: self.ask_name(self.persons[it.data(DATA)]))
        # how several chosen faces combine; shown only when there is something to combine
        self.how = ui.Segmented([("all", T("مع بعض في نفس الصورة")), ("any", T("أي واحد منهم"))], "all")
        self.how.changed.connect(self.show_results)
        self.chk_only = ui.Toggle(T("من غير حد تاني في الصورة"))
        self.chk_only.toggled.connect(self.show_results)
        seen = QHBoxLayout()
        seen.addWidget(QLabel(T("اللي ظهر في")))
        seen.addWidget(self.min_photos)
        seen.addWidget(QLabel(T("صورة أو أكتر")))
        seen.addStretch(1)
        seen.addWidget(self.chk_only)  # shown once a face is chosen; on this row it costs the faces no height
        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(1, 0, 1, 0)  # room for the list's own border
        side_lay.setSpacing(8)
        side_lay.addLayout(seen)
        side_lay.addWidget(self.faces_list, 1)
        side_lay.addWidget(self.how)

        self.photos = ui.PhotoGrid()
        self.photos.hint = T("اختار وش، أو اكتب حاجة بتدوّر عليها")
        self.photos.setIconSize(QSize(170, 170))
        self.photos.setGridSize(QSize(190, 206))
        self.photos.itemSelectionChanged.connect(self.selection_changed)
        self.photos.files_removed.connect(self.drop_missing)
        main = QWidget()
        main_lay = QVBoxLayout(main)
        main_lay.setContentsMargins(1, 0, 1, 0)
        main_lay.setSpacing(8)
        self.status.setMinimumHeight(self.min_photos.sizeHint().height())  # so the two lists start level
        main_lay.addWidget(self.status)
        main_lay.addWidget(self.photos, 1)
        split = QSplitter()
        split.addWidget(side)
        split.addWidget(main)
        split.setStretchFactor(1, 1)
        ui.remember_split(split, "split_find", [430, 720])
        res.addWidget(split, 1)

        self.summary = ui.label("", "status")
        self.b_folders = ui.kind(QPushButton(T("فولدر لكل شخص متسمّي…")), "quiet")
        self.b_folders.setToolTip(T("ينسخ صور كل شخص سمّيته في فولدر باسمه، جوه مكان تختاره."))
        self.b_folders.clicked.connect(self.copy_named)
        # The arrow at its side turns it from copying into moving and back; its words say which.
        self.b_copy = ui.SplitButton([("copy", T("نسخ: الأصل يفضل في مكانه")), ("move", T("نقل: الصور تتشال من مكانها"))])
        self.b_copy.arrow.setToolTip(T("نسخ ولا نقل"))
        self.b_copy.clicked.connect(self.copy_results)
        self.b_copy.changed.connect(self.selection_changed)
        self.selection_changed()
        ui.steady_footer(self.summary, self.b_copy, T("انسخ المحدد (99999)…"))
        foot = ui.bottom_row(self.b_copy, self.b_folders, summary=self.summary, end=[
            ui.thumb_slider(self.faces_list, "thumb_faces", 96, 54, T("حجم الوشوش")),
            ui.thumb_slider(self.photos, "thumb_find", 170, 36)])
        res.addLayout(foot)
        ui.tidy_spins(self)
        self.show_results()
        self.go(0)

    # -------------------------------------------------------------- folder
    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, T("اختيار فولدر"), self.folder.text())
        if folder:
            self.open_folder(folder)

    def open_folder(self, folder: str):
        """Search in *folder*: its faces are read straight away."""
        self.folder.setText(str(Path(folder)))
        self.read_people()


    def go(self, step: int):
        """Step 0 asks for the folder; step 1 is its faces and the search. The result keeps
        the whole page: the title and the steps show on the folder step only."""
        super().go(step)
        if step == 1:
            path = Path(self.folder.text())
            self.b_folder.setText(path.name or str(path))
            self.b_folder.setToolTip(T("{0}\nدوس عشان تغيّر الفولدر.").format(path))
            self.query.setFocus()

    def say(self, text: str):
        """A message for whichever step is in view."""
        self.status.setText(text)
        self.note.setText(text)

    def holds_result(self) -> bool:
        """A folder has been read here, so leaving the page closes something."""
        return self.read_for is not None or self.index is not None

    def reset(self):
        """Back to how the page opens: no folder, nothing read, nothing searched. What was
        worked out about each photo stays on disk, so the same folder reads faster next time."""
        held = self.folder.blockSignals(True)
        self.folder.clear()
        self.folder.blockSignals(held)
        self.query.clear()
        self.face_data, self.persons, self.read_for = {}, [], None
        self.index = self.scores = None
        self.clear_faces()
        self.show_results()
        self.folder_err.clear()
        self.query_err.clear()
        self.go(0)
        self.status.setText("")
        self.note.setText(self.opening)

    def forget_folder(self, *_):
        """Another folder (or another depth) was chosen: what was read belongs to the old one."""
        if self.read_for is None and self.index is None:
            return
        self.face_data, self.persons, self.read_for = {}, [], None
        self.index = self.scores = None
        self.clear_faces()
        self.show_results()
        self.say(T("الفولدر اتغيّر. اضغط Enter في خانة الفولدر عشان يتقرا."))

    # --------------------------------------------------------------- tasks
    def works_on_its_own_screen(self) -> bool:
        return self.step == 0  # the folder being read; a search keeps its result in view

    def lock(self, busy: bool):
        self.busy = busy
        for w in (self.folder, self.chk_sub, self.query):
            w.setEnabled(not busy)
        self.b_stop.setVisible(busy)
        self.ring.setVisible(busy)
        self.b_copy.setEnabled(not busy and bool(self.results))
        self.b_read.setEnabled(not busy)
        if not busy:
            self.ring.setRange(0, 1)
            self.ring.setValue(0)

    def on_progress(self, text: str, done: int, total: int):
        super().on_progress(text, done, total)
        self.ring.setRange(0, max(total, 1))
        self.ring.setValue(done)
        self.status.setText(f"{text}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.say(T("العملية ما كملتش. ") + ui.explain(tb))
        ui.show_failure(self, tb)

    def read_people(self):
        if self.busy:
            return
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        recursive = self.chk_sub.isChecked()
        if self.read_for == (str(root), recursive):
            self.go(1)  # this folder is the one already read
            return

        least = self.min_photos.value()

        def work(progress, cancelled):
            t0 = time.monotonic()
            assets = scan(root, recursive=recursive, progress=lambda d, n: progress(T("قراءة الملفات…"), d, n))
            photos = [a.primary.path for a in assets if a.kind == "image" and not a.primary.is_screenshot]
            t1 = time.monotonic()
            found = faces.detect_many(photos, progress=lambda d, n: progress(T("قراءة الوشوش…"), d, n),
                                      cancelled=cancelled)
            if cancelled():
                return None
            t2 = time.monotonic()
            progress(T("تجميع الوشوش لأشخاص…"), 0, 1)
            persons = people.cluster(people.collect(found))
            # one face picture per person who will be shown or remembered, not one per face read
            people.make_covers(persons, min(least, memory.KEEP_PHOTOS), cancelled=cancelled,
                               progress=lambda d, n: progress(T("تجهيز صور الوشوش…"), d, n))
            # how long each part took, and no file or folder name: it says which part to speed up
            app_log.write("face read: %d photos, files %.1fs, faces %.1fs, grouping %.1fs, %d people"
                          % (len(photos), t1 - t0, t2 - t1, time.monotonic() - t2, len(persons)))
            return found, persons

        def finished(result):
            if result is None:
                self.say(T("اتوقف. اللي اتقرا محفوظ، اضغط Enter في خانة الفولدر للتكملة."))
                return
            self.face_data, self.persons = result
            self.no_cover.clear()
            self.read_for = (str(root), recursive)
            memory.remember(self.persons)
            self.note.setText(self.opening)
            self.fill_people()
            self.go(1)
            if not self.persons:
                self.status.setText(T("ملقتش وشوش واضحة في الفولدر ده")
                                    + ("." if recursive else T(" (من غير الفولدرات اللي تحته)."))
                                    + T(" تقدر تدوّر فيه بالكلام عادي."))
            if self.moved_note:
                self.status.setText(self.moved_note)
                self.moved_note = ""
            self.query.setFocus()

        self.run_task(work, finished)

    def allow_download(self) -> bool:
        """The model is not on this computer yet: ask before fetching it."""
        mb = round(vision.missing_bytes() / 1e6)
        box = QMessageBox(self)
        box.setWindowTitle(T("موديل فهم الصور"))
        box.setText(
            T("البحث بالكلام محتاج موديل بيفهم محتوى الصور والكلام، ولسه مش متحمّل على الجهاز ده.\n\nالباقي منه {0} ميجا وبيتحمّل مرة واحدة بس من النت. بعد كده البحث بيشتغل من غير نت، وصورك ما بتطلعش من جهازك في أي وقت.").format(mb))
        get = box.addButton(T("حمّله ({0} ميجا)").format(mb), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(T("إلغاء"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is get

    def read_words(self):
        """Prepare the folder's photos for searching by words, then run the search that asked for it."""
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            self.go(0)  # the field the message is about has to be in view
            return
        if not vision.ready() and not self.allow_download():
            return
        recursive = self.chk_sub.isChecked()

        def work(progress, cancelled):
            if not vision.ready() and not vision.download(cancelled=cancelled, progress=lambda d, n: progress(
                    T("تحميل موديل فهم الصور (ميجا)…"), d >> 20, n >> 20)):
                return None
            assets = scan(root, recursive=recursive, progress=lambda d, n: progress(T("قراءة الملفات…"), d, n))
            photos = [a.primary.path for a in assets if a.kind == "image"]
            vecs = vision.embed_images(photos, cancelled=cancelled,
                                       progress=lambda d, n: progress(T("تجهيز الصور للبحث…"), d, n))
            if cancelled():
                return None
            vision.unload()  # the image half is not needed any more; the text half loads next
            progress(T("تحميل جزء الكلام من الموديل…"), 0, 1)
            vision.embed_text("photo")
            return search.Index(vecs)

        def finished(index):
            if index is None:
                self.status.setText(T("اتوقف. اللي اتجهّز محفوظ، اضغط Enter في البحث للتكملة."))
            elif not index.paths:
                self.go(0)
                self.folder_err.fail(T("ملقتش صور في الفولدر ده")
                                     + ("." if recursive else T(". جرّب تعلّم على «وكل الفولدرات اللي تحته».")))
            else:
                self.index = index
                skipped = T(" ({0} صورة ما اتقرتش.)").format(index.unreadable) if index.unreadable else ""
                self.status.setText(T("{0} صورة جاهزة للبحث بالكلام.{1}").format(len(index.paths), skipped))
                self.run_search()

        self.run_task(work, finished)

    # -------------------------------------------------------------- people
    def person_name(self, person: people.Person) -> str:
        return person.name or T("شخص {0}").format(self.persons.index(person) + 1)

    def clear_faces(self):
        """Empty the faces panel without it asking, face by face, for the results of people
        who are no longer in the list."""
        held = self.faces_list.blockSignals(True)
        self.faces_list.clear()
        self.faces_list.blockSignals(held)
        self.faces_count.refresh()  # the counter heard nothing of it

    def fill_people(self):
        self.clear_faces()
        self.faces_list.blockSignals(True)
        shown = 0
        for i, p in enumerate(self.persons):
            if len(p.photos) < self.min_photos.value():
                continue
            icon = QIcon(str(p.cover.crop)) if p.cover and p.cover.has_crop() else QIcon()
            item = QListWidgetItem(icon, T("{0}\n{1} صورة").format(self.person_name(p), len(p.photos)))
            item.setData(DATA, i)
            item.setToolTip(T("كليك: اعرض صوره (تقدر تختار أكتر من وش). كليك تاني أو Esc: شيله. "
                            "دبل كليك أو كليك يمين: سمّيه."))
            self.faces_list.addItem(item)
            shown += 1
        self.faces_list.blockSignals(False)
        self.show_results()
        self.make_covers()
        if self.persons:
            photos = sum(1 for v in self.face_data.values() if v)
            self.status.setText(
                T("اتلقى {0} شخص مختلف في {1} صورة فيها وشوش؛ معروض منهم {2}. لو نفس الشخص ظهر مرتين، سمّيهم بنفس الاسم وهيتدمجوا.").format(len(self.persons), photos, shown))

    def stop(self):
        if self.cover_job is not None:
            self.cover_job.cancel()
            self.cover_job.wait(5000)
        super().stop()

    def make_covers(self):
        """Cut, behind the window, the faces of people on show who have none yet (the number of
        photos asked for was lowered, so people are shown who were not prepared)."""
        if self.cover_job is not None:
            return  # the one at work looks again when it is done
        shown = [self.persons[self.faces_list.item(i).data(DATA)] for i in range(self.faces_list.count())]
        missing = [p for p in shown if p.cover is not None and not p.cover.has_crop() and id(p) not in self.no_cover]
        if not missing:
            return
        self.no_cover.update(id(p) for p in missing)  # asked for once: a face that cannot be cut is not tried again
        self.cover_job = Task(lambda progress, cancelled: people.make_covers(missing, cancelled=cancelled))
        self.cover_job.done.connect(self.covers_made)
        self.cover_job.failed.connect(lambda _tb: setattr(self, "cover_job", None))
        self.cover_job.start()

    def covers_made(self, _made):
        self.cover_job = None
        for i in range(self.faces_list.count()):
            item = self.faces_list.item(i)
            person = self.persons[item.data(DATA)]
            if item.icon().isNull() and person.cover is not None and person.cover.has_crop():
                item.setIcon(QIcon(str(person.cover.crop)))
        self.make_covers()  # people who came on show meanwhile

    def chosen(self) -> list[people.Person]:
        return [self.persons[it.data(DATA)] for it in self.faces_list.selectedItems()]

    def face_menu(self, pos):
        item = self.faces_list.itemAt(pos)
        menu = ui.menu(self)
        name = menu.addAction(T("تسمية…")) if item is not None else None
        clear = menu.addAction(T("إلغاء الاختيار{0}\tEsc").format(ui.GAP)) if self.faces_list.selectedItems() else None
        if not menu.actions():
            return
        picked = menu.exec(self.faces_list.mapToGlobal(pos))
        if picked is not None and picked is name:
            self.ask_name(self.persons[item.data(DATA)])
        elif picked is not None and picked is clear:
            self.faces_list.clearSelection()

    def ask_name(self, person):
        text, ok = QInputDialog.getText(self, T("تسمية"), T("الاسم (نفس الاسم لوشّين = نفس الشخص):"), text=person.name)
        if ok:
            self.name_person(person, text)

    def name_person(self, person, name: str):
        people.save_name(name.strip(), person.centre)
        self.persons = people.cluster([f for p in self.persons for f in p.faces])
        people.make_covers(self.persons, memory.KEEP_PHOTOS)  # a regrouped person may be shown by another face
        memory.remember(self.persons)
        self.fill_people()

    def choose_named(self, text: str) -> bool:
        """If *text* is the name of people in this folder, choose them instead of searching by words."""
        rows = [i for i in range(self.faces_list.count())
                if text.casefold() in (self.persons[self.faces_list.item(i).data(DATA)].name or "").casefold()]
        if not rows:
            return False
        self.faces_list.blockSignals(True)
        self.faces_list.clearSelection()
        for i in rows:
            self.faces_list.item(i).setSelected(True)
        self.faces_list.blockSignals(False)
        self.faces_count.refresh()
        return True

    # -------------------------------------------------------------- search
    def run_search(self):
        text = self.query.text().strip()
        if not text:  # an emptied box takes the words out of the search
            self.scores = None
        elif self.choose_named(text):
            self.scores = None
            self.query.clear()
        elif self.index is None:  # first search by words in this folder: prepare it, then come back here
            self.read_words()
            return
        else:
            try:
                self.scores = self.index.scores(text)
            except vision.ModelMissing:
                self.query_err.fail(T("موديل فهم الصور مش موجود على الجهاز. حمّله من صفحة الإعدادات."))
                return
        self.show_results()

    def show_results(self, *_):
        """Redraw the photos for the faces chosen and the words searched, whichever are there."""
        chosen = self.chosen()
        words = self.query.text().strip() if self.scores is not None and self.index is not None else ""
        together = self.how.value() == "all"
        weak = False
        self.results = people.search(chosen, together, self.face_data, self.chk_only.isChecked()) if chosen else []
        if words:
            found, weak = search.pick(self.index.paths, self.scores, self.strict.value() / 100)
            of_people = set(self.results)
            self.results = [p for p, _score in found if not chosen or p in of_people]  # best match first

        self.photos.clear()
        for p in self.results[:SHOWN]:
            item = QListWidgetItem(ui.glyph_icon(ui.ICON_PHOTO, 48, ui.c["faint"]), p.name)
            item.setData(DATA, str(p))
            item.setToolTip(T("{0}\nدبل كليك للفتح، كليك يمين للنسخ والقص والحذف").format(p))
            self.photos.add_photo(item, p)  # its picture is read when it comes on screen

        parts = []
        if chosen:
            parts.append((" + " if together else T(" أو ")).join(self.person_name(p) for p in chosen))
        if words:
            parts.append(f"«{words}»")
        text = ""
        if parts:
            more = T(" (معروض أول {0})").format(SHOWN) if len(self.results) > SHOWN else ""
            text = T("{0}: {1} صورة{2}").format(T(' في ').join(parts), len(self.results), more) + (T("، الأقرب أولًا.") if words else ".")
            if weak and not chosen:
                text += T(" التطابق ضعيف: غالبًا مفيش صور للكلمة دي في الفولدر، ودي أقرب حاجة ليها.")
        self.summary.setText(text)
        # only what can be used right now is on screen
        self.how.setVisible(len(chosen) > 1)
        self.chk_only.setVisible(bool(chosen))
        self.strict_box.setVisible(bool(words))
        self.b_folders.setVisible(any(p.name and p.name != "أنا" for p in self.persons))
        self.b_copy.setEnabled(bool(self.results))

    def drop_missing(self):
        """Photos were deleted from the results: they leave the list that gets copied too."""
        self.results = [p for p in self.results if p.exists()]

    # ---------------------------------------------------------------- copy
    def selection_changed(self, *_):
        n = len(self.photos.selectedItems())
        if self.b_copy.value() == "move":
            self.b_copy.setText(T("انقل المحدد ({0})…").format(n) if n else T("انقل الصور لفولدر…"))
        else:
            self.b_copy.setText(T("انسخ المحدد ({0})…").format(n) if n else T("انسخ الصور لفولدر…"))

    def copy_results(self):
        """Copy (or move, when the button says so) the selected photos, or every result when
        none is selected."""
        todo = self.photos.paths() or self.results
        move = self.b_copy.value() == "move"
        title = T("انقل الصور لفولدر") if move else T("انسخ الصور لفولدر")
        dest = QFileDialog.getExistingDirectory(self, title) if todo else ""
        if not dest:
            return
        if move:
            ok = QMessageBox.question(
                self, T("تأكيد"), T("هيتنقل {0} صورة من مكانها إلى:\n{1}\n\nالصور مش هتفضل في فولدرها الأصلي. نكمل؟").format(len(todo), dest))
            if ok != QMessageBox.StandardButton.Yes:
                return
        self.copy([(p, Path(dest)) for p in todo], T("إلى {0}").format(dest), move)

    def copy_named(self):
        """One folder per named person, each holding copies of their photos."""
        named = [p for p in self.persons if p.name and p.name != "أنا"]
        dest = QFileDialog.getExistingDirectory(self, T("المكان اللي هتتعمل فيه فولدرات الأشخاص")) if named else ""
        if not dest:
            return
        total = sum(len(p.photos) for p in named)
        ok = QMessageBox.question(
            self, T("تأكيد"), T("هيتعمل {0} فولدر جوه:\n{1}\n\nوهيتنسخ فيهم {2} صورة (الصورة اللي فيها شخصين متسمّيين هتتنسخ عند الاتنين). الصور الأصلية مش هتتحرك. نكمل؟").format(len(named), dest, total))
        if ok == QMessageBox.StandardButton.Yes:
            self.copy([(photo, Path(dest) / (_clean_name(p.name) or "Person")) for p in named for photo in sorted(p.photos)],
                      T("في {0} فولدر جوه {1}").format(len(named), dest))

    def copy(self, jobs: list[tuple[Path, Path]], where: str, move: bool = False):
        """Copy each (photo, folder) off the window thread. A photo already there is not copied
        twice. With *move* the photo leaves its place, and a photo that only looks like one
        already there is never taken for it. A name taken by another photo is put to the user
        first (ui.ask_clash): replace, skip, or rename."""
        bin_to, bin_folder = trash_page.target(), trash_page.folder()  # read here: the copy runs off the window thread
        taken, claimed = [], set()
        for photo, folder in jobs:
            target = Path(folder) / photo.name
            if (target.exists() and not already_there(photo, target, move)) or str(target).lower() in claimed:
                taken.append(photo)
            claimed.add(str(target).lower())
        clash = ui.ask_clash(self, len(taken)) if taken else "rename"
        if clash is None:
            return

        def work(progress, cancelled):
            copied = failed = 0
            for n, (photo, folder) in enumerate(jobs):
                if cancelled():
                    break
                if n % 10 == 0:
                    progress(T("جاري النقل…") if move else T("جاري النسخ…"), n, len(jobs))
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    target = folder / photo.name
                    if already_there(photo, target, move):
                        copied += 1  # the same photo, copied here before
                        continue
                    if target.exists():
                        if clash == "skip":
                            continue
                        if clash == "replace":  # the photo replaced goes to the bin, where it can be put back
                            if trash.delete([target], bin_to, bin_folder) or target.exists():
                                failed += 1
                                continue
                        else:
                            k = 2
                            while target.exists():
                                target = folder / f"{photo.stem} ({k}){photo.suffix}"
                                k += 1
                    if move:
                        shutil.move(photo, target)
                    else:
                        shutil.copy2(photo, target)
                    copied += 1
                except OSError:
                    failed += 1
            return copied, failed

        def finished(result):
            copied, failed = result
            if move:
                done = T("اتنقل {0} صورة {1}.").format(copied, where) + (T(" {0} ما اتنقلتش.").format(failed) if failed else "")
                # the folder holds fewer photos now: read it again (from what is kept, so quickly)
                self.read_for = self.index = self.scores = None
                self.moved_note = done
                self.read_people()
                return
            self.status.setText(T("اتنسخ {0} صورة {1}. الأصل زي ما هو في مكانه.").format(copied, where)
                                + (T(" {0} ما اتنسختش.").format(failed) if failed else ""))

        self.run_task(work, finished)

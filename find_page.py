"""One search place: pick a folder, then look for people, things, or both."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar,
    QFrame, QPushButton, QSizePolicy, QSlider, QSpinBox, QSplitter,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import faces, memory, people, search, vision
from organizer.scan import scan

INDEX = Qt.ItemDataRole.UserRole
MAX_PEOPLE_RESULTS = 1500
SHOWN = 600
ICON_FILTER = "\uE71C"
ICON_SLIDE = "\uE76C"  # points right: the people panel slides off that way
ICON_SLIDE_BACK = "\uE76B"


class FindPage(QWidget):
    worked_people = Signal(str)
    worked_search = Signal(str, str)
    stage_changed = Signal()

    def __init__(self, task_class):
        super().__init__()
        self.setObjectName("page")
        self.Task = task_class
        self.task = None
        self.face_data: dict[Path, list | None] = {}
        self.persons: list[people.Person] = []
        self.index: search.Index | None = None
        self.scores = None
        self.results: list[Path] = []
        self._faces_for = ""
        self._words_for = ""

        outer = ui.page_layout(self)
        self.stages = QStackedWidget()
        outer.addWidget(self.stages, 1)
        self.stages.addWidget(self._folder_stage())
        self.stages.addWidget(self._search_stage())

    def folder_ready(self) -> bool:
        text = self.folder.text().strip().strip('"')
        return bool(text) and Path(text).is_dir()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "people_clip"):
            self._refresh_people_layout()

    def doing(self) -> str:
        if not self.folder_ready() or self.stages.currentIndex() == 0:
            return "اختار فولدر الصور. بعد كده شريط البحث هيظهر على طول."
        kind = {"all": "الكل", "people": "أشخاص", "things": "حاجات"}[self.kind.value()]
        return f"بتدوّر في {Path(self.folder.text().strip()).name} · الفلتر: {kind}."

    # -------------------------------------------------------------- folder
    def _folder_stage(self) -> QWidget:
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("لسه ما اخترتش فولدر الصور")
        self.folder.setReadOnly(True)
        self.folder_err = ui.FieldError(self.folder)
        self.b_pick = QPushButton("اختيار فولدر الصور")
        self.b_pick.setObjectName("pickBtn")
        self.b_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_pick.clicked.connect(self.pick)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.chk_sub.toggled.connect(self._scope_changed)
        self.folder.textChanged.connect(self._refresh_folder_stage)
        self.b_next = QPushButton("التالي")
        self.b_next.setObjectName("nextBtn")
        self.b_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_next.setEnabled(False)
        self.b_next.clicked.connect(self.start_chosen_folder)
        setup = ui.card(
            ui.label("فين فولدر الصور اللي عايز تدوّر فيه؟", "ask"),
            ui.label("اختار الفولدر. البحث هيبدأ من غير ما ينقل أو يمسح أي صورة."),
            self.b_pick,
            self.folder,
            self.folder_err,
            self.chk_sub,
            title="اختيار الفولدر",
        )
        setup.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        box_row = QHBoxLayout()
        box_row.setSpacing(0)
        box_row.addStretch(20)
        box_col = QVBoxLayout()
        box_col.setSpacing(14)
        box_col.addWidget(setup)
        next_row = QHBoxLayout()
        next_row.addStretch(1)
        next_row.addWidget(self.b_next)
        next_row.addStretch(1)
        box_col.addLayout(next_row)
        box_row.addLayout(box_col, 60)
        box_row.addStretch(20)
        page = QWidget()
        page.setObjectName("plain")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.addStretch(1)
        lay.addLayout(box_row)
        lay.addStretch(2)
        return page

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))
            self._refresh_folder_stage()

    def _refresh_folder_stage(self):
        self.b_next.setEnabled(self.folder_ready())

    def start_chosen_folder(self):
        if self.folder_ready():
            self.open_folder(self.folder.text().strip())

    def open_folder(self, folder: str, query: str = "", kind: str = "all"):
        path = str(Path(folder))
        changed = path != self.folder.text().strip()
        self.folder.setText(path)
        if changed:
            self._reset_folder()
        self.stages.setCurrentIndex(1)
        self.folder_chip.setText(Path(path).name)
        self.kind.set(kind if kind in ("all", "people", "things") else "all")
        QTimer.singleShot(0, self._refresh_people_layout)
        if query:
            self.query.setText(query)
        self._apply_kind()
        self.stage_changed.emit()
        self.query.setFocus()
        if self._faces_for != path:
            self.read_faces()
        elif query and kind != "people":
            self.run_search()

    def change_folder(self):
        self.stages.setCurrentIndex(0)
        self._refresh_folder_stage()
        self.stage_changed.emit()

    def _reset_folder(self):
        self.face_data, self.persons = {}, []
        self.index = self.scores = None
        self.results = []
        self._faces_for = self._words_for = ""
        self.faces_list.clear()
        self.photos.clear()
        self.summary.setText("")
        self.query.clear()

    # -------------------------------------------------------------- search
    def _search_stage(self) -> QWidget:
        page = QWidget()
        page.setObjectName("plain")
        self._search_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.folder_chip = QLabel("")
        self.folder_chip.setObjectName("cardTitle")
        self.b_change = ui.kind(QPushButton("تغيير الفولدر"), "quiet")
        self.b_change.clicked.connect(self.change_folder)
        self.b_cancel = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_cancel.hide()
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        top.addWidget(self.folder_chip)
        top.addWidget(self.b_change)
        top.addStretch(1)
        top.addWidget(self.b_cancel)
        lay.addLayout(top)

        self.query = QLineEdit()
        self.query.setObjectName("findBar")
        self.query.setPlaceholderText("دوّر على شخص أو حاجة…")
        self.query.setMinimumHeight(48)
        ui.search_field(self.query, self.run_search)
        self.query.textChanged.connect(self._query_typed)
        self.query_err = ui.FieldError(self.query)
        lay.addWidget(self.query)
        lay.addWidget(self.query_err)

        self.min_photos = QSpinBox()
        self.min_photos.setRange(1, 500)
        self.min_photos.setValue(3)
        self.min_photos.valueChanged.connect(self.fill_people)
        self.how_seg = ui.Segmented([("all", "كلهم مع بعض"), ("any", "أي واحد")], "all")
        self.how_seg.setObjectName("choiceSeg")
        self.how_seg.setToolTip("كلهم مع بعض في نفس الصورة، أو أي واحد منهم")
        self.how_seg.changed.connect(lambda _v: self.search_people())
        self.only_seg = ui.Segmented([("with", "معاه ناس"), ("only", "الشخص لوحده")], "with")
        self.only_seg.setObjectName("choiceSeg")
        self.only_seg.changed.connect(lambda _v: self.search_people())
        self.how_box = QWidget()
        self.only_box = QWidget()
        self.strict = QSlider(Qt.Orientation.Horizontal)
        self.strict.setRange(35, 90)
        self.strict.setFixedWidth(120)
        self.strict.setValue(int(ui.load_settings().get("search_strict", 60)))
        self.strict.setToolTip("ناحية «أكتر»: صور أكتر وفيها غلط أكتر. ناحية «أدق»: صور أقل وأقرب للمطلوب.")
        self.strict.valueChanged.connect(self.show_word_results)
        self.strict.sliderReleased.connect(lambda: ui.save_setting("search_strict", self.strict.value()))

        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.b_slide = QToolButton()
        self.b_slide.setObjectName("slideBtn")
        self.b_slide.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_slide.setToolTip("اسحب لوحة الأشخاص")
        self.b_slide.setIcon(ui.glyph_icon(ICON_SLIDE, 16))
        self.b_slide.setIconSize(QSize(16, 16))
        self.b_slide.clicked.connect(self.toggle_people)
        self.kind = ui.Segmented([("all", "الكل"), ("people", "أشخاص"), ("things", "حاجات")])
        self.kind.changed.connect(lambda _k: self._apply_kind())
        filters.addWidget(self.kind)
        filters.addStretch(1)
        self.filter_body = QWidget()
        filter_lay = QHBoxLayout(self.filter_body)
        filter_lay.setContentsMargins(0, 0, 0, 0)
        filter_lay.setSpacing(10)
        self.things_filters = QWidget()
        things_lay = QHBoxLayout(self.things_filters)
        things_lay.setContentsMargins(0, 0, 0, 0)
        things_lay.setSpacing(8)
        things_lay.addWidget(ui.label("نتايج أكتر", wrap=False))
        things_lay.addWidget(self.strict)
        things_lay.addWidget(ui.label("أدق", wrap=False))
        filter_lay.addWidget(self.things_filters)
        self.filter_body.hide()
        how_lay = QHBoxLayout(self.how_box)
        how_lay.setContentsMargins(0, 0, 0, 0)
        how_lay.addWidget(self.how_seg)
        only_lay = QHBoxLayout(self.only_box)
        only_lay.setContentsMargins(0, 0, 0, 0)
        only_lay.addWidget(self.only_seg)
        self.how_box.hide()
        self.only_box.hide()
        self.b_filter = QToolButton()
        self.b_filter.setObjectName("gearBtn")
        self.b_filter.setCheckable(True)
        self.b_filter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_filter.setToolTip("فلتر البحث")
        self.b_filter.setIcon(ui.glyph_icon(ICON_FILTER, 18))
        self.b_filter.setIconSize(QSize(18, 18))
        self.b_filter.toggled.connect(self._toggle_filter)
        filters.addWidget(self.how_box)
        filters.addWidget(self.only_box)
        filters.addWidget(self.filter_body)
        filters.addWidget(self.b_filter)
        lay.addLayout(filters)

        self.people_panel = QFrame()
        self.people_panel.setObjectName("peoplePane")
        side = QVBoxLayout(self.people_panel)
        side.setContentsMargins(14, 12, 14, 12)
        side.setSpacing(8)
        side_head = QHBoxLayout()
        side_head.setContentsMargins(0, 0, 0, 0)
        side_title = QLabel("الأشخاص")
        side_title.setObjectName("cardTitle")
        side_head.setSpacing(8)
        side_head.addWidget(self.b_slide)
        side_head.addWidget(side_title)
        side_head.addWidget(QLabel("من"))
        side_head.addWidget(self.min_photos)
        side_head.addWidget(QLabel("صور"))
        side_head.addStretch(1)
        side.addLayout(side_head)
        self._people_head = side_head

        self.faces_list = ui.HintList()
        self.faces_list.hint = "الوشوش هتظهر هنا بعد قراءة الفولدر"
        self.faces_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.faces_list.setIconSize(QSize(72, 72))
        self.faces_list.setGridSize(QSize(96, 112))
        self.faces_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.faces_list.setMovement(QListWidget.Movement.Static)
        self.faces_list.setWordWrap(True)
        self.faces_list.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.faces_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self.faces_list.itemSelectionChanged.connect(self.search_people)
        ui.easy_deselect(self.faces_list)
        self.faces_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.faces_list.customContextMenuRequested.connect(self.face_menu)
        self.faces_list.itemDoubleClicked.connect(lambda it: self.ask_name(self.persons[it.data(INDEX)]))
        side.addWidget(self.faces_list, 1)
        side.addWidget(ui.thumb_slider(self.faces_list, "thumb_find_faces", 72, 40, "حجم الوشوش"))

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.photos = ui.PhotoGrid()
        self.photos.hint = "اختار وش من اليمين، أو اكتب حاجة في البحث"
        self.photos.setIconSize(QSize(160, 160))
        self.photos.setGridSize(QSize(180, 196))
        self.photos.itemSelectionChanged.connect(self.selection_changed)
        self.people_clip = QWidget()
        self.people_clip.setObjectName("plain")
        self.people_panel.setParent(self.people_clip)
        self.split = QSplitter()
        self.split.addWidget(self.people_clip)
        self.split.addWidget(self.photos)
        self.split.setStretchFactor(0, 28)
        self.split.setStretchFactor(1, 72)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(12)
        self.split.splitterMoved.connect(self._split_moved)
        saved = ui.load_settings().get("find_split_ratio")
        self._split_ratio = float(saved) if ui.load_settings().get("find_split_user") and saved else 0.28
        self.people_clip.setMinimumWidth(0)
        lay.addWidget(self.split, 1)
        lay.addWidget(self.bar)
        self._people_width = 280
        self._sliding = False
        self._slide_pos = 0.0
        self.slide = QPropertyAnimation(self, b"slidePos", self)
        self.slide.setDuration(260)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.finished.connect(self._slide_done)
        self.set_people_open(ui.load_settings().get("find_people_open", True), animate=False)
        if ui.load_settings().get("find_filter_open"):
            self.b_filter.setChecked(True)
        self._sync_filter_bits()

        foot = QHBoxLayout()
        foot.addWidget(ui.thumb_slider(self.photos, "thumb_find", 160, 36))
        foot.addSpacing(12)
        self.summary = QLabel("")
        self.summary.setObjectName("status")
        self.summary.setWordWrap(True)
        self.b_folders = ui.kind(QPushButton("فولدر لكل شخص متسمّي…"), "quiet")
        self.b_folders.clicked.connect(self.copy_named)
        self.b_folders.hide()
        self.b_copy = ui.kind(QPushButton("انسخ الصور لفولدر…"), "primary")
        self.b_copy.clicked.connect(self.copy_results)
        self.b_copy.setEnabled(False)
        ui.steady_footer(self.summary, self.b_copy, "انسخ المحدد (99999)…")
        foot.addWidget(self.status, 1)
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.b_folders)
        foot.addWidget(self.b_copy)
        lay.addLayout(foot)
        ui.tidy_spins(self)
        return page

    def _scope_changed(self, *_):
        if self.folder_ready() and self.stages.currentIndex() == 1:
            self._reset_folder()
            self.read_faces()

    def _apply_kind(self):
        kind = self.kind.value()
        people_on = kind in ("all", "people")
        things_on = kind in ("all", "things")
        self._sync_people_pane()
        self._sync_filter_bits()
        self.b_folders.setVisible(people_on and any(p.name and p.name != "أنا" for p in self.persons))
        hints = {
            "all": "دوّر على شخص أو حاجة…",
            "people": "اكتب اسم شخص، أو دوس على وشه…",
            "things": "اكتب قطة أو بحر أو تورتة عيد ميلاد…",
        }
        self.query.setPlaceholderText(hints[kind])
        if kind == "people":
            self.fill_people()
        elif kind == "things" and self.scores is not None:
            self.show_word_results()
        elif kind == "all" and not self.query.text().strip():
            self.photos.clear()
            self.photos.hint = "اختار وش، أو اكتب حاجة بتدوّر عليها"
            self.summary.setText("")
        self.stage_changed.emit()

    def _toggle_filter(self, opened: bool):
        self.filter_body.setVisible(opened)
        self._sync_filter_bits()
        ui.save_setting("find_filter_open", opened)

    def _sync_filter_bits(self):
        kind = self.kind.value()
        self.things_filters.setVisible(kind in ("all", "things"))
        self.b_filter.setVisible(kind in ("all", "things"))
        if kind == "people" and self.b_filter.isChecked():
            self.b_filter.setChecked(False)
        opened = self._people_shown()
        people_mode = kind != "things"
        self.b_slide.setVisible(people_mode)
        self.b_slide.setIcon(ui.glyph_icon(ICON_SLIDE if opened else ICON_SLIDE_BACK, 16))
        self.b_slide.setToolTip("اسحب لوحة الأشخاص لليمين" if opened else "رجّع لوحة الأشخاص")
        if kind == "things":
            self.how_box.hide()
            self.only_box.hide()

    def slidePos(self) -> float:
        return self._slide_pos

    def setSlidePos(self, value: float):
        self._slide_pos = float(value)
        self._place_people()

    slidePos = Property(float, slidePos, setSlidePos)

    def toggle_people(self):
        self.set_people_open(not self._people_shown(), animate=True)

    def _people_shown(self) -> bool:
        return self.people_clip.isVisible() and self._slide_pos < 0.98

    def _faces_ratio(self) -> float:
        if ui.load_settings().get("find_split_user"):
            return min(0.55, max(0.18, float(ui.load_settings().get("find_split_ratio", 0.28))))
        return 0.28

    def _apply_split(self):
        if self._sliding or self._slide_pos > 0 or not self.people_clip.isVisible():
            return
        total = max(self.split.width() - self.split.handleWidth(), 1)
        if total < 80:
            return
        faces = max(1, int(round(total * self._faces_ratio())))
        photos = max(1, total - faces)
        if self.split.sizes() != [faces, photos]:
            self.split.blockSignals(True)
            self.split.setSizes([faces, photos])
            self.split.blockSignals(False)
        self._people_width = max(self.people_clip.width(), faces)

    def _split_moved(self, *_):
        if self._sliding or self._slide_pos > 0 or not self.people_clip.isVisible():
            return
        total = max(self.split.width() - self.split.handleWidth(), 1)
        faces = max(self.people_clip.width(), 1)
        self._split_ratio = faces / total
        self._people_width = faces
        ui.save_setting("find_split_user", True)
        ui.save_setting("find_split_ratio", self._split_ratio)
        ui.save_setting("split_find", self.split.sizes())
        self._place_people()

    def _sync_people_pane(self):
        if self.kind.value() == "things":
            self.slide.stop()
            self._sliding = False
            self._slide_pos = 1.0
            self.people_clip.hide()
            self.b_slide.hide()
            return
        want = bool(ui.load_settings().get("find_people_open", True))
        if self.kind.value() == "people":
            want = True
        self.set_people_open(want, animate=False)

    def _refresh_people_layout(self):
        if not hasattr(self, "people_clip"):
            return
        if self.kind.value() == "things":
            self.b_slide.hide()
            return
        if self._people_shown():
            self._apply_split()
            self._place_people()
            self._dock_slide(True)
        elif not self._sliding:
            self._dock_slide(False)

    def _dock_slide(self, opened: bool):
        if opened:
            if self.b_slide.parent() is not self.people_panel:
                self.b_slide.setParent(self.people_panel)
            if self._people_head.indexOf(self.b_slide) < 0:
                self._people_head.insertWidget(0, self.b_slide)
            self.b_slide.show()
            return
        self._people_head.removeWidget(self.b_slide)
        self.b_slide.setParent(self._search_page)
        self.b_slide.show()
        self.b_slide.raise_()
        self._place_closed_slide()

    def _place_closed_slide(self):
        if self.b_slide.parent() is not self._search_page:
            return
        self.b_slide.adjustSize()
        corner = self.photos.mapTo(self._search_page, self.photos.rect().topRight())
        x = max(8, corner.x() - self.b_slide.width() - 8)
        self.b_slide.move(x, corner.y() + 8)
        self.b_slide.raise_()

    def _place_people(self):
        width = max(self._people_width, 1)
        shown = max(0, int(round(width * (1.0 - self._slide_pos))))
        self.people_clip.setFixedWidth(shown if self._sliding or self._slide_pos > 0 else max(shown, width))
        if not self._sliding and self._slide_pos <= 0:
            self.people_clip.setMinimumWidth(0)
            self.people_clip.setMaximumWidth(16777215)
            self.people_panel.setGeometry(0, 0, self.people_clip.width(), self.people_clip.height())
        else:
            self.people_clip.setMinimumWidth(0)
            self.people_clip.setMaximumWidth(shown)
            # Slide the faces to the right while the clip closes, so they leave toward the right edge.
            self.people_panel.setGeometry(int(round(width * self._slide_pos)), 0, width, self.people_clip.height())

    def set_people_open(self, opened: bool, animate: bool = True):
        ui.save_setting("find_people_open", opened)
        if opened:
            self._dock_slide(True)
        if not animate or not self.isVisible():
            self.slide.stop()
            self._sliding = False
            self._slide_pos = 0.0 if opened else 1.0
            self.people_clip.setVisible(opened)
            if opened:
                self._apply_split()
            else:
                self._dock_slide(False)
            self._place_people()
            self._sync_filter_bits()
            return
        self._sliding = True
        self.slide.stop()
        if opened:
            self._people_width = max(1, int(round(max(self.split.width() - self.split.handleWidth(), 1) * self._faces_ratio())))
        self.people_clip.show()
        self.slide.setStartValue(self._slide_pos)
        self.slide.setEndValue(0.0 if opened else 1.0)
        self.slide.start()

    def _slide_done(self):
        if not self._sliding:
            return
        self._sliding = False
        opened = self._slide_pos < 0.5
        self.people_clip.setVisible(opened)
        if opened:
            self._slide_pos = 0.0
            self._dock_slide(True)
            self._apply_split()
        else:
            self._dock_slide(False)
        self._place_people()
        self._sync_filter_bits()

    def _query_typed(self, text: str):
        if self.kind.value() == "people":
            self.fill_people()

    # --------------------------------------------------------------- tasks
    def set_busy(self, busy: bool):
        for w in (self.b_pick, self.b_next, self.b_change, self.folder, self.query, self.chk_sub, self.kind):
            w.setEnabled(not busy)
        self.b_cancel.setVisible(busy)
        self.bar.setVisible(busy)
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

    def _start(self, work, finished):
        self.task = self.Task(work)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(finished)
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def read_faces(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        recursive = self.chk_sub.isChecked()
        folder = str(root)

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
            self._faces_for = folder
            if not self.persons:
                self.status.setText("ملقتش وشوش واضحة في الفولدر ده. تقدر تدوّر بالكلام عادي.")
                self.fill_people()
                return
            self.fill_people()
            memory.remember_people(self.persons)
            self.worked_people.emit(folder)
            if self.query.text().strip() and self.kind.value() != "people":
                self.run_search()

        self._start(work, finished)

    def allow_download(self) -> bool:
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

    def read_words(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        if not vision.ready() and not self.allow_download():
            return
        recursive = self.chk_sub.isChecked()
        folder = str(root)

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
            vision.unload()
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
            self._words_for = folder
            skipped = f" ({index.unreadable} صورة ما اتقرتش.)" if index.unreadable else ""
            self.status.setText(f"{len(index.paths)} صورة جاهزة للبحث.{skipped}")
            if self.query.text().strip():
                self.run_search()

        self._start(work, finished)

    # ------------------------------------------------------------- people
    def label(self, index: int) -> str:
        p = self.persons[index]
        return f"{p.name or f'شخص {index + 1}'}\n{len(p.photos)} صورة"

    def fill_people(self):
        needle = self.query.text().strip() if self.kind.value() == "people" else ""
        self.faces_list.blockSignals(True)
        self.faces_list.clear()
        shown = 0
        for i, p in enumerate(self.persons):
            if len(p.photos) < self.min_photos.value():
                continue
            name = p.name or f"شخص {i + 1}"
            if needle and needle not in name:
                continue
            icon = QIcon(QPixmap(str(p.cover.crop))) if p.cover and p.cover.crop.exists() else QIcon()
            item = QListWidgetItem(icon, self.label(i))
            item.setData(INDEX, i)
            item.setToolTip("كليك: اعرض صوره. كليك تاني أو Esc: شيله. دبل كليك أو كليك يمين: سمّيه.")
            self.faces_list.addItem(item)
            shown += 1
        self.faces_list.blockSignals(False)
        self.b_folders.setVisible(self.kind.value() != "things" and any(p.name and p.name != "أنا" for p in self.persons))
        if self.kind.value() != "things":
            self.search_people()
        if self.persons and self.kind.value() != "things":
            photos = sum(1 for v in self.face_data.values() if v)
            self.status.setText(
                f"اتلقى {len(self.persons)} شخص مختلف في {photos} صورة فيها وشوش؛ معروض منهم {shown}. "
                "دوس على وش أو أكتر.")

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
        memory.remember_people(self.persons)
        self.fill_people()

    def _sync_people_choice(self, count: int):
        show = count >= 1 and self.kind.value() != "things"
        self.how_box.setVisible(show and count >= 2)
        self.only_box.setVisible(show)
        if count == 1:
            self.only_seg.buttons["only"].setText("الشخص لوحده")
            self.only_seg.buttons["with"].setText("معاه ناس")
        elif count == 2:
            self.only_seg.buttons["only"].setText("الشخصين بس")
            self.only_seg.buttons["with"].setText("معاهم ناس")
        elif count >= 3:
            self.only_seg.buttons["only"].setText("اللي متعلّم عليهم بس")
            self.only_seg.buttons["with"].setText("معاهم حد")

    def search_people(self):
        if self.kind.value() == "things":
            return
        chosen = self.chosen()
        self._sync_people_choice(len(chosen))
        if not chosen and self.kind.value() == "all" and self.scores is not None and self.query.text().strip():
            return
        together = len(chosen) <= 1 or self.how_seg.value() == "all"
        nobody_else = bool(chosen) and self.only_seg.value() == "only"
        self.results = people.search(chosen, together, self.face_data, nobody_else)
        self.photos.clear()
        for p in self.results[:MAX_PEOPLE_RESULTS]:
            t = faces.thumb_path(p)
            item = QListWidgetItem(QIcon(QPixmap(str(t))) if t.exists() else QIcon(), p.name)
            item.setData(INDEX, str(p))
            item.setToolTip(f"{p}\nدبل كليك للفتح، كليك يمين للنسخ والقص والفتح")
            self.photos.addItem(item)
        if not chosen:
            if self.kind.value() == "people" or not self.query.text().strip():
                self.summary.setText("")
        else:
            names = " + ".join(p.name or f"شخص {self.persons.index(p) + 1}" for p in chosen)
            how = "مع بعض" if self.how_seg.value() == "all" and len(chosen) > 1 else ""
            more = f" (معروض أول {MAX_PEOPLE_RESULTS})" if len(self.results) > MAX_PEOPLE_RESULTS else ""
            self.summary.setText(f"{names} {how}: {len(self.results)} صورة{more}")
        self.b_copy.setEnabled(bool(self.results))
        self.status.setVisible(not bool(self.summary.text()))

    def copy_named(self):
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

    # --------------------------------------------------------------- words
    def run_search(self):
        text = self.query.text().strip()
        if self.kind.value() == "people":
            self.fill_people()
            return
        if not text:
            self.query_err.fail("اكتب كلمة أو جملة الأول، زي: قطة، بحر، تورتة عيد ميلاد.")
            return
        if self.kind.value() == "all":
            named = [p for p in self.persons if p.name and text in p.name]
            if named and self.index is None:
                self._select_named(named[0])
                return
        if self.index is None or self._words_for != self.folder.text().strip():
            self.read_words()
            return
        try:
            self.scores = self.index.scores(text)
        except vision.ModelMissing:
            self.query_err.fail("موديل فهم الصور مش موجود على الجهاز. حمّله من صفحة الإعدادات.")
            return
        self.show_word_results()
        self.worked_search.emit(self.folder.text().strip().strip('"'), text)

    def _select_named(self, person):
        for i in range(self.faces_list.count()):
            item = self.faces_list.item(i)
            if self.persons[item.data(INDEX)] is person:
                self.faces_list.clearSelection()
                item.setSelected(True)
                return

    def show_word_results(self, *_):
        if self.kind.value() == "people" or self.index is None or self.scores is None:
            return
        found, weak = search.pick(self.index.paths, self.scores, self.strict.value() / 100)
        self.results = [p for p, _s in found]
        self.photos.clear()
        for p in self.results[:SHOWN]:
            t = faces.thumb_path(p)
            item = QListWidgetItem(QIcon(QPixmap(str(t))) if t.exists() else QIcon(), p.name)
            item.setData(INDEX, str(p))
            item.setToolTip(f"{p}\nدبل كليك للفتح، كليك يمين للنسخ والقص والفتح")
            self.photos.addItem(item)
        more = f" (معروض أول {SHOWN})" if len(self.results) > SHOWN else ""
        text = f"«{self.query.text().strip()}»: {len(self.results)} صورة{more}، الأقرب أولًا."
        if weak:
            text += " التطابق ضعيف: غالبًا مفيش صور للكلمة دي في الفولدر، ودي أقرب حاجة ليها."
        self.summary.setText(text)
        self.b_copy.setEnabled(bool(self.results))

    def picked(self) -> list[Path]:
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

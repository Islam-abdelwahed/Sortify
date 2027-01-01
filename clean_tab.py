"""The "stock-take" tab: review what the folder could do without.

Analyze -> look at each category -> tick / untick -> move the ticked files to
a review folder inside the scanned folder. Nothing is deleted, and the move
can be undone.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QStyle,
    QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import apply as fileops
from organizer import clean, faces

MAX_FLAT = 800
GROUPS_PER_PAGE = 60
SHOT = Qt.ItemDataRole.UserRole

CATEGORIES = [
    (clean.DUPES, "صور مكررة"),
    (clean.BURSTS, "لقطات كتير لنفس المشهد"),
    (clean.BLURRY, "مهزوزة / مش واضحة"),
    (clean.DARK, "مظلمة أو فاضية"),
    (clean.SHORT, "فيديوهات قصيرة جدًا"),
    (clean.MISC, "ملفات تانية (تالف، صغير، مش صورة)"),
]
STEP_TEXT = {"scan": "قراءة الملفات…", "measure": "فحص الصور والفيديوهات…"}


def mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 104858 else f"{n / 1024:.0f} KB"


class Thumb(QLabel):
    """A thumbnail that opens the real file when double-clicked."""

    def __init__(self, shot: clean.Shot, side: int):
        super().__init__()
        self.path = shot.path
        self.setFixedSize(side, side)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setToolTip(f"{shot.path}\nدبل كليك لفتح الملف بالحجم الكامل، كليك يمين للنسخ والفتح")
        t = faces.thumb_path(shot.path)
        if t.exists():
            self.setPixmap(QPixmap(str(t)).scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        else:
            self.setText("(مفيش معاينة)")

    def mouseDoubleClickEvent(self, _event):
        ui.open_file(self.path)

    def contextMenuEvent(self, event):
        ui.file_menu(self, [self.path], self.path, event.globalPos(), allow_cut=False)
        if not self.path.exists():
            self.hide()


class CleanTab(QWidget):
    worked = Signal(str)  # folder that was inventoried
    step_changed = Signal(int)

    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        self.root: Path | None = None
        self.shots: list[clean.Shot] = []
        self.report: clean.Report | None = None
        self.suggested: dict[int, str] = {}
        self.choice: dict[int, bool] = {}  # the user's own ticks, kept across re-judging
        self.best_override: dict[int, int] = {}  # id(any shot of a group) -> id(best shot)
        self.dupe_page = 0
        self.by_id: dict[int, clean.Shot] = {}
        self._filling = False

        outer = ui.page_layout(self)
        outer.addWidget(ui.header(
            "جرد وتنظيف",
            "بيطلّع المكرر والمهزوز والفيديوهات القصيرة وأي عبث، على 3 خطوات. "
            "مفيش حاجة بتتمسح: اللي تعلّم عليه بيتنقل لفولدر مراجعة وتقدر ترجّعه."))
        self.steps = ui.Steps(["اختيار الفولدر", "أدوّر على إيه", "النتيجة"])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1: the folder, same shape as sorting setup
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("لسه ما اخترتش فولدر الصور")
        self.folder.setReadOnly(True)
        self.folder_err = ui.FieldError(self.folder)
        self.folder.textChanged.connect(self._refresh_setup)
        self.folder.returnPressed.connect(self.to_settings)
        self.b_pick = QPushButton("اختيار فولدر الصور")
        self.b_pick.setObjectName("pickBtn")
        self.b_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_pick.clicked.connect(self.pick)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.chk_sub.toggled.connect(self._scope_from_check)
        self.b_offer = ui.kind(QPushButton("استخدم فولدر آخر ترتيب"), "quiet")
        self.b_offer.clicked.connect(self.use_offered)
        self.b_offer.hide()
        self._offered = ""
        self.b_next = QPushButton("التالي")
        self.b_next.setObjectName("nextBtn")
        self.b_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_next.setEnabled(False)
        self.b_next.clicked.connect(self.to_settings)
        self.b_undo = ui.kind(QPushButton("تراجع عن آخر نقل في الفولدر ده"), "quiet")
        self.b_undo.clicked.connect(self.undo)
        setup = ui.card(
            ui.label("فين فولدر الصور اللي عايز تجرده؟", "ask"),
            ui.label("اختار الفولدر. مفيش حاجة هتتنقل قبل ما تشوف النتيجة وتراجعها بنفسك."),
            self.b_pick,
            self.folder,
            self.folder_err,
            self.chk_sub,
            self.b_offer,
            title="اختيار الفولدر",
        )
        setup.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        next_row = QHBoxLayout()
        next_row.addStretch(1)
        next_row.addWidget(self.b_next)
        next_row.addStretch(1)
        box_row = QHBoxLayout()
        box_row.setSpacing(0)
        box_row.addStretch(20)
        box_col = QVBoxLayout()
        box_col.setSpacing(14)
        box_col.addWidget(setup)
        box_col.addLayout(next_row)
        box_col.addWidget(self.b_undo, 0, Qt.AlignmentFlag.AlignCenter)
        box_row.addLayout(box_col, 60)
        box_row.addStretch(20)
        step1 = QWidget()
        step1.setObjectName("plain")
        lay1 = QVBoxLayout(step1)
        lay1.setContentsMargins(0, 6, 0, 0)
        lay1.setSpacing(12)
        lay1.addStretch(1)
        lay1.addLayout(box_row)
        lay1.addStretch(2)
        self.flow.addWidget(step1)
        self._refresh_setup()

        # step 2: what to look for, each a question with explicit answers
        defaults = clean.Options()
        self.short = QDoubleSpinBox()
        self.short.setRange(0.5, 60)
        self.short.setDecimals(1)
        self.short.setSingleStep(0.5)
        self.short.setValue(defaults.short_seconds)
        self.short.valueChanged.connect(self.rejudge)
        self.q_scope = ui.Choice(
            "أفحص فين",
            [("deep", "الفولدر وكل اللي جواه"), ("flat", "الفولدر نفسه بس")],
            {"deep": "هيتفحص الفولدر وكل الفولدرات الفرعية اللي تحته مهما كان عمقها.",
             "flat": "هتتفحص الملفات اللي في الفولدر مباشرة بس. الفولدرات الفرعية مش هتتلمس."})
        self.q_dupes = ui.Choice(
            "الصور المكررة",
            [("exact", "المتطابقة تمامًا بس"), ("same", "نفس الصورة"), ("near", "والمتشابهة كمان"), ("off", "ما تدوّرش")],
            {"exact": "النسخ اللي هي نفس الملف بالظبط بس. آمن جدًا، بس مش هيمسك نسخة واتساب من نفس الصورة.",
             "same": "نفس الصورة حتى لو بجودة أو مقاس أو صيغة مختلفة (نسخة واتساب، نسخة متصغّرة). هتشوف كل النسخ جنب بعض والأفضل متعلّم.",
             "near": "كمان اللقطات اللي شبه بعض جدًا ومتاخدة ورا بعض. هيطلّع أكتر، وبعضهم لقطات مختلفة فعلًا، فراجعهم كويس.",
             "off": "مش هيدوّر على مكرر خالص."}, value="same")
        self.q_blur = ui.Choice(
            "الصور المهزوزة",
            [("low", "الواضح اهتزازها بس"), ("mid", "متوسط"), ("high", "أي صورة مش حادة"), ("off", "ما تدوّرش")],
            {"low": "الصور المهزوزة بشكل واضح بس. أقل عدد، وقليل لما يطلّع صورة كويسة بالغلط.",
             "mid": "الإعداد المجرَّب: بيمسك المهزوز والمموّه. ممكن يطلّع كام صورة كويسة، فراجعهم.",
             "high": "أي صورة مش حادة. هيطلّع صور كتير، منهم صور كويسة خلفيتها مموّهة.",
             "off": "مش هيدوّر على مهزوز خالص."}, value="mid")
        self.q_short = ui.Choice(
            "الفيديوهات القصيرة جدًا",
            [("on", "طلّعها"), ("off", "ما تدوّرش")],
            {"on": "أي فيديو مدته أقل من المدة اللي تحت (غالبًا ضغطة غلط على الزرار).",
             "off": "مش هيدوّر على فيديوهات قصيرة."},
            extra=ui.sub("الفيديو يتحسب قصير لو مدته", self.short, "ثانية أو أقل"), extra_for=("on",))
        self.q_dark = ui.Choice(
            "الصور المظلمة والمحروقة والفاضية",
            [("on", "طلّعها"), ("off", "ما تدوّرش")],
            {"on": "الصور السودا تقريبًا، أو البيضا المحروقة، أو اللي لون واحد (صورة جيب أو إيد على العدسة).",
             "off": "مش هيدوّر عليها."})
        self.q_misc = ui.Choice(
            "الملفات التالفة والصغيرة وأي حاجة غريبة",
            [("on", "طلّعها"), ("off", "ما تدوّرش")],
            {"on": "ملفات مش بتتفتح، ملفات فاضية، صور أصغر من 400 بكسل، وملفات مش صور ولا فيديو.",
             "off": "مش هيدوّر عليها."})
        self.q_bursts = ui.Choice(
            "اللقطات الكتير لنفس المشهد",
            [("on", "اقترح أحسن واحدة"), ("off", "ما تدوّرش")],
            {"on": "لما تصوّر نفس اللقطة كذا مرة ورا بعض (ثواني بين الصورة والتانية وشكلهم قريب)، هيجمعهم في مجموعة "
                   "ويقترح الأوضح، والباقي يتعلّم للمراجعة. ده اقتراح: هتشوفهم كلهم وتقدر تختار واحدة تانية. "
                   "هو بيحكم بالوضوح وعدد الوشوش الباينة، ومش بيعرف العيون مفتوحة ولا لأ.",
             "off": "مش هيدوّر عليها."})
        self.choices = (self.q_scope, self.q_dupes, self.q_bursts, self.q_blur, self.q_short, self.q_dark, self.q_misc)
        for q in self.choices[1:]:
            q.changed.connect(self.rejudge)
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 8, 0)
        body_lay.setSpacing(10)
        self.q_scope.hide()
        for q in self.choices:
            body_lay.addWidget(q)
        body_lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("bare")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        self.b_analyze = ui.kind(QPushButton("اجرد واعرض النتيجة"), "primary")
        self.b_analyze.setToolTip("بيفحص ويقترح بس. مفيش أي ملف بيتنقل في الخطوة دي.")
        self.b_analyze.clicked.connect(self.to_result)
        b_back1 = ui.kind(QPushButton("رجوع"), "back")
        b_back1.clicked.connect(lambda: self.go(0))
        nav2 = QHBoxLayout()
        nav2.setSpacing(20)
        nav2.addStretch(1)
        nav2.addWidget(self.b_analyze)
        nav2.addWidget(b_back1)
        nav2.addStretch(1)
        step2 = QWidget()
        step2.setObjectName("plain")
        lay2 = QVBoxLayout(step2)
        lay2.setContentsMargins(0, 6, 0, 0)
        lay2.setSpacing(10)
        lay2.addWidget(scroll, 1)
        lay2.addLayout(nav2)
        self.flow.addWidget(step2)

        # loading screen
        self.load_text = ui.label("", "big")
        self.load_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        load_hint = ui.label("أول مرة على فولدر جديد بتاخد وقت. بعدها النتيجة بتتحفظ وأي تغيير في الأسئلة بيبقى فوري.")
        load_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(460)
        self.b_cancel = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        loading = QWidget()
        loading.setObjectName("plain")
        lay_l = QVBoxLayout(loading)
        lay_l.addStretch(2)
        lay_l.addWidget(self.load_text)
        lay_l.addSpacing(10)
        lay_l.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        lay_l.addSpacing(6)
        lay_l.addWidget(load_hint)
        lay_l.addWidget(self.b_cancel, 0, Qt.AlignmentFlag.AlignHCenter)
        lay_l.addStretch(3)
        self.flow.addWidget(loading)

        # step 3: the result
        split = QSplitter()
        self.cats = QListWidget()
        self.cats.currentRowChanged.connect(self.show_category)
        self.pages = QStackedWidget()
        # no "cut" here: these files are waiting for the review move decided on this page
        self.flat = ui.PhotoGrid(path_of=self.flat_path, allow_cut=False)
        self.flat.itemChanged.connect(self.flat_changed)
        self.flat.files_removed.connect(self.drop_missing)
        self.pages.addWidget(self.flat)
        self.dupe_scroll = QScrollArea()
        self.dupe_scroll.setWidgetResizable(True)
        self.pages.addWidget(self.dupe_scroll)
        split.addWidget(self.cats)
        split.addWidget(self.pages)
        split.setStretchFactor(1, 1)
        ui.remember_split(split, "split_clean", [300, 850])

        tools = QHBoxLayout()
        sizer = ui.thumb_slider(self.flat, "thumb_clean", 170, 66)
        sizer.slider.sliderReleased.connect(
            lambda: self.pages.currentWidget() is self.dupe_scroll and self.fill_dupes())
        self.sizer = sizer.slider
        self.b_all = ui.kind(QPushButton("علّم كل القسم"), "quiet")
        self.b_none = ui.kind(QPushButton("شيل العلامات"), "quiet")
        self.b_all.clicked.connect(lambda: self.set_category(True))
        self.b_none.clicked.connect(lambda: self.set_category(False))
        tools.addWidget(self.b_all)
        tools.addWidget(self.b_none)
        tools.addStretch(1)
        tools.addWidget(sizer)

        foot = QHBoxLayout()
        self.total = QLabel("")
        self.total.setObjectName("status")
        self.b_move = ui.kind(QPushButton("انقل المعلَّم لفولدر المراجعة"), "go")
        self.b_move.clicked.connect(self.move_selected)
        self.b_move.setEnabled(False)
        b_back2 = ui.kind(QPushButton("رجوع للأسئلة"), "back")
        b_back2.clicked.connect(lambda: self.go(1))
        foot.setSpacing(20)
        foot.addWidget(self.total, 1)
        foot.addStretch(1)
        foot.addWidget(self.b_move)
        foot.addWidget(b_back2)
        foot.addStretch(1)
        step3 = QWidget()
        step3.setObjectName("plain")
        lay3 = QVBoxLayout(step3)
        lay3.setContentsMargins(0, 6, 0, 0)
        lay3.setSpacing(10)
        lay3.addWidget(split, 1)
        lay3.addLayout(tools)
        lay3.addLayout(foot)
        self.flow.addWidget(step3)

        self.analyzed = None  # (folder, scope) the current shots were read with
        self.came_from = 0
        ui.tidy_spins(self)
        self.go(0)

    # --------------------------------------------------------------- steps
    PAGE_OF_STEP = (0, 1, 3)  # index in self.flow; 2 is the loading screen
    HINTS = ("", "كل سؤال مكتوب تحته اللي هيطلّعه بالظبط. مفيش حاجة بتتنقل دلوقتي.", "")
    BLUR = {"low": 20.0, "mid": 30.0, "high": 45.0, "off": 30.0}
    DUPES = {"exact": -1, "same": 12, "near": 32, "off": 12}

    def go(self, step: int):
        self.flow.setCurrentIndex(self.PAGE_OF_STEP[step])
        self.steps.set(step)
        if self.HINTS[step]:
            self.status.setText(self.HINTS[step])
        self.step_changed.emit(step)

    def to_settings(self):
        if ui.folder_or_fail(self.folder_err) is not None:
            self.go(1)

    def to_result(self):
        key = (self.folder.text().strip().strip('"'), self.q_scope.value())
        if self.shots and self.analyzed == key:
            self.rejudge()
            self.go(2)
        else:
            self.analyze()

    # ------------------------------------------------------------ plumbing
    def _refresh_setup(self):
        ready = Path(self.folder.text().strip().strip('"')).is_dir() if self.folder.text().strip() else False
        self.b_next.setEnabled(ready)

    def _scope_from_check(self, checked: bool):
        self.q_scope.seg.set("deep" if checked else "flat")

    def offer_sorted(self, folder: str):
        self._offered = folder if folder and Path(folder).is_dir() else ""
        self.b_offer.setVisible(bool(self._offered) and self._offered != self.folder.text().strip())

    def use_offered(self):
        if self._offered:
            self.use_folder(self._offered)

    def use_folder(self, folder: str):
        self.folder.setText(str(Path(folder)))
        self.reset()
        self.go(0)
        self._refresh_setup()
        self.offer_sorted(self._offered)

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))
            self.reset()
            self._refresh_setup()

    def reset(self):
        self.shots, self.report = [], None
        self.analyzed = None
        self.suggested, self.choice, self.best_override = {}, {}, {}
        self.cats.clear()
        self.flat.clear()
        self.dupe_scroll.setWidget(QWidget())
        self.total.setText("")
        self.b_move.setEnabled(False)

    def options(self) -> clean.Options:
        return clean.Options(
            blur_max=self.BLUR[self.q_blur.value()], dupe_distance=self.DUPES[self.q_dupes.value()],
            short_seconds=self.short.value(),
            want_dupes=self.q_dupes.value() != "off", want_blurry=self.q_blur.value() != "off",
            want_short=self.q_short.value() == "on", want_dark=self.q_dark.value() == "on",
            want_misc=self.q_misc.value() == "on", want_bursts=self.q_bursts.value() == "on")

    def run_task(self, fn, on_done):
        self.task = self.Task(fn)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(lambda r: (self.set_busy(False), on_done(r)))
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def set_busy(self, busy: bool):
        for w in (self.b_analyze, self.b_next, self.b_undo, self.folder, self.b_pick, self.b_offer, self.b_all, self.b_none):
            w.setEnabled(not busy)
        self.b_move.setEnabled(not busy and bool(self.selected()))
        self.b_cancel.setVisible(busy)
        if busy:
            self.came_from = self.flow.currentIndex()
            self.flow.setCurrentIndex(2)
            self.status.setText("")
        elif self.flow.currentIndex() == 2:
            self.flow.setCurrentIndex(self.came_from)
        if not busy:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)
            self._refresh_setup()

    def on_progress(self, text: str, done: int, total: int):
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.load_text.setText(f"{STEP_TEXT.get(text, text)}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.status.setText("العملية ما كملتش. " + ui.explain(tb))
        ui.show_failure(self, tb)

    # ------------------------------------------------------------ analysis
    def analyze(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        recursive = self.q_scope.value() == "deep"
        key = (self.folder.text().strip().strip('"'), self.q_scope.value())
        self.reset()

        def work(progress, cancelled):
            return clean.inspect(root, recursive=recursive, progress=progress, cancelled=cancelled), cancelled()

        def finished(result):
            shots, was_cancelled = result
            if was_cancelled:
                self.status.setText("اتوقف. اللي اتفحص محفوظ، اضغط جرد تاني للتكملة.")
                return
            if not shots:
                self.go(0)
                self.status.setText("")
                self.folder_err.fail("الفولدر ده مفيش فيه صور ولا فيديوهات"
                                     + ("." if recursive else ". لو الصور جوه فولدرات فرعية اختار «الفولدر وكل اللي جواه» في الخطوة الجاية."))
                return
            self.root, self.shots, self.analyzed = root, shots, key
            self.rejudge()
            self.worked.emit(str(root))
            self.go(2)

        self.run_task(work, finished)

    def rejudge(self):
        if not self.shots:
            return
        keep_row = max(self.cats.currentRow(), 0)
        self.report = clean.judge(self.shots, self.options(), self.known_faces())
        by_id = {id(s): s for s in self.shots}
        for g in self.report.dupes + self.report.bursts:  # re-apply "keep this one instead"
            for s in g.shots:
                want = self.best_override.get(id(s))
                if want in {id(x) for x in g.shots}:
                    g.best = by_id[want]
                    g.why = "اختيارك"
                    break
        self.suggested = self.report.suggested()
        self._filling = True
        self.cats.clear()
        rep = self.report
        counts = {clean.DUPES: f"{len(rep.dupes)} مجموعة، {sum(len(g.shots) - 1 for g in rep.dupes)} نسخة زيادة",
                  clean.BURSTS: f"{len(rep.bursts)} مجموعة، {sum(len(g.shots) - 1 for g in rep.bursts)} لقطة زيادة",
                  clean.BLURRY: str(len(rep.blurry)), clean.DARK: str(len(rep.dark)),
                  clean.SHORT: str(len(rep.short)), clean.MISC: str(len(rep.misc))}
        for key, title in CATEGORIES:
            item = QListWidgetItem(f"{title}  —  {counts[key]}")
            item.setData(SHOT, key)
            self.cats.addItem(item)
        self._filling = False
        self.by_id = by_id
        self.cats.setCurrentRow(keep_row)  # fills the right-hand side
        if self.flow.currentIndex() != 1:
            self.status.setText(
                f"الجرد خلص: {len(self.shots)} صورة/فيديو اتفحصوا. راجع كل قسم؛ اللي عليه علامة هيتنقل لفولدر "
                f"المراجعة لما تضغط الزرار. دبل كليك على أي صورة يفتحها بالحجم الكامل. مفيش حاجة اتنقلت لسه.")
        self.update_total()

    # ----------------------------------------------------------- selection
    def is_on(self, shot: clean.Shot) -> bool:
        return self.choice.get(id(shot), id(shot) in self.suggested)

    def selected(self) -> list[clean.Shot]:
        return [s for s in self.shots if self.is_on(s)]

    def drop_missing(self):
        """Forget photos whose files were deleted from this page."""
        if not any(not s.path.exists() for s in self.shots):
            return
        self.shots = [s for s in self.shots if s.path.exists()]
        if self.shots:
            self.rejudge()
        else:
            self.report = None
            self.cats.clear()
            self.flat.clear()

    def category_of(self, shot: clean.Shot) -> str:
        return self.suggested.get(id(shot)) or self.current_key() or clean.MISC

    def current_key(self) -> str | None:
        item = self.cats.currentItem()
        return item.data(SHOT) if item else None

    def update_total(self):
        chosen = self.selected()
        files = sum(len(s.asset.members) for s in chosen)
        self.total.setText(f"المعلَّم للنقل: {len(chosen)} صورة/فيديو ({files} ملف) — {mb(sum(s.total_bytes for s in chosen))}")
        self.b_move.setEnabled(bool(chosen) and not (self.task and self.task.isRunning()))

    def shots_in(self, key: str) -> list[clean.Shot]:
        rep = self.report
        if rep is None:
            return []
        if key in (clean.DUPES, clean.BURSTS):
            groups = rep.dupes if key == clean.DUPES else rep.bursts
            return [s for g in groups for s in g.shots if s is not g.best]
        if key == clean.BLURRY:
            return list(rep.blurry)
        if key == clean.SHORT:
            return list(rep.short)
        return [s for s, _ in (rep.dark if key == clean.DARK else rep.misc)]

    def set_category(self, on: bool):
        key = self.current_key()
        if not key:
            return
        for s in self.shots_in(key):
            self.choice[id(s)] = on
        self.show_category(self.cats.currentRow())
        self.update_total()

    def known_faces(self) -> dict:
        """Faces already found by the sorting or people pages, if any. Never analyses anything here."""
        if getattr(self, "_faces_for", None) is not self.shots:
            from organizer import faces

            cache = faces.FaceCache().data
            self._faces = {}
            for s in self.shots:
                if s.asset.kind == "image":
                    try:
                        found = cache.get(faces.file_id(s.path), 0)
                    except OSError:
                        continue
                    if found != 0:
                        self._faces[s.path] = found
            self._faces_for = self.shots
        return self._faces

    def groups_shown(self) -> list:
        return self.report.bursts if self.current_key() == clean.BURSTS else self.report.dupes

    # ------------------------------------------------------------- display
    def show_category(self, row: int):
        if self._filling or self.report is None or row < 0:
            return
        key = self.cats.item(row).data(SHOT)
        if key in (clean.DUPES, clean.BURSTS):
            self.dupe_page = 0
            self.pages.setCurrentIndex(1)
            self.fill_dupes()
        else:
            self.pages.setCurrentIndex(0)
            self.fill_flat(key)

    def describe(self, key: str, shot: clean.Shot, note: str = "") -> str:
        if key == clean.BLURRY:
            return f"{shot.path.name}\nوضوح {shot.sharp:.0f}"
        if key == clean.SHORT:
            return f"{shot.path.name}\n{shot.duration:.1f} ثانية — {mb(shot.bytes)}"
        return f"{shot.path.name}\n{note}"

    def fill_flat(self, key: str):
        rep = self.report
        if key in (clean.DARK, clean.MISC):
            rows = rep.dark if key == clean.DARK else rep.misc
        else:
            rows = [(s, "") for s in (rep.blurry if key == clean.BLURRY else rep.short)]
        self._filling = True
        self.flat.clear()
        video_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        file_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        for shot, note in rows[:MAX_FLAT]:
            icon = video_icon if shot.asset.kind == "video" else file_icon
            t = faces.thumb_path(shot.path) if shot.bytes else None
            if t is not None and t.exists():
                icon = QIcon(QPixmap(str(t)))
            item = QListWidgetItem(icon, self.describe(key, shot, note))
            item.setData(SHOT, id(shot))
            item.setToolTip(f"{shot.path}\nعلامة الصح = هيتنقل لفولدر المراجعة. دبل كليك للفتح، كليك يمين للنسخ والفتح.")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if self.is_on(shot) else Qt.CheckState.Unchecked)
            self.flat.addItem(item)
        if len(rows) > MAX_FLAT:
            self.flat.addItem(QListWidgetItem(f"… +{len(rows) - MAX_FLAT} (انقل دول الأول وبعدين اعمل جرد تاني)"))
        self._filling = False

    def flat_path(self, item: QListWidgetItem):
        shot = self.by_id.get(item.data(SHOT))
        return shot.path if shot is not None else None

    def flat_changed(self, item: QListWidgetItem):
        shot = self.by_id.get(item.data(SHOT))
        if self._filling or shot is None:
            return
        self.choice[id(shot)] = item.checkState() == Qt.CheckState.Checked
        self.update_total()

    def fill_dupes(self):
        groups = self.groups_shown()
        pages = max(1, -(-len(groups) // GROUPS_PER_PAGE))
        self.dupe_page = min(self.dupe_page, pages - 1)
        start = self.dupe_page * GROUPS_PER_PAGE
        host = QWidget()
        host.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        col = QVBoxLayout(host)
        if not groups:
            col.addWidget(QLabel("مفيش مجموعات بالإعداد الحالي."))
        for n, group in enumerate(groups[start:start + GROUPS_PER_PAGE], start + 1):
            col.addWidget(self.group_box(n, group))
        if pages > 1:
            nav = QHBoxLayout()
            prev = QPushButton("السابق")
            nxt = QPushButton("التالي")
            prev.setEnabled(self.dupe_page > 0)
            nxt.setEnabled(self.dupe_page < pages - 1)
            prev.clicked.connect(lambda: self.turn_page(-1))
            nxt.clicked.connect(lambda: self.turn_page(1))
            nav.addStretch(1)
            nav.addWidget(prev)
            nav.addWidget(QLabel(f"صفحة {self.dupe_page + 1} من {pages}"))
            nav.addWidget(nxt)
            nav.addStretch(1)
            col.addLayout(nav)
        col.addStretch(1)
        self.dupe_scroll.setWidget(host)

    def turn_page(self, step: int):
        self.dupe_page += step
        self.fill_dupes()

    def group_box(self, number: int, group: clean.DupeGroup) -> QFrame:
        box = QFrame()
        box.setObjectName("dupeGroup")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(6, 10, 6, 16)
        kind = ("لقطات ورا بعض لنفس المشهد" if group.takes else
                "متطابقة تمامًا (نفس الملف)" if group.exact else "نفس الصورة بجودة أو مقاس مختلف")
        count = f"{len(group.shots)} لقطات" if group.takes else f"{len(group.shots)} نسخ"
        head = QLabel(f"<b>مجموعة {number}</b> — {count} — {kind}<br>الأفضل: {group.why}")
        head.setWordWrap(True)
        lay.addWidget(head)
        strip = QHBoxLayout()
        strip.setDirection(QHBoxLayout.Direction.LeftToRight)
        for shot in group.shots:
            strip.addWidget(self.copy_card(group, shot))
        strip.addStretch(1)
        lay.addLayout(strip)
        return box

    def copy_card(self, group: clean.DupeGroup, shot: clean.Shot) -> QFrame:
        is_best = shot is group.best
        card = QFrame()
        card.setObjectName("copy")
        card.setProperty("best", "true" if is_best else "false")
        side = max(150, self.sizer.value() + 40)
        card.setFixedWidth(side + 24)
        lay = QVBoxLayout(card)
        thumb = Thumb(shot, side)
        lay.addWidget(thumb)
        try:
            where = shot.path.parent.relative_to(self.root).as_posix()
        except (ValueError, TypeError):
            where = str(shot.path.parent)
        sharp = f"{shot.sharp:.0f}" if shot.sharp is not None else "—"
        dated = "أيوه" if shot.asset.primary.date_source == "exif" else "لا"
        info = QLabel(f"{shot.path.name}\n{shot.width}×{shot.height} — {mb(shot.bytes)}\n"
                      f"وضوح {sharp} — تاريخ كاميرا: {dated}\n📁 {where if where != '.' else '(الفولدر نفسه)'}")
        info.setWordWrap(True)
        info.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        lay.addWidget(info)
        if is_best:
            tag = QLabel("★ الأفضل — هتفضل")
            tag.setObjectName("bestTag")
            lay.addWidget(tag)
        else:
            tick = QCheckBox("انقلها للمراجعة")
            tick.setChecked(self.is_on(shot))
            tick.toggled.connect(lambda on, s=shot: self.card_toggled(s, on))
            lay.addWidget(tick)
            keep = QPushButton("خلي دي هي اللي تفضل")
            keep.clicked.connect(lambda _=False, g=group, s=shot: self.make_best(g, s))
            lay.addWidget(keep)
        return card

    def card_toggled(self, shot: clean.Shot, on: bool):
        self.choice[id(shot)] = on
        self.update_total()

    def make_best(self, group: clean.DupeGroup, shot: clean.Shot):
        for s in group.shots:
            self.best_override[id(s)] = id(shot)
            self.choice[id(s)] = s is not shot
        bar = self.dupe_scroll.verticalScrollBar().value()
        self.rejudge()
        self.dupe_scroll.verticalScrollBar().setValue(bar)

    # ---------------------------------------------------------------- move
    def move_selected(self):
        chosen = self.selected()
        if not chosen or self.root is None:
            return
        dest = self.root / clean.REVIEW_DIR
        files = sum(len(s.asset.members) for s in chosen)
        ok = QMessageBox.question(
            self, "تأكيد",
            f"هيتنقل {files} ملف ({mb(sum(s.total_bytes for s in chosen))}) إلى:\n{dest}\n\n"
            f"مفيش حاجة بتتمسح. راجع الفولدر ده براحتك وامسحه بنفسك لما تتأكد، "
            f"أو اضغط تراجع يرجّع كل حاجة مكانها. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        cats = {id(s): self.category_of(s) for s in chosen}
        items = clean.review_items(chosen, cats, self.root)

        def work(progress, cancelled):
            return fileops.apply_plan(items, dest, "move",
                                      progress=lambda d, n: progress("جاري النقل…", d, n), cancelled=cancelled)

        def finished(log_path):
            self.reset()
            self.go(0)
            self.status.setText(f"تم النقل إلى {dest}. راجع الفولدر ده وامسحه بنفسك لما تتأكد. سجل العملية: {log_path.name}")

        self.run_task(work, finished)

    def undo(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        log_path = fileops.last_log(root / clean.REVIEW_DIR)
        if log_path is None:
            self.folder_err.fail("مفيش عملية نقل سابقة متسجلة في الفولدر ده عشان أتراجع عنها.")
            return
        ok = QMessageBox.question(self, "تراجع", f"هيرجع كل اللي اتنقل في العملية:\n{log_path.name}\nنكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return

        def work(progress, _cancelled):
            return fileops.undo(log_path, progress=lambda d, n: progress("جاري التراجع…", d, n))

        def finished(result):
            restored, skipped = result
            self.reset()
            self.go(0)
            self.status.setText(f"تم التراجع: {restored} ملف رجع مكانه، {skipped} اتساب زي ما هو.")

        self.run_task(work, finished)

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

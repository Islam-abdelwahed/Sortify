"""The "stock-take" tab: review what the folder could do without.

Analyze -> look at each category -> tick / untick -> move the ticked files to
a review folder inside the scanned folder. Nothing is deleted, and the move
can be undone.
"""
from __future__ import annotations

import lang
from lang import T

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSplitter, QStackedWidget, QStyle,
    QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import apply as fileops
from organizer import clean, faces

MAX_FLAT = 20000
SHOT = Qt.ItemDataRole.UserRole

CATEGORIES = [
    (clean.DUPES, T("صور مكررة")),
    (clean.BURSTS, T("لقطات كتير لنفس المشهد")),
    (clean.BLURRY, T("مهزوزة / مش واضحة")),
    (clean.DARK, T("مظلمة أو فاضية")),
    (clean.SHORT, T("فيديوهات قصيرة جدًا")),
    (clean.MISC, T("ملفات تانية (تالف، صغير، مش صورة)")),
]
STEP_TEXT = {"scan": T("قراءة الملفات…"), "measure": T("فحص الصور والفيديوهات…")}


def mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 104858 else f"{n / 1024:.0f} KB"


class CleanTab(QWidget):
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
        self.by_id: dict[int, clean.Shot] = {}
        self.shown: dict[int, tuple] = {}  # id(shot) -> (section, note, group, group number) of what the grid holds
        self._filling = False

        outer = ui.page_layout(self)
        self.head = ui.header(
            T("جرد وتنضيف"),
            T("بيطلّع المكرر والمهزوز والفيديوهات القصيرة وأي عبث، على 3 خطوات. "
            "مفيش حاجة بتتمسح: اللي تعلّم عليه بيتنقل لفولدر مراجعة وتقدر ترجّعه."))
        outer.addWidget(self.head)
        self.steps = ui.Steps([T("الفولدر"), T("أدوّر على إيه"), T("النتيجة")])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1: the folder
        row = QHBoxLayout()
        row.setSpacing(10)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText(T("الفولدر اللي عايز تجرده"))
        ui.browse(self.folder, self.pick)
        row.addWidget(ui.row_label(T("الفولدر"), 60))
        row.addWidget(self.folder, 1)
        row.addWidget(self.folder._browse)
        self.folder_err = ui.FieldError(self.folder)
        self.folder.returnPressed.connect(self.to_settings)
        self.b_next = ui.kind(QPushButton(T("التالي: أدوّر على إيه")), "primary")
        self.b_next.clicked.connect(self.to_settings)
        self.b_undo = ui.kind(QPushButton(T("تراجع عن آخر نقل في الفولدر ده")), "quiet")
        self.b_undo.clicked.connect(self.undo)
        self.b_sorted = ui.kind(QPushButton(T("استخدم الفولدر اللي لسه مترتّب")), "quiet")  # shown after a sort
        self.b_sorted.clicked.connect(lambda: self.folder.setText(self.sorted_folder()))
        self.folder.textChanged.connect(self.offer_sorted)
        nav1 = QHBoxLayout()
        nav1.addWidget(self.b_next)
        nav1.addWidget(self.b_sorted)
        nav1.addStretch(1)
        nav1.addWidget(self.b_undo)
        step1 = QWidget()
        step1.setObjectName("plain")
        lay1 = QVBoxLayout(step1)
        lay1.setContentsMargins(0, 6, 0, 0)
        lay1.setSpacing(12)
        lay1.addWidget(ui.card(
            ui.label(T("اختار الفولدر اللي عايز تجرده. مفيش حاجة هتتنقل قبل ما تراجع النتيجة بنفسك."), "ask"),
            row, self.folder_err))
        lay1.addLayout(nav1)
        lay1.addStretch(1)
        self.flow.addWidget(step1)

        # step 2: what to look for, each a question with explicit answers
        defaults = clean.Options()
        self.short = QDoubleSpinBox()
        self.short.setRange(0.5, 60)
        self.short.setDecimals(1)
        self.short.setSingleStep(0.5)
        self.short.setValue(defaults.short_seconds)
        self.short.valueChanged.connect(self.rejudge)
        self.q_scope = ui.Choice(
            T("أفحص فين"),
            [("deep", T("الفولدر وكل اللي جواه")), ("flat", T("الفولدر نفسه بس"))],
            {"deep": T("هيتفحص الفولدر وكل الفولدرات الفرعية اللي تحته مهما كان عمقها."),
             "flat": T("هتتفحص الملفات اللي في الفولدر مباشرة بس. الفولدرات الفرعية مش هتتلمس.")})
        self.q_dupes = ui.Choice(
            T("الصور المكررة"),
            [("exact", T("المتطابقة تمامًا بس")), ("same", T("نفس الصورة")), ("near", T("والمتشابهة كمان")), ("off", T("ما تدوّرش"))],
            {"exact": T("النسخ اللي هي نفس الملف بالظبط بس. آمن جدًا، بس مش هيمسك نسخة واتساب من نفس الصورة."),
             "same": T("نفس الصورة حتى لو بجودة أو مقاس أو صيغة مختلفة (نسخة واتساب، نسخة متصغّرة). هتشوف كل النسخ جنب بعض والأفضل متعلّم."),
             "near": T("كمان اللقطات اللي شبه بعض جدًا ومتاخدة ورا بعض. هيطلّع أكتر، وبعضهم لقطات مختلفة فعلًا، فراجعهم كويس."),
             "off": T("مش هيدوّر على مكرر خالص.")}, value="same")
        self.q_blur = ui.Choice(
            T("الصور المهزوزة"),
            [("low", T("الواضح اهتزازها بس")), ("mid", T("متوسط")), ("high", T("أي صورة مش حادة")), ("off", T("ما تدوّرش"))],
            {"low": T("الصور المهزوزة بشكل واضح بس. أقل عدد، وقليل لما يطلّع صورة كويسة بالغلط."),
             "mid": T("الإعداد المجرَّب: بيمسك المهزوز والمموّه. ممكن يطلّع كام صورة كويسة، فراجعهم."),
             "high": T("أي صورة مش حادة. هيطلّع صور كتير، منهم صور كويسة خلفيتها مموّهة."),
             "off": T("مش هيدوّر على مهزوز خالص.")}, value="mid")
        self.q_short = ui.Choice(
            T("الفيديوهات القصيرة جدًا"),
            [("on", T("طلّعها")), ("off", T("ما تدوّرش"))],
            {"on": T("أي فيديو مدته أقل من المدة اللي تحت (غالبًا ضغطة غلط على الزرار)."),
             "off": T("مش هيدوّر على فيديوهات قصيرة.")},
            extra=ui.sub(T("الفيديو يتحسب قصير لو مدته"), self.short, T("ثانية أو أقل")), extra_for=("on",))
        self.q_dark = ui.Choice(
            T("الصور المظلمة والمحروقة والفاضية"),
            [("on", T("طلّعها")), ("off", T("ما تدوّرش"))],
            {"on": T("الصور السودا تقريبًا، أو البيضا المحروقة، أو اللي لون واحد (صورة جيب أو إيد على العدسة)."),
             "off": T("مش هيدوّر عليها.")})
        self.q_misc = ui.Choice(
            T("الملفات التالفة والصغيرة وأي حاجة غريبة"),
            [("on", T("طلّعها")), ("off", T("ما تدوّرش"))],
            {"on": T("ملفات مش بتتفتح، ملفات فاضية، صور أصغر من 400 بكسل، وملفات مش صور ولا فيديو."),
             "off": T("مش هيدوّر عليها.")})
        self.q_bursts = ui.Choice(
            T("اللقطات الكتير لنفس المشهد"),
            [("on", T("اقترح أحسن واحدة")), ("off", T("ما تدوّرش"))],
            {"on": T("لما تصوّر نفس اللقطة كذا مرة ورا بعض (ثواني بين الصورة والتانية وشكلهم قريب)، هيجمعهم في مجموعة "
                   "ويقترح الأوضح، والباقي يتعلّم للمراجعة. ده اقتراح: هتشوفهم كلهم وتقدر تختار واحدة تانية. "
                   "هو بيحكم بالوضوح وعدد الوشوش الباينة، ومش بيعرف العيون مفتوحة ولا لأ."),
             "off": T("مش هيدوّر عليها.")})
        self.choices = (self.q_scope, self.q_dupes, self.q_bursts, self.q_blur, self.q_short, self.q_dark, self.q_misc)
        for q in self.choices[1:]:
            q.changed.connect(self.rejudge)
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 8, 0)
        body_lay.setSpacing(10)
        for q in self.choices:
            body_lay.addWidget(q)
        body_lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("bare")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        self.b_analyze = ui.kind(QPushButton(T("اجرد واعرض النتيجة")), "primary")
        self.b_analyze.setToolTip(T("بيفحص ويقترح بس. مفيش أي ملف بيتنقل في الخطوة دي."))
        self.b_analyze.clicked.connect(self.to_result)
        nav2 = QHBoxLayout()
        nav2.addWidget(self.b_analyze)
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
        load_hint = ui.label(T("أول مرة على فولدر جديد بتاخد وقت. بعدها النتيجة بتتحفظ وأي تغيير في الأسئلة بيبقى فوري."))
        load_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(460)
        self.b_cancel = ui.kind(QPushButton(T("إيقاف")), "quiet")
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
        self.cats.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # a long name is cut short, not scrolled
        # Every section is shown in the same grid as the rest of the program. What will stay
        # says so under its picture; the right-click menu changes it. No cut here: these
        # files are waiting for the review move decided on this page.
        self.flat = ui.PhotoGrid(path_of=self.flat_path, extra=self.flat_menu, allow_cut=False)
        self.flat.files_removed.connect(self.drop_missing)
        split.addWidget(self.cats)
        split.addWidget(self.flat)
        split.setStretchFactor(1, 1)
        ui.remember_split(split, "split_clean", [300, 850])

        foot = QHBoxLayout()
        self.total = QLabel("")
        self.total.setObjectName("status")
        self.b_move = ui.kind(QPushButton(T("انقل المعلَّم لفولدر المراجعة")), "go")
        self.b_move.clicked.connect(self.move_selected)
        self.b_move.setEnabled(False)
        foot.addWidget(self.b_move)
        foot.addSpacing(10)
        foot.addWidget(self.total, 1)
        foot.addWidget(ui.thumb_slider(self.flat, "thumb_clean", 170, 66))
        step3 = QWidget()
        step3.setObjectName("plain")
        lay3 = QVBoxLayout(step3)
        lay3.setContentsMargins(0, 6, 0, 0)
        lay3.setSpacing(10)
        lay3.addWidget(split, 1)
        lay3.addLayout(foot)
        self.flow.addWidget(step3)

        self.analyzed = None  # (folder, scope) the current shots were read with
        self.came_from = 0
        ui.tidy_spins(self)
        self.go(0)

    # --------------------------------------------------------------- steps
    PAGE_OF_STEP = (0, 1, 3)  # index in self.flow; 2 is the loading screen
    HINTS = ("", T("كل سؤال مكتوب تحته اللي هيطلّعه بالظبط. مفيش حاجة بتتنقل دلوقتي."), "")
    BLUR = {"low": 20.0, "mid": 30.0, "high": 45.0, "off": 30.0}
    DUPES = {"exact": -1, "same": 12, "near": 32, "off": 12}

    def go(self, step: int):
        self.step = step
        self.flow.setCurrentIndex(self.PAGE_OF_STEP[step])
        self.steps.set(step)
        for above in (self.head, self.steps):  # the result has the whole page
            above.setVisible(step != len(self.PAGE_OF_STEP) - 1)
        if self.HINTS[step]:
            self.status.setText(self.HINTS[step])
        elif self.status.text() in self.HINTS:
            self.status.setText("")  # the step left behind had a hint, and this one has none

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
    def sorted_folder(self) -> str:
        """The output folder of the last sort, while it is still there."""
        folder = ui.load_settings().get("last_sort_dest") or ""
        return folder if folder and Path(folder).is_dir() else ""

    def offer_sorted(self, *_):
        folder = self.sorted_folder()
        self.b_sorted.setVisible(bool(folder) and Path(folder) != Path(self.folder.text().strip().strip('"') or "."))
        self.b_sorted.setToolTip(folder)

    def showEvent(self, event):
        super().showEvent(event)
        self.offer_sorted()

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, T("اختيار فولدر"), self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))
            self.reset()

    def reset(self):
        self.shots, self.report = [], None
        self.analyzed = None
        self.suggested, self.choice, self.best_override, self.shown = {}, {}, {}, {}
        self.cats.clear()
        self.flat.clear()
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
        for w in (self.b_analyze, self.b_next, self.b_undo, self.folder):
            w.setEnabled(not busy)
        self.b_move.setEnabled(not busy and bool(self.selected()))
        self.b_cancel.setVisible(busy)
        # while it works there is one thing to watch: the progress; a result never shows the steps
        self.steps.setVisible(not busy and getattr(self, "step", 0) != len(self.PAGE_OF_STEP) - 1)
        if busy:
            self.came_from = self.flow.currentIndex()
            self.flow.setCurrentIndex(2)
            self.status.setText("")
        elif self.flow.currentIndex() == 2:
            self.flow.setCurrentIndex(self.came_from)
        if not busy:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)

    def on_progress(self, text: str, done: int, total: int):
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.load_text.setText(f"{STEP_TEXT.get(text, text)}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.status.setText(T("العملية ما كملتش. ") + ui.explain(tb))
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
                self.status.setText(T("اتوقف. اللي اتفحص محفوظ، اضغط جرد تاني للتكملة."))
                return
            if not shots:
                self.go(0)
                self.status.setText("")
                self.folder_err.fail(T("الفولدر ده مفيش فيه صور ولا فيديوهات")
                                     + ("." if recursive else T(". لو الصور جوه فولدرات فرعية اختار «الفولدر وكل اللي جواه» في الخطوة الجاية.")))
                return
            self.root, self.shots, self.analyzed = root, shots, key
            self.rejudge()
            self.go(2)

        self.run_task(work, finished)

    def drop_missing(self):
        """Photos were deleted from this page: they leave the stock-take too."""
        self.shots = [s for s in self.shots if s.path.exists()]
        if self.shots:
            self.rejudge()
        else:
            self.report = None
            self.cats.clear()
            self.flat.clear()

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
                    g.why = T("اختيارك")
                    break
        self.suggested = self.report.suggested()
        self._filling = True
        self.cats.clear()
        rep = self.report
        counts = {clean.DUPES: T("{0} مجموعة، {1} نسخة زيادة").format(len(rep.dupes), sum(len(g.shots) - 1 for g in rep.dupes)),
                  clean.BURSTS: T("{0} مجموعة، {1} لقطة زيادة").format(len(rep.bursts), sum(len(g.shots) - 1 for g in rep.bursts)),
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
                T("الجرد خلص: {0} صورة/فيديو اتفحصوا. راجع كل قسم؛ اللي مكتوب تحته «هتفضل» مش هيتنقل، والباقي هيتنقل لفولدر المراجعة لما تضغط الزرار. كليك يمين على أي صورة عشان تغيّر. مفيش حاجة اتنقلت لسه.").format(len(self.shots)))
        self.update_total()

    # ----------------------------------------------------------- selection
    def is_on(self, shot: clean.Shot) -> bool:
        return self.choice.get(id(shot), id(shot) in self.suggested)

    def selected(self) -> list[clean.Shot]:
        return [s for s in self.shots if self.is_on(s)]

    def category_of(self, shot: clean.Shot) -> str:
        return self.suggested.get(id(shot)) or self.current_key() or clean.MISC

    def current_key(self) -> str | None:
        item = self.cats.currentItem()
        return item.data(SHOT) if item else None

    def update_total(self):
        chosen = self.selected()
        files = sum(len(s.asset.members) for s in chosen)
        self.total.setText(T("المعلَّم للنقل: {0} صورة/فيديو ({1} ملف) — {2}").format(len(chosen), files, mb(sum(s.total_bytes for s in chosen))))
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
        self.rewrite()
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

    # ------------------------------------------------------------- display
    def show_category(self, row: int):
        if self._filling or self.report is None or row < 0:
            return
        self.fill(self.cats.item(row).data(SHOT))

    def rows_of(self, key: str) -> list:
        """(shot, note, group, group number) for every picture of a section, in the order shown.
        A group of copies is shown together, the one that stays first."""
        rep = self.report
        if key in (clean.DUPES, clean.BURSTS):
            groups = rep.bursts if key == clean.BURSTS else rep.dupes
            return [(s, "", g, n) for n, g in enumerate(groups, 1)
                    for s in [g.best] + [x for x in g.shots if x is not g.best]]
        if key in (clean.DARK, clean.MISC):
            return [(s, note, None, 0) for s, note in (rep.dark if key == clean.DARK else rep.misc)]
        return [(s, "", None, 0) for s in (rep.blurry if key == clean.BLURRY else rep.short)]

    def describe(self, key: str, shot: clean.Shot, note: str = "", group=None, number: int = 0) -> str:
        """The words under a picture: what it is, and on the last line whether it stays."""
        if group is not None:
            text = T("مجموعة {0} · {1}\n{2}×{3} — {4}").format(number, shot.path.name, shot.width, shot.height, mb(shot.bytes))
            if shot is group.best:
                # the best of its group can still be going, when another section marked it
                return text + "\n" + (T("★ الأفضل، بس هتتنقل (متعلّمة في قسم تاني)") if self.is_on(shot) else T("★ الأفضل — هتفضل"))
        elif key == clean.BLURRY:
            text = T("{0}\nوضوح {1:.0f}").format(shot.path.name, shot.sharp)
        elif key == clean.SHORT:
            text = T("{0}\n{1:.1f} ثانية — {2}").format(shot.path.name, shot.duration, mb(shot.bytes))
        else:
            text = f"{shot.path.name}\n{note}"
        return text if self.is_on(shot) else text + "\n" + T("هتفضل")

    def fill(self, key: str):
        rows = self.rows_of(key)
        self.shown = {id(shot): (key, note, group, number) for shot, note, group, number in rows}
        self._filling = True
        self.flat.clear()
        self.flat.hint = T("مفيش حاجة في القسم ده.")
        video_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        file_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        for shot, note, group, number in rows[:MAX_FLAT]:
            icon = video_icon if shot.asset.kind == "video" else file_icon
            item = QListWidgetItem(icon, self.describe(key, shot, note, group, number))
            item.setData(SHOT, id(shot))
            why = T("\nالأفضل في المجموعة: {0}").format(group.why) if group is not None else ""
            item.setToolTip(T("{0}{1}\nدبل كليك للفتح. كليك يمين عشان تسيبها أو تنقلها.").format(shot.path, why))
            if shot.bytes:
                self.flat.add_photo(item, shot.path)  # its picture is read when it comes on screen
            else:
                self.flat.addItem(item)
        if len(rows) > MAX_FLAT:
            self.flat.addItem(QListWidgetItem(T("… +{0} (انقل دول الأول وبعدين اعمل جرد تاني)").format(len(rows) - MAX_FLAT)))
        self._filling = False

    def flat_path(self, item: QListWidgetItem):
        shot = self.by_id.get(item.data(SHOT))
        return shot.path if shot is not None else None

    def rewrite(self):
        """Say again under each picture whether it stays, after that was changed."""
        for i in range(self.flat.count()):
            item = self.flat.item(i)
            shot = self.by_id.get(item.data(SHOT))
            if shot is not None and id(shot) in self.shown:
                key, note, group, number = self.shown[id(shot)]
                item.setText(self.describe(key, shot, note, group, number))

    def mark(self, shots: list, on: bool):
        for s in shots:
            self.choice[id(s)] = on
        self.rewrite()
        self.update_total()

    def flat_menu(self, menu, item) -> dict:
        """This page's entries in the photo menu: what stays and what goes to review."""
        picked = [self.by_id.get(i.data(SHOT)) for i in self.flat.selectedItems()]
        group_of = lambda s: self.shown.get(id(s), (None, "", None, 0))[2]
        can = [s for s in picked if s is not None]
        own = {}
        if any(self.is_on(s) for s in can):
            own[menu.addAction(T("سيبها، ما تتنقلش"))] = lambda: self.mark(can, False)
        if any(not self.is_on(s) for s in can):
            own[menu.addAction(T("انقلها للمراجعة"))] = lambda: self.mark(can, True)
        if len(can) == 1 and len(picked) == 1 and group_of(can[0]) is not None and can[0] is not group_of(can[0]).best:
            own[menu.addAction(T("خلي دي هي اللي تفضل"))] = lambda: self.make_best(group_of(can[0]), can[0])
        if self.current_key():
            menu.addSeparator()
            own[menu.addAction(T("علّم كل القسم"))] = lambda: self.set_category(True)
            own[menu.addAction(T("شيل العلامات"))] = lambda: self.set_category(False)
            menu.addSeparator()
        return own

    def make_best(self, group: clean.DupeGroup, shot: clean.Shot):
        for s in group.shots:
            self.best_override[id(s)] = id(shot)
            self.choice[id(s)] = s is not shot
        at = self.flat.verticalScrollBar().value()
        self.rejudge()
        QTimer.singleShot(60, lambda: self.flat.verticalScrollBar().setValue(at))  # the grid is laid out in steps

    # ---------------------------------------------------------------- move
    def move_selected(self):
        chosen = self.selected()
        if not chosen or self.root is None:
            return
        dest = self.root / clean.REVIEW_DIR
        files = sum(len(s.asset.members) for s in chosen)
        ok = QMessageBox.question(
            self, T("تأكيد"),
            T("هيتنقل {0} ملف ({1}) إلى:\n{2}\n\nمفيش حاجة بتتمسح. راجع الفولدر ده براحتك وامسحه بنفسك لما تتأكد، أو اضغط تراجع يرجّع كل حاجة مكانها. نكمل؟").format(files, mb(sum(s.total_bytes for s in chosen)), dest))
        if ok != QMessageBox.StandardButton.Yes:
            return
        cats = {id(s): self.category_of(s) for s in chosen}
        items = clean.review_items(chosen, cats, self.root)

        def work(progress, cancelled):
            return fileops.apply_plan(items, dest, "move",
                                      progress=lambda d, n: progress(T("جاري النقل…"), d, n), cancelled=cancelled)

        def finished(log_path):
            self.reset()
            self.go(0)
            self.status.setText(T("تم النقل إلى {0}. راجع الفولدر ده وامسحه بنفسك لما تتأكد. سجل العملية: {1}").format(dest, log_path.name))

        self.run_task(work, finished)

    def undo(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        log_path = fileops.last_log(root / clean.REVIEW_DIR)
        if log_path is None:
            self.folder_err.fail(T("مفيش عملية نقل سابقة متسجلة في الفولدر ده عشان أتراجع عنها."))
            return
        ok = QMessageBox.question(self, T("تراجع"), T("هيرجع كل اللي اتنقل في العملية:\n{0}\nنكمل؟").format(log_path.name))
        if ok != QMessageBox.StandardButton.Yes:
            return

        def work(progress, _cancelled):
            return fileops.undo(log_path, progress=lambda d, n: progress(T("جاري التراجع…"), d, n))

        def finished(result):
            restored, skipped = result
            self.reset()
            self.go(0)
            self.status.setText(T("تم التراجع: {0} ملف رجع مكانه، {1} اتساب زي ما هو.").format(restored, skipped))

        self.run_task(work, finished)

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

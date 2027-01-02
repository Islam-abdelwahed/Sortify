"""The "stock-take" tab: review what the folder could do without.

Analyze -> look at each section -> select -> move that section's photos to a
review folder inside the scanned folder. The main button has two ways of
reading the selection: the selected photos go, or the selected photos stay and
the rest of the section goes. Nothing is deleted, and a move can be undone.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt, QTimer
from PySide6.QtWidgets import (
    QDoubleSpinBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSplitter, QStyle,
)

from lang import T
import ui
from pages.steps_page import StepsPage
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
REMOVE, RESCUE = "remove", "rescue"  # what the selection means to the main button
STEP_TEXT = {"scan": T("قراءة الملفات…"), "measure": T("فحص الصور والفيديوهات…")}


def mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 104858 else f"{n / 1024:.0f} KB"


def faces_known(shots: list) -> dict:
    """path -> faces, for the shots whose faces the sorting or people pages already found."""
    from organizer import faces

    cache = faces.FaceCache().data
    out = {}
    for s in shots:
        if s.asset.kind == "image":
            try:
                found = cache.get(faces.file_id(s.path), 0)
            except OSError:
                continue
            if found != 0:
                out[s.path] = found
    return out


class CleanPage(StepsPage):
    """Stock-take and clean: the folder, what to look for, then what was found to review."""

    judged = None  # clean.Memo of the stock-take in view: what comparing its photos worked out

    def __init__(self):
        super().__init__(
            T("جرد وتنضيف"),
            T("بيطلّع المكرر والمهزوز والفيديوهات القصيرة وأي عبث، على 3 خطوات. "
            "مفيش حاجة بتتمسح: الصور بتتنقل لفولدر مراجعة وتقدر ترجّعها."),
            [T("الفولدر"), T("أدوّر على إيه"), T("النتيجة")],
            loading_hint=T("أول مرة على فولدر جديد بتاخد وقت. بعدها النتيجة بتتحفظ وأي تغيير في الأسئلة بيبقى فوري."))
        self.root: Path | None = None
        self.shots: list[clean.Shot] = []
        self.report: clean.Report | None = None
        self.choice: dict[tuple[str, int], bool] = {}  # (section, id(shot)) -> it goes: what the user selected, kept
        self.best_override: dict[int, int] = {}  # id(any shot of a group) -> id(best shot)
        self.by_id: dict[int, clean.Shot] = {}
        self.shown: dict[int, tuple] = {}  # id(shot) -> (section, note, group, group number) of what the grid holds
        self._filling = False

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
        nav1 = ui.bottom_row(self.b_next, self.b_sorted, end=[self.b_undo])
        step1, lay1 = self.new_step()
        lay1.addWidget(ui.card(
            ui.label(T("اختار الفولدر اللي عايز تجرده. مفيش حاجة هتتنقل قبل ما تراجع النتيجة بنفسك."), "ask"),
            row, self.folder_err))
        lay1.addLayout(nav1)
        lay1.addStretch(1)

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
        scroll, body_lay = self.new_scroll()
        for q in self.choices:
            body_lay.addWidget(q)
        body_lay.addStretch(1)
        self.b_analyze = ui.kind(QPushButton(T("اجرد واعرض النتيجة")), "primary")
        self.b_analyze.setToolTip(T("بيفحص ويقترح بس. مفيش أي ملف بيتنقل في الخطوة دي."))
        self.b_analyze.clicked.connect(self.to_result)
        nav2 = ui.bottom_row(self.b_analyze)
        step2, lay2 = self.new_step()
        lay2.addWidget(scroll, 1)
        lay2.addLayout(nav2)

        # step 3: the result
        split = QSplitter()
        self.cats = QListWidget()
        self.cats.currentRowChanged.connect(self.show_category)
        self.cats.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # a long name is cut short, not scrolled
        # Every section is shown in the same grid as the rest of the program, and selecting in
        # it is how the user decides: the main button moves the selected photos of the section
        # in view, or the ones not selected. No cut here: these files are waiting for that move.
        self.flat = ui.PhotoGrid(path_of=self.flat_path, extra=self.flat_menu, allow_cut=False, sticky=True)
        self.flat.files_removed.connect(self.drop_missing)
        self.flat.itemSelectionChanged.connect(self.selection_changed)
        split.addWidget(self.cats)
        split.addWidget(self.flat)
        split.setStretchFactor(1, 1)
        ui.remember_split(split, "split_clean", [300, 850])

        self.total = ui.label("", "status", wrap=False)
        self.b_move = ui.SplitButton([(REMOVE, T("مسح: المحدد هو اللي يتنقل للمراجعة")),
                                      (RESCUE, T("إنقاذ: المحدد يفضل، وباقي القسم يتنقل"))])
        self.b_move.clicked.connect(self.move_section)
        self.b_move.changed.connect(self.mode_changed)
        self.b_move.setEnabled(False)
        foot = ui.bottom_row(self.b_move, summary=self.total, end=[ui.thumb_slider(self.flat, "thumb_clean", 170, 66)])
        step3, lay3 = self.new_step()
        lay3.addWidget(split, 1)
        lay3.addLayout(foot)
        self.set_pages(step1, step2, step3)

        self.analyzed = None  # (folder, scope) the current shots were read with
        self.measured = (False, False, False)  # what was read of them: photos, videos, video lengths
        ui.tidy_spins(self)
        self.go(0)

    # --------------------------------------------------------------- steps
    HINTS = ("", T("كل سؤال مكتوب تحته اللي هيطلّعه بالظبط. مفيش حاجة بتتنقل دلوقتي."), "")
    BLUR = {"low": 20.0, "mid": 30.0, "high": 45.0, "off": 30.0}
    DUPES = {"exact": -1, "same": 12, "near": 32, "off": 12}

    def to_settings(self):
        if ui.folder_or_fail(self.folder_err) is not None:
            self.go(1)

    def to_result(self):
        key = (self.folder.text().strip().strip('"'), self.q_scope.value())
        if self.shots and self.analyzed == key and all(had or not want for had, want in zip(self.measured, self.needs())):
            self.rejudge()
            self.go(2)
        else:  # a new folder, or a question now asks for something that was not read
            self.analyze()

    def needs(self) -> tuple[bool, bool, bool]:
        """What the questions as they are need read from the files: (each photo opened, each
        video opened, each video's length). Opening the files is the wait of a first stock-take,
        so a question that is off costs nothing."""
        on = lambda q: q.value() == "on"
        photos = (self.q_dupes.value() in ("same", "near") or on(self.q_bursts) or self.q_blur.value() != "off"
                  or on(self.q_dark) or on(self.q_misc))
        # identical files are found by comparing the files themselves; a video is opened only to
        # see whether it is broken
        return photos, on(self.q_misc), on(self.q_short)

    # ------------------------------------------------------------ plumbing
    def sorted_folder(self) -> str:
        """The output folder of the last sort, while it is still there."""
        folder = ui.store.load_settings().get("last_sort_dest") or ""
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
        self.choice, self.best_override, self.shown = {}, {}, {}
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

    def lock(self, busy: bool):
        for w in (self.b_analyze, self.b_next, self.b_undo, self.folder):
            w.setEnabled(not busy)
        self.b_move.setEnabled(not busy and bool(self.going()))

    def progress_text(self, text: str) -> str:
        return STEP_TEXT.get(text, text)

    # ------------------------------------------------------------ analysis
    def analyze(self):
        root = ui.folder_or_fail(self.folder_err)
        if root is None:
            return
        recursive = self.q_scope.value() == "deep"
        key = (self.folder.text().strip().strip('"'), self.q_scope.value())
        needs = self.needs()
        self.reset()

        opts, memo = self.options(), clean.Memo()

        def work(progress, cancelled):
            shots = clean.inspect(root, recursive=recursive, progress=progress, cancelled=cancelled,
                                  images=needs[0], videos=needs[1], durations=needs[2])
            found = {}
            if shots and not cancelled():
                # the comparing of every photo with the others is done here, off the window's
                # thread; what it works out is kept, so judging on the window is quick
                progress(T("بيجهّز النتيجة…"), 0, 0)
                found = faces_known(shots)
                clean.judge(shots, opts, found, memo)
            return shots, cancelled(), found

        def finished(result):
            shots, was_cancelled, found = result
            self.judged, self._faces, self._faces_for = memo, found, shots
            if was_cancelled:
                self.status.setText(T("اتوقف. اللي اتفحص محفوظ، اضغط جرد تاني للتكملة."))
                return
            if not shots:
                self.go(0)
                self.status.setText("")
                self.folder_err.fail(T("الفولدر ده مفيش فيه صور ولا فيديوهات")
                                     + ("." if recursive else T(". لو الصور جوه فولدرات فرعية اختار «الفولدر وكل اللي جواه» في الخطوة الجاية.")))
                return
            self.root, self.shots, self.analyzed, self.measured = root, shots, key, needs
            self.rejudge()
            self.go(2)

        self.run_task(work, finished)

    def drop_missing(self):
        """Photos were deleted from this page: they leave the stock-take too."""
        same_faces = getattr(self, "_faces_for", None) is self.shots
        self.shots = [s for s in self.shots if s.path.exists()]
        if same_faces:
            self._faces_for = self.shots  # the faces found for them still hold: they are not looked up again
        if self.shots:
            self.rejudge()
        else:
            self.report, self.shown = None, {}
            self.cats.clear()
            self.flat.clear()
            self.update_total()

    def rejudge(self):
        if not self.shots:
            return
        keep_row = max(self.cats.currentRow(), 0)
        self.report = clean.judge(self.shots, self.options(), self.known_faces(), self.judged)
        by_id = {id(s): s for s in self.shots}
        for g in self.report.dupes + self.report.bursts:  # re-apply "keep this one instead"
            for s in g.shots:
                want = self.best_override.get(id(s))
                if want in {id(x) for x in g.shots}:
                    g.best = by_id[want]
                    g.why = T("اختيارك")
                    break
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
        if self.flow.currentWidget() is not self.pages[1]:  # the questions keep their own hint
            self.status.setText(
                T("الجرد خلص: {0} صورة/فيديو اتفحصوا. في كل قسم حدّد الصور، والزرار بينقل من القسم المفتوح بس. "
                  "من السهم اللي جنبه تختار: المحدد يتنقل، ولا المحدد يفضل والباقي يتنقل.").format(len(self.shots)))
        self.update_total()

    # ----------------------------------------------------------- selection
    def current_key(self) -> str | None:
        item = self.cats.currentItem()
        return item.data(SHOT) if item else None

    def rescuing(self) -> bool:
        return self.b_move.value() == RESCUE

    def goes(self, key: str, shot: clean.Shot) -> bool:
        """Whether *shot* leaves with its section: what the user selected, or else the program's
        suggestion, which keeps the best of each group and lets the rest go."""
        group = self.shown.get(id(shot), (key, "", None, 0))[2]
        return self.choice.get((key, id(shot)), group is None or shot is not group.best)

    def selected_ids(self) -> set:
        """The photos selected in the section in view, asked of the list once and not of every photo."""
        return {item.data(SHOT) for item in self.flat.selectedItems()}

    def going(self) -> list[clean.Shot]:
        """The photos of the section in view that the main button would move now."""
        rescue, selected = self.rescuing(), self.selected_ids()
        return [self.by_id[shot] for shot in self.shown if (shot in selected) != rescue]

    def select_decided(self):
        """Select, in the section in view, what stands for its decisions in the button's mode:
        the photos that go, or when rescuing the photos that stay."""
        key, rescue, model = self.current_key(), self.rescuing(), self.flat.model()
        picked, start, last = QItemSelection(), None, None
        for i in range(self.flat.count()):
            shot = self.by_id.get(self.flat.item(i).data(SHOT))
            on = shot is not None and id(shot) in self.shown and self.goes(key, shot) != rescue
            if on and start is None:
                start = i
            if not on and start is not None:
                picked.select(model.index(start, 0), model.index(last, 0))
                start = None
            last = i
        if start is not None:
            picked.select(model.index(start, 0), model.index(last, 0))
        self._filling = True
        self.flat.selectionModel().select(picked, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self._filling = False
        self.update_total()

    def selection_changed(self):
        """The user selected or cleared photos: that is their decision for this section."""
        key = self.current_key()
        if self._filling or key is None:
            return
        rescue, selected = self.rescuing(), self.selected_ids()
        for shot in self.shown:
            self.choice[(key, shot)] = (shot in selected) != rescue
        self.update_total()

    def mode_changed(self, *_):
        """The same decisions, shown the other way round: what was selected to go is now what is
        not selected, so switching the button never changes which photos leave."""
        self.select_decided()

    def suggest_again(self):
        """Forget what the user selected in this section and select the program's suggestion."""
        key = self.current_key()
        for shot in self.shown:
            self.choice.pop((key, shot), None)
        self.select_decided()

    def update_total(self):
        going, shown = self.going(), len(self.shown)
        files = sum(len(s.asset.members) for s in going)
        self.total.setText("" if not shown else T("هيتنقل من القسم ده: {0} صورة/فيديو ({1} ملف) — {2}، وهيفضل {3}").format(
            len(going), files, mb(sum(s.total_bytes for s in going)), shown - len(going)))
        self.b_move.setText(T("سيب المحدد وانقل الباقي للمراجعة") if self.rescuing() else T("انقل المحدد للمراجعة"))
        self.b_move.setEnabled(bool(going) and not (self.task and self.task.isRunning()))

    def known_faces(self) -> dict:
        """Faces already found by the sorting or people pages, if any. Never analyses anything here."""
        if getattr(self, "_faces_for", None) is not self.shots:
            self._faces, self._faces_for = faces_known(self.shots), self.shots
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
        """The words under a picture: what it is, and a star on the one the program would keep."""
        if group is not None:
            text = T("مجموعة {0} · {1}\n{2}×{3} — {4}").format(number, shot.path.name, shot.width, shot.height, mb(shot.bytes))
            if not shot.width:  # the photos were not opened: only identical files were looked for
                text = T("مجموعة {0} · {1}\n{2}").format(number, shot.path.name, mb(shot.bytes))
            return text + "\n" + T("★ الأفضل") if shot is group.best else text
        if key == clean.BLURRY:
            return T("{0}\nوضوح {1:.0f}").format(shot.path.name, shot.sharp)
        if key == clean.SHORT:
            return T("{0}\n{1:.1f} ثانية — {2}").format(shot.path.name, shot.duration, mb(shot.bytes))
        return f"{shot.path.name}\n{note}"

    def fill(self, key: str):
        rows = self.rows_of(key)
        self.shown = {id(shot): (key, note, group, number) for shot, note, group, number in rows}
        self._filling = True
        self.flat.clear()
        self.flat.hint = T("مفيش حاجة في القسم ده.")
        video_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        file_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        shown = rows[:MAX_FLAT]
        for n, (shot, note, group, number) in enumerate(shown):
            icon = video_icon if shot.asset.kind == "video" else file_icon
            item = QListWidgetItem(icon, self.describe(key, shot, note, group, number))
            item.setData(SHOT, id(shot))
            why = T("\nالأفضل في المجموعة: {0}").format(group.why) if group is not None else ""
            item.setToolTip(T("{0}{1}\nدبل كليك للفتح.").format(shot.path, why))
            if shot.bytes:
                self.flat.add_photo(item, shot.path)  # its picture is read when it comes on screen
            else:
                self.flat.addItem(item)
            if group is not None and (n + 1 == len(shown) or shown[n + 1][2] is not group):
                self.flat.end_row()  # each group of copies has a row of its own
        self.flat.pad_rows()
        if len(rows) > MAX_FLAT:
            more = QListWidgetItem(T("… +{0} (انقل دول الأول، والباقي هيظهر بعدها)").format(len(rows) - MAX_FLAT))
            more.setFlags(Qt.ItemFlag.NoItemFlags)
            self.flat.addItem(more)
            self.shown = {id(shot): (key, note, group, number) for shot, note, group, number in shown}
        self._filling = False
        self.select_decided()  # the program's suggestion, or what the user selected here before

    def flat_path(self, item: QListWidgetItem):
        shot = self.by_id.get(item.data(SHOT))
        return shot.path if shot is not None else None

    def flat_menu(self, menu, item) -> dict:
        """This page's entries in the photo menu. What goes is decided by selecting, so there is
        only the star to move and the way back to the program's suggestion."""
        shot = self.by_id.get(item.data(SHOT)) if item is not None else None
        group = self.shown.get(id(shot), (None, "", None, 0))[2] if shot is not None else None
        own = {}
        if group is not None and shot is not group.best:
            own[menu.addAction(T("خلي دي هي الأفضل في مجموعتها"))] = lambda: self.make_best(group, shot)
        if self.current_key() and self.shown:
            own[menu.addAction(T("رجّع اقتراح البرنامج في القسم ده"))] = self.suggest_again
        return own

    def make_best(self, group: clean.DupeGroup, shot: clean.Shot):
        key = self.current_key()
        was = group.best
        for s in group.shots:
            self.best_override[id(s)] = id(shot)
        # the new best takes the old one's place in what was decided; the rest of the group is as it was
        self.choice[(key, id(shot))], self.choice[(key, id(was))] = self.goes(key, was), self.goes(key, shot)
        at = self.flat.verticalScrollBar().value()
        self.rejudge()
        QTimer.singleShot(60, lambda: self.flat.verticalScrollBar().setValue(at))  # the grid is laid out in steps

    # ---------------------------------------------------------------- move
    def move_section(self):
        """Move what the selection says, from the section in view only, to the review folder."""
        key, chosen = self.current_key(), self.going()
        if not chosen or key is None or self.root is None:
            return
        dest = self.root / clean.REVIEW_DIR
        files = sum(len(s.asset.members) for s in chosen)
        stay = len(self.shown) - len(chosen)
        ok = QMessageBox.question(
            self, T("تأكيد"),
            T("من قسم «{0}»: هيتنقل {1} ملف ({2}) إلى:\n{3}\nوهيفضل في مكانه {4}.\n\n"
              "مفيش حاجة بتتمسح. راجع الفولدر ده براحتك وامسحه بنفسك لما تتأكد، أو اضغط تراجع يرجّع كل حاجة.\nنكمل؟").format(
                dict(CATEGORIES)[key], files, mb(sum(s.total_bytes for s in chosen)), dest, stay))
        if ok != QMessageBox.StandardButton.Yes:
            return
        items = clean.review_items(chosen, {id(s): key for s in chosen}, self.root)
        on_clash = fileops.RENAME
        same = fileops.clashes(items, dest)  # a name already in the review folder from an earlier move
        if same:
            on_clash = ui.ask_clash(self, len(same))
            if on_clash is None:
                return

        def work(progress, cancelled):
            return fileops.apply_plan(items, dest, "move",
                                      progress=lambda d, n: progress(T("جاري النقل…"), d, n), cancelled=cancelled,
                                      on_clash=on_clash)

        def finished(log_path):
            self.drop_missing()  # what moved leaves the stock-take; the other sections are as they were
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

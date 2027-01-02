"""The sort and split page: pick a folder, answer the questions, check the proposed folders
and their photos, then copy or move. Nothing is moved before the result is approved."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QFileDialog, QGridLayout, QHBoxLayout, QInputDialog,
    QLineEdit, QListWidgetItem, QMessageBox, QHeaderView, QPushButton,
    QSpinBox, QSplitter, QStyle, QTreeWidget, QTreeWidgetItem, QWidget,
)

from lang import T
import app_log
import licence
import recent
import ui
from ui.task import Task
from pages.steps_page import StepsPage
from organizer import apply as fileops
from organizer import faces, library, people, scene, vision
from organizer.decide import decide
from organizer.smart import Stopped
from organizer.plan import EVENTS, IN_EVENT, MADE, UNKNOWN_YEAR, Memo, Options, build_plan, find_events, summarize
from organizer.scan import scan

MAX_THUMBS = 20000  # rows of one folder; their pictures are only loaded when they come on screen
EVENT_KEY = Qt.ItemDataRole.UserRole + 1


class SortPage(StepsPage):
    """Sort and split: the folder, the questions, then the result to check before anything moves."""

    me_changed = Signal()  # the owner's face was set from a photo here

    def __init__(self):
        super().__init__(
            T("ترتيب وتقسيم"), T("حوّل فولدر صور ملخبط لسنين وخروجات وأشخاص، على 3 خطوات."),
            [T("الفولدر"), T("الإعدادات"), T("النتيجة")],
            loading_hint=T("أول مرة على فولدر جديد بتاخد كام دقيقة. بعدها النتيجة بتتحفظ وأي تغيير في الإعدادات بيبقى فوري."))
        self.assets = None
        self.face_data = {}
        self.scene_data = {}
        self.memo = Memo()  # what the plans of this analysis worked out from the pictures
        self.items = []
        self.plan_job = None  # the Task building a plan, while one is
        self._plan_again = False  # something changed while it ran: its plan is already out of date
        self._plan_then = []  # what to do once the new plan is on screen
        self.b_cancel.clicked.connect(lambda: self.plan_job and self.plan_job.cancel())
        self.events = []
        self.rejected: set[str] = set()
        self.event_names: dict[str, str] = {}
        self.merges: dict[str, str] = {}  # an outing's key -> the key of the outing it was merged into
        self.moved: dict[str, str] = {}  # a photo's path -> where the user dragged it: IN_EVENT + key, or a folder
        self._building = False
        self.analyzed_src = None
        self.analyzed_sub = False  # whether that reading went into the folders under it
        self.library = None  # the sorted collection in the output folder, when adding to it
        self.already: frozenset = frozenset()  # shots of this folder the library already holds
        self.analyzed_lib = None  # the output folder the two above were read from
        self.read_faces = self.read_scenes = False  # what the analysis on screen looked at
        self.places: dict[str, str] = {}  # result folder -> another place the user chose for it

        # ---- page: sort and split, as steps
        # step 1: folders
        self.src = QLineEdit()
        self.src.setPlaceholderText(T("الفولدر اللي فيه الصور الملخبطة"))
        self.dst = QLineEdit()
        self.dst.setPlaceholderText(T("بيتحدد تلقائيًا جنب فولدر الصور"))
        ui.browse(self.src, self.pick_source)
        ui.browse(self.dst, lambda: self.pick_into(self.dst))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(ui.row_label(T("فولدر الصور")), 0, 0)
        grid.addWidget(self.src, 0, 1)
        grid.addWidget(self.src._browse, 0, 2)
        self.src_err = ui.FieldError(self.src)
        self.dst_err = ui.FieldError(self.dst)
        self.chk_sub = ui.Toggle(T("وكل الفولدرات اللي تحته"))  # the same switch as the search page
        self.chk_sub.toggled.connect(lambda _on: self.save_answers())
        grid.addWidget(self.src_err, 1, 1)
        grid.addWidget(self.chk_sub, 2, 1)
        grid.addWidget(ui.row_label(T("فولدر الناتج")), 3, 0)
        grid.addWidget(self.dst, 3, 1)
        grid.addWidget(self.dst._browse, 3, 2)
        grid.addWidget(self.dst_err, 4, 1)
        self.src.returnPressed.connect(self.to_settings)
        self.dst.returnPressed.connect(self.to_settings)
        self.b_next = ui.kind(QPushButton(T("التالي: الإعدادات")), "primary")
        self.b_next.clicked.connect(self.to_settings)
        self.b_undo = ui.kind(QPushButton(T("تراجع عن آخر تنفيذ في فولدر الناتج")), "quiet")
        self.b_undo.clicked.connect(self.undo)
        nav1 = ui.bottom_row(self.b_next, end=[self.b_undo])
        step1, lay1 = self.new_step()
        lay1.addWidget(ui.card(
            ui.label(T("اختار الفولدر اللي فيه الصور. مفيش حاجة هتتنقل قبل ما تشوف النتيجة وتوافق عليها."), "ask"),
            grid))
        lay1.addLayout(nav1)
        lay1.addStretch(1)

        # step 2: settings, each one a question with explicit answers
        self.event_min = self._spin(2, 1000, Options.event_min)
        self.event_span = self._spin(0, 600, Options.event_span)
        self.event_gap = self._spin(5, 720, Options.event_gap)
        self.nature_min = self._spin(10, 100, int(Options.nature_min * 100))
        self.nature_min.setSuffix(" %")
        self.q_library = ui.Choice(
            T("فولدر الناتج فيه صور مترتبة من قبل كده"),
            [("add", T("كمّل على المكتبة")), ("fresh", T("اعتبره فولدر جديد"))],
            {"add": T("الصور الجديدة هتتوزع على نفس الفولدرات الموجودة. الصورة اللي موجودة في المكتبة أصلًا مش هتتنسخ تاني "
                    "وهتفضل في فولدر الصور، والصورة اللي من خروجة ليها فولدر هتروح فولدرها. قراءة المكتبة أول مرة بتاخد وقت."),
             "fresh": T("مش هيبص على اللي في فولدر الناتج: ممكن صور تتكرر، وكل خروجة هتتعمل فولدر جديد.")})
        self.q_events = ui.Choice(
            T("الخروجات والرحلات والمناسبات"),
            [("on", T("كل خروجة في فولدر")), ("off", T("من غير فولدرات خروجات"))],
            {"on": T("كل صور وفيديوهات الخروجة هتتلم في فولدر باسم تاريخها جوه «1 - Events»، وهتراجعهم واحدة واحدة قبل التنفيذ."),
             "off": T("مفيش فولدرات خروجات. كل الصور هتتوزع حسب اللي فيها (أشخاص، طبيعة…).")},
            extra=ui.sub(T("الخروجة هي:"), self.event_min, T("صورة أو أكتر، على مدى"), self.event_span,
                         T("دقيقة أو أكتر، ومفيش بين صورة واللي بعدها أكتر من"), self.event_gap, T("دقيقة")),
            extra_for=("on",))
        self.q_decide = ui.Choice(
            T("مين يختار الإعدادات"),
            [("me", T("أنا أختار")), ("auto", T("البرنامج يختار"))],
            {"me": T("إنت اللي بتجاوب على الأسئلة اللي تحت."),
             "auto": T("بعد التحليل البرنامج هيجاوب على الأسئلة اللي تحت من اللي لقاه في الفولدر (عدد الصور، التواريخ، "
                     "الوشوش، الأماكن)، وهيقولك اختار إيه. تقدر ترجع لـ«أنا أختار» وتغيّر أي حاجة.")})
        self.q_smart = ui.Choice(
            T("تجميع الخروجة"),
            [("off", T("بالوقت بس")), ("on", T("بالوقت والشبه"))],
            {"off": T("الخروجة هي الصور اللي اتصورت ورا بعض في نفس الوقت."),
             "on": T("بعد تجميع الوقت، البرنامج بيدوّر في الباقي على صور لنفس الناس وشبه بعض ويلمّها في خروجة، حتى لو "
                   "تاريخ التصوير مش موجود (صور واتساب والباك أب). أبطأ شوية في الفولدرات الكبيرة.")})
        self.q_place = ui.Choice(
            T("اسم فولدر الخروجة"),
            [("on", T("التاريخ والمكان")), ("off", T("التاريخ بس"))],
            {"on": T("لو صور الخروجة متسجل فيها المكان (GPS)، اسم المدينة هيتكتب جنب التاريخ، زي «2026-06-10 Alexandria». "
                   "اللي مفيهاش مكان هتتسمى بالتاريخ بس. المكان بيتعرف من قايمة مدن على الجهاز، من غير إنترنت."),
             "off": T("كل خروجة باسم تاريخها بس.")})
        self.q_received = ui.Choice(
            T("الصور اللي مش من كاميرتك"),
            [("on", T("افصلها في فولدر")), ("off", T("سيبها مع الباقي"))],
            {"on": T("أي صورة أو فيديو مش متصور بكاميرتك (محفوظ من واتساب أو النت أو تطبيق، أو مبعوتلك من تليفون تاني) "
                   "هيروح «10 - Saved and received». ده بيتعرف من بيانات الملف نفسه مش من اسمه، فما يقدرش يقول "
                   "جاية من أنهي تطبيق. اللي مبعوتلك وتاريخه جوه خروجة بيفضل في الخروجة."),
             "off": T("هتتوزع زي أي صورة تانية حسب اللي فيها.")})
        self.q_selfies = ui.Choice(
            T("صور السيلفي"),
            [("off", T("وزّعها زي باقي الصور")), ("on", T("في فولدر Selfies"))],
            {"off": T("السيلفي هيتصنف حسب اللي فيه: لوحدك يروح «Me»، مع حد يروح «Two people»، وهكذا."),
             "on": T("أي صورة متصورة بالكاميرا الأمامية هتروح «11 - Selfies»، سواء إنت لوحدك أو معاك ناس، "
                   "وبكده مش هتظهر في فولدرات الأشخاص. اللي جوه خروجة بيفضل في الخروجة. "
                   "ده بيتعرف من بيانات الصورة، وبيشتغل على الصور مش الفيديوهات.")})
        self.q_people = ui.Choice(
            T("الصور اللي فيها ناس"),
            [("on", T("قسّمها بعدد الأشخاص")), ("off", T("من غير تقسيم"))],
            {"on": T("3 فولدرات: «2 - One person» و«3 - Two people» و«4 - Group» (تلاتة أو أكتر)."),
             "off": T("صور الناس مش هتتفصل: هتروح «9 - Other» مع باقي الصور.")})
        self.q_me = ui.Choice(
            T("صورك إنت لوحدك"),
            [("on", T("في فولدر Me")), ("names", T("أنا وكل شخص سمّيته")), ("off", T("مع باقي صور الشخص الواحد"))],
            {"on": T("فولدر الشخص الواحد هيتقسم: «Me» لصورك و«Others» لصور أي حد تاني لوحده."),
             "names": T("زي اللي قبله، وكمان كل شخص سمّيته في صفحة «بحث» صوره لوحده هتروح فولدر باسمه. "
                      "اللي مش متسمّي يفضل في «Others»."),
             "off": T("صورك وصور غيرك لوحدهم هيبقوا مع بعض في «2 - One person».")})
        self.q_nature = ui.Choice(
            T("صور الطبيعة (سما، شجر، بحر…)"),
            [("on", T("في فولدر Nature")), ("off", T("سيبها مع Other"))],
            {"on": T("أي صورة من غير ناس والبرنامج متأكد إنها منظر طبيعي بالنسبة اللي تحت هتروح «7 - Nature»."),
             "off": T("صور الطبيعة مش هتتفصل: هتروح «9 - Other».")},
            extra=ui.sub(T("تتحسب طبيعة لو البرنامج متأكد بنسبة"), self.nature_min, T("أو أكتر (نسبة أعلى = صور أقل وأدق)")),
            extra_for=("on",))
        self.q_buildings = ui.Choice(
            T("صور المباني والمعالم (مسجد، برج، كوبري…)"),
            [("nature", T("مع الطبيعة")), ("own", T("في فولدر Buildings")), ("other", T("سيبها مع Other"))],
            {"nature": T("المباني بتتحسب جزء من المنظر: صورة مبنى قدام سما هتروح «7 - Nature»."),
             "own": T("الصور اللي المبنى واضح فيها هتروح فولدر لوحدها «8 - Buildings»، والطبيعة الصافية تفضل في Nature."),
             "other": T("المباني مش بتتحسب: صورة المبنى هتروح «9 - Other»، والطبيعة الصافية بس هي اللي تروح Nature.")})
        self.q_videos = ui.Choice(
            T("الفيديوهات"),
            [("on", T("في فولدر Videos")), ("off", T("وزّعها زي الصور"))],
            {"on": T("كل الفيديوهات اللي بره الخروجات هتروح «5 - Videos»."),
             "off": T("الفيديو هيتعامل زي الصورة: يتصنف حسب عدد الأشخاص اللي فيه.")})
        self.q_dates = ui.Choice(
            T("تاريخ الملف على الكمبيوتر"),
            [("keep", T("سيبه زي ما هو")), ("fix", T("خليه تاريخ التصوير"))],
            {"keep": T("تاريخ التعديل اللي ويندوز بيعرضه مش هيتغيّر. (توزيع الصور على السنين بيستعمل تاريخ التصوير "
                     "الحقيقي في الحالتين، ولو مش موجود جوه الصورة بياخده من اسم الملف لو مكتوب فيه.)"),
             "fix": T("كل ملف هيتختم بتاريخ تصويره، فلما ترتّب في ويندوز بالتاريخ يطلعوا صح حتى لو النسخ كان بوّظ التواريخ. "
                    "اللي تاريخه مش معروف مش بيتلمس. التراجع بيرجّع التاريخ القديم.")})
        self.q_mode = ui.Choice(
            T("طريقة التنفيذ"),
            [("move", T("نقل")), ("copy", T("نسخ"))],
            {"move": T("الملفات هتتنقل من فولدر الصور لفولدر الناتج. الفولدر الأصلي هيفضى، وتقدر تتراجع."),
             "copy": T("الملفات هتتنسخ. الفولدر الأصلي يفضل زي ما هو، وهتحتاج مساحة قد حجم الصور.")})
        # the questions the program can answer by itself: name in organizer.decide -> question
        self.auto_choices = {
            "events": self.q_events, "smart": self.q_smart, "place": self.q_place, "received": self.q_received,
            "selfies": self.q_selfies, "people": self.q_people, "me": self.q_me, "nature": self.q_nature,
            "buildings": self.q_buildings, "videos": self.q_videos}
        self.auto_note = ""  # what the program chose, once it has
        self.choices = (self.q_decide, self.q_library, self.q_events, self.q_smart, self.q_place, self.q_received, self.q_selfies, self.q_people, self.q_me, self.q_nature, self.q_buildings,
                        self.q_videos, self.q_dates, self.q_mode)
        for q in self.choices:
            q.changed.connect(self.settings_changed)
        self.spins = {"event_min": self.event_min, "event_span": self.event_span, "event_gap": self.event_gap,
                      "nature_min": self.nature_min}
        for sp in self.spins.values():
            sp.valueChanged.connect(lambda _value: (self.save_answers(), self.replan()))
        # the answers kept for next time. How the files are handled (copy or move) is asked afresh every time.
        self.kept_answers = {"decide": self.q_decide, "library": self.q_library, "dates": self.q_dates,
                             **self.auto_choices}
        self._answers_ready = False
        scroll, body_lay = self.new_scroll()
        for q in self.choices:
            body_lay.addWidget(q)
        body_lay.addStretch(1)
        self.b_analyze = ui.kind(QPushButton(T("حلّل واعرض النتيجة")), "primary")
        self.b_analyze.setToolTip(T("بيقرا الصور ويقترح التقسيم. مفيش أي ملف بيتنقل في الخطوة دي."))
        self.b_analyze.clicked.connect(self.to_result)
        nav2 = ui.bottom_row(self.b_analyze)
        step2, lay2 = self.new_step()
        lay2.addWidget(scroll, 1)
        lay2.addLayout(nav2)

        # step 3: result
        self.split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("الفولدر"), T("صور/فيديو"), T("ملفات"), T("هيطلع فين")])
        # several outings can be selected, to merge them; one selected row is just the folder being shown
        self.tree_count = ui.selectable(self.tree, least=2)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setStretchLastSection(False)
        self.tree.setColumnWidth(1, 90)
        self.tree.setColumnWidth(2, 70)
        self.tree.setColumnWidth(3, 230)
        self.tree.setColumnHidden(3, True)
        self.tree.currentItemChanged.connect(self.show_folder)
        self.tree.itemChanged.connect(self.event_toggled)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        # no "cut" here: these files are waiting to be sorted by the plan on screen
        self.thumbs = ui.PhotoGrid(extra=self.thumb_menu, allow_cut=False)
        self.thumbs.enable_drag()  # onto a folder of the tree, to correct where a photo goes
        self.tree.setAcceptDrops(True)
        self.tree.viewport().setAcceptDrops(True)
        self.tree.viewport().installEventFilter(self)
        self.thumbs.files_removed.connect(self.files_deleted)
        self.thumbs.setUniformItemSizes(True)
        self.tree.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.split.addWidget(self.tree)
        self.split.addWidget(self.thumbs)
        self.split.setStretchFactor(1, 1)
        ui.remember_split(self.split, "split_sort", [440, 700])
        self.q_where = ui.Choice(
            T("الناتج يطلع فين"),
            [("one", T("كله في فولدر واحد")), ("each", T("كل فولدر في مكان"))],
            {"one": T("كل الفولدرات هتطلع جوه فولدر الناتج اللي اخترته في أول خطوة."),
             "each": T("دوس «اختيار…» جنب أي سنة أو نوع أو خروجة وحدد مكانها. الفولدر بيتحط باسمه جوه المكان "
                     "ومعاه كل اللي تحته، واللي ما تختارلوش مكان يروح فولدر الناتج.")})
        self.q_where.changed.connect(self.show_places)
        # It says what it will do, move or copy, and the arrow at its side changes that: the
        # same answer as the "how" question on the settings step, kept in step with it.
        self.b_apply = ui.SplitButton([("copy", T("نسخ: الأصل يفضل في مكانه")), ("move", T("نقل: الصور تتشال من مكانها"))], "go")
        self.b_apply.arrow.setToolTip(T("نسخ ولا نقل"))
        self.b_apply.setEnabled(False)
        self.b_apply.clicked.connect(self.apply)
        self.b_apply.changed.connect(self.mode_picked)
        self.q_mode.changed.connect(self.sync_mode)
        self.q_mode.hide()  # asked once, on the button: the question keeps the answer, out of sight
        self.sync_mode()
        nav3 = ui.bottom_row(self.b_apply, end=[ui.thumb_slider(self.thumbs, "thumb_sort", 160)])
        step3, lay3 = self.new_step()
        lay3.addWidget(self.split, 1)
        lay3.addWidget(self.q_where)
        lay3.addLayout(nav3)
        self.set_pages(step1, step2, step3)

        self.restore_answers()
        self.settings_changed()
        self.go(0)
        ui.tidy_spins(self)

    # -------------------------------------------------------------- steps
    HINTS = ("", T("كل سؤال مكتوب تحته اللي هيحصل بالظبط. غيّر براحتك، مفيش حاجة بتتنقل دلوقتي."), "")

    def sync_mode(self):
        """The button on the result says what the "how" question says."""
        move = self.q_mode.value() == "move"
        self.b_apply.set("move" if move else "copy")
        self.b_apply.setText(T("انقل لفولدر الناتج") if move else T("انسخ لفولدر الناتج"))

    def mode_picked(self, key: str):
        """Move or copy was chosen from the button's arrow: the question follows. The plan is
        the same either way, so nothing is worked out again."""
        self.q_mode.seg.set(key)
        self.q_mode.refresh()
        self.save_answers()
        self.sync_mode()

    def go(self, step: int):
        self.sync_mode()
        super().go(step)

    def to_settings(self):
        if self.check_folders():
            self.refresh_library_question()
            self.go(1)

    def library_root(self) -> Path | None:
        """The output folder, when the user wants this sort added to what it already holds."""
        dst = Path(self.dst.text().strip().strip('"'))
        if self.q_library.value() == "add" and self.dst.text().strip() and library.looks_like_one(dst):
            return dst
        return None

    def refresh_library_question(self):
        dst = Path(self.dst.text().strip().strip('"'))
        there = bool(self.dst.text().strip()) and library.looks_like_one(dst)
        self.q_library.setEnabled(there)
        self.q_library.refresh(None if there else T("مش مستخدم: فولدر الناتج فاضي أو ما اترتبش فيه حاجة قبل كده، فدي أول مرة."))

    def check_folders(self) -> bool:
        """Light the wrong folder box red and say why. True when both are usable."""
        self.dst_err.clear()
        src = ui.folder_or_fail(self.src_err, T("فولدر الصور"))
        if src is None:
            self.go(0)
            return False
        if not self.dst.text().strip():
            self.dst.setText(str(src.with_name(src.name + " - sorted")))
        dst = Path(self.dst.text().strip().strip('"'))
        problem = None
        try:
            same = dst.resolve() == src.resolve()
            inside = src.resolve() in dst.resolve().parents
        except OSError:
            same = inside = False
            problem = T("المسار ده مش صالح. اتأكد من كتابته.")
        if same:
            problem = T("فولدر الناتج هو نفسه فولدر الصور. اختار فولدر تاني عشان الصور المترتبة ما تتلخبطش مع الأصل.")
        elif inside:
            problem = T("فولدر الناتج جوه فولدر الصور. اختاره بره عشان ما يتحللش مع الصور في المرة الجاية.")
        elif dst.is_file():
            problem = T("ده ملف مش فولدر. اكتب مسار فولدر (لو مش موجود البرنامج هيعمله).")
        elif not problem and not Path(dst.anchor or ".").exists():
            problem = T("الهارد {0} مش متوصل. اختار مكان تاني لفولدر الناتج.").format(dst.anchor)
        if problem:
            self.go(0)
            self.dst_err.fail(problem)
            return False
        return True

    def to_result(self):
        src = self.src.text().strip()
        want_faces, want_scene = self.needs()
        if self.assets is not None and self.analyzed_src == src and self.analyzed_sub == self.chk_sub.isChecked() \
                and self.analyzed_lib == self.library_root() \
                and (self.read_faces or not want_faces) and (self.read_scenes or not want_scene):
            self.plan_and_show()
        else:  # a new folder, or an answer now asks for something that was not looked at
            self.analyze()

    def needs(self) -> tuple[bool, bool]:
        """What the answers as they are ask the analysis to look at: (faces, scenery). Reading
        faces is the slow part of a first analysis, so it is done only for an answer that uses
        them; dates and places are always read."""
        auto = self.auto_on()
        # when the program chooses, it looks at scenery only if the model is already here: no download question
        scene = vision.ready("images") if auto else \
            self.q_nature.value() == "on" or self.q_buildings.value() == "own"
        smart = self.q_events.value() == "on" and self.q_smart.value() == "on" and licence.allows("smart")
        # scenery is judged on photos with nobody in them, so it needs the faces too
        return auto or self.q_people.value() == "on" or smart or scene, scene

    def save_answers(self):
        """Remember how the questions were answered, for the next time the program opens."""
        if not self._answers_ready:
            return
        ui.store.save_setting("sort_answers", {
            "choices": {name: q.value() for name, q in self.kept_answers.items()},
            "numbers": {name: sp.value() for name, sp in self.spins.items()},
            "src": self.src.text().strip().strip('"'), "dst": self.dst.text().strip().strip('"'),
            "sub": self.chk_sub.isChecked()})

    def restore_answers(self):
        saved = ui.store.load_settings().get("sort_answers") or {}
        for name, value in (saved.get("choices") or {}).items():
            q = self.kept_answers.get(name)
            if q is not None and value in q.seg.buttons:  # an answer that no longer exists is skipped
                q.seg.set(value)
                q.refresh()
        for name, value in (saved.get("numbers") or {}).items():
            if name in self.spins and isinstance(value, int):
                self.spins[name].setValue(value)
        for field, text in ((self.src, saved.get("src")), (self.dst, saved.get("dst"))):
            if text and not field.text() and Path(text).is_dir():
                field.setText(text)
        self.chk_sub.setChecked(bool(saved.get("sub")))
        self._answers_ready = True

    def settings_changed(self):
        """Keep answers that depend on each other honest, then re-plan."""
        self.save_answers()
        people_on = self.q_people.value() == "on"
        events_on = self.q_events.value() == "on"
        auto = self.auto_on()
        for q in self.auto_choices.values():
            q.setEnabled(not auto)
            q.refresh(T("البرنامج هيختار بعد التحليل.") if auto and not self.auto_note else None)
        if auto:
            self.apply_locks()
            self.replan()
            return
        self.auto_note = ""
        for q in (self.q_place, self.q_smart):
            q.setEnabled(events_on)
            q.refresh(None if events_on else T("مش مستخدم: مفيش فولدرات خروجات أصلًا (السؤال اللي فوق)."))
        self.q_me.setEnabled(people_on)
        self.q_me.refresh(None if people_on else T("مش مستخدم: صور الناس مش بتتقسم أصلًا (السؤال اللي فوق)."))
        if self.q_nature.value() == "off" and self.q_buildings.value() == "nature":
            self.q_buildings.refresh(T("الطبيعة نفسها رايحة Other، فالمباني هتروح «9 - Other» معاها. "
                                     "اختار «في فولدر Buildings» لو عايزها لوحدها."))
        else:
            self.q_buildings.refresh()
        self.apply_locks()
        self.replan()

    def auto_on(self) -> bool:
        return self.q_decide.value() == "auto" and licence.allows("auto")

    def apply_locks(self):
        """Questions that belong to the full version cannot be answered while it is locked."""
        # People photos are split by how many are in them in every version; saying who needs the full one.
        for q, feature in ((self.q_decide, "auto"), (self.q_smart, "smart"), (self.q_me, "faces")):
            if not licence.allows(feature):
                q.setEnabled(False)
                q.refresh(T("مش شغّال: «{0}» من مميزات النسخة الكاملة.").format(licence.FEATURES[feature]))
            elif q is self.q_decide:
                q.setEnabled(True)
                q.refresh()

    def take_folder(self, folder: str, dest: str = ""):
        """Start on another folder: what was read and decided about the last one is let go."""
        self.src.setText(folder)
        self.dst.setText(dest)
        self.assets = None
        self.items = []
        self.rejected.clear()
        self.event_names.clear()
        self.merges.clear()
        self.moved.clear()
        self.places.clear()

    def stop(self):
        super().stop()
        if self.plan_job is not None:
            self.plan_job.cancel()
            self.plan_job.wait(5000)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _spin(lo: int, hi: int, value: int) -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setValue(value)
        return sp

    def pick_into(self, edit: QLineEdit):
        folder = QFileDialog.getExistingDirectory(self, T("اختيار فولدر"), edit.text())
        if folder:
            edit.setText(str(Path(folder)))
        return folder

    def pick_source(self):
        if self.pick_into(self.src):
            p = Path(self.src.text())
            self.dst.setText(str(p.with_name(p.name + " - sorted")))
            self.assets = None
            self.items = []
            self.events = []
            self.rejected.clear()
            self.event_names.clear()
            self.merges.clear()
            self.moved.clear()
            self.tree.clear()
            self.thumbs.clear()
            self.b_apply.setEnabled(False)

    def options(self) -> Options:
        faces_ok = licence.allows("faces")
        return Options(
            event_min=self.event_min.value(),
            event_span=self.event_span.value(),
            event_gap=self.event_gap.value(),
            separate_videos=self.q_videos.value() == "on",
            split_me=faces_ok and self.q_me.value() in ("on", "names"),
            named_people=people.load_names() if faces_ok and self.q_me.value() == "names" else [],
            split_nature=self.q_nature.value() == "on",
            nature_min=self.nature_min.value() / 100,
            buildings=self.q_buildings.value(),
            rejected_events=frozenset(self.rejected),
            event_names=dict(self.event_names),
            merged_events=dict(self.merges),
            placed={Path(p): where for p, where in self.moved.items()},
            use_events=self.q_events.value() == "on",
            smart_events=self.q_smart.value() == "on" and licence.allows("smart"),
            split_people=self.q_people.value() == "on",
            library=self.library if self.library_root() is not None and self.analyzed_lib == self.library_root() else None,
            already_there=self.already if self.library_root() is not None and self.analyzed_lib == self.library_root() else frozenset(),
            split_received=self.q_received.value() == "on",
            split_selfies=self.q_selfies.value() == "on",
            name_places=self.q_place.value() == "on",
        )

    def lock(self, busy: bool):
        for w in (self.b_analyze, self.b_undo, self.b_next, self.src, self.dst, self.chk_sub):
            w.setEnabled(not busy)
        self.b_apply.setEnabled(not busy and bool(self.items) and self.plan_job is None)

    # ------------------------------------------------------------ analyze
    def ask_for_model(self) -> str | None:
        """The scenery model is not on this computer yet: "get", "skip" or None (cancel)."""
        mb = round(vision.missing_bytes("images") / 1e6)
        box = QMessageBox(self)
        box.setWindowTitle(T("موديل فهم الصور"))
        box.setText(
            T("فصل صور الطبيعة والمباني محتاج موديل بيفهم محتوى الصورة، ولسه مش متحمّل على الجهاز ده.\n\nحجمه {0} ميجا وبيتحمّل مرة واحدة بس من النت. بعد كده بيشتغل من غير نت، وصورك ما بتطلعش من جهازك في أي وقت.").format(mb))
        get = box.addButton(T("حمّله ({0} ميجا)").format(mb), QMessageBox.ButtonRole.AcceptRole)
        skip = box.addButton(T("كمّل من غير فصل الطبيعة"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(T("إلغاء"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return "get" if box.clickedButton() is get else "skip" if box.clickedButton() is skip else None

    def analyze(self):
        if not self.check_folders():
            return
        self.save_answers()  # with the two folders as they are now
        src = Path(self.src.text().strip().strip('"'))
        sub = self.chk_sub.isChecked()
        lib_root = self.library_root()
        auto = self.auto_on()
        want_faces, want_scene = self.needs()
        if want_scene and not vision.ready("images"):
            answer = self.ask_for_model()
            if answer is None:
                return
            if answer == "skip":
                self.q_nature.seg.buttons["off"].click()
                if self.q_buildings.value() == "own":
                    self.q_buildings.seg.buttons["other"].click()
                want_faces, want_scene = self.needs()

        def work(progress, cancelled):
            assets = scan(src, recursive=sub, progress=lambda d, n: progress(T("قراءة التواريخ…"), d, n))
            photos = [a.primary.path for a in assets
                      if a.kind in ("image", "video") and not a.primary.is_screenshot]
            found = {}
            if want_faces:  # no answer that uses faces: they are not read, which is most of the wait
                found = faces.detect_many(
                    photos, progress=lambda d, n: progress(T("البحث عن الأشخاص في الصور…"), d, n),
                    cancelled=cancelled)
            empty = [p for p in photos if p.suffix.lower() not in faces._scan.VIDEO_EXTS
                     and faces.count_people(found.get(p)) == 0]
            scenes = {}
            if want_scene and not cancelled():
                if not vision.ready("images"):
                    vision.download(["images"], cancelled=cancelled, progress=lambda d, n: progress(
                        T("تحميل موديل فهم الصور (ميجا)…"), d >> 20, n >> 20))
                if vision.ready("images"):
                    scenes = scene.measure_many(
                        empty, progress=lambda d, n: progress(T("البحث عن صور الطبيعة…"), d, n), cancelled=cancelled)
            lib, already = None, frozenset()
            if lib_root is not None and not cancelled():
                lib = library.load(lib_root, progress=lambda d, n: progress(T("قراءة المكتبة…"), d, n), cancelled=cancelled)
                seen = set()
                for i, a in enumerate(assets):
                    if cancelled():
                        break
                    if i % 20 == 0:
                        progress(T("بدوّر على الصور اللي في المكتبة أصلًا…"), i, len(assets))
                    if lib.has(a.primary.path):
                        seen.add(a.primary.path)
                lib.save()
                already = frozenset(seen)
            return assets, found, scenes, cancelled(), lib, already

        def finished(result):
            assets, found, scenes, was_cancelled, lib, already = result
            if was_cancelled:
                self.status.setText(T("اتوقف. اللي اتحلل محفوظ، اضغط تحليل تاني للتكملة."))
                return
            if not assets:
                self.go(0)
                self.src_err.fail(T("الفولدر ده مفيش فيه صور ولا فيديوهات.") + ("" if sub else T(
                    " البرنامج بيقرا الملفات اللي في الفولدر نفسه. لو الصور جوه فولدرات تحته، علّم على «وكل الفولدرات اللي تحته».")))
                return
            self.assets, self.face_data, self.scene_data = assets, found, scenes
            self.memo = Memo()  # another reading: nothing worked out before holds
            self.read_faces, self.read_scenes = want_faces, want_scene
            self.library, self.already, self.analyzed_lib = lib, already, lib_root
            new_folder = self.analyzed_src != self.src.text().strip()
            if new_folder:
                self.places.clear()
            if new_folder or not (self.rejected or self.event_names or self.places or self.merges or self.moved):
                # a folder analysed before comes back with what was decided about it then
                saved = recent.find(self.src.text().strip(), self.dst.text().strip().strip('"'))
                if saved:
                    self.rejected = set(saved.get("rejected") or [])
                    self.event_names = dict(saved.get("names") or {})
                    self.merges = dict(saved.get("merged") or {})
                    self.moved = dict(saved.get("moved") or {})
                    self.places = dict(saved.get("places") or {})
            self.analyzed_src, self.analyzed_sub = self.src.text().strip(), sub
            app_log.write(f"Analysed {len(assets)} shots in {src}" + (" and the folders under it" if sub else ""))
            if auto:
                self.choose_settings()
            self.plan_and_show(lambda: auto and self.auto_note and self.status.setText(self.auto_note))

        self.run_task(work, finished)

    def files_deleted(self):
        """Photos were deleted from the result: they leave the plan too."""
        self.assets = [a for a in self.assets or [] if a.primary.path.exists()]
        self.replan()

    def choose_settings(self):
        """"The program chooses": answer the questions from what the analysis found, and show the answers."""
        spins = {"event_min": self.event_min, "event_span": self.event_span, "event_gap": self.event_gap,
                 "nature_min": self.nature_min}
        result = decide(self.assets, self.face_data, self.scene_data, dict.fromkeys(self.auto_choices, "auto"),
                        {k: sp.value() for k, sp in spins.items()}, vision.ready("images"), self.library is not None)
        for widget in (*self.auto_choices.values(), *spins.values()):
            widget.blockSignals(True)
        for key, q in self.auto_choices.items():
            q.seg.set(result["choices"][key])
            q.refresh()
        for key, sp in spins.items():
            sp.setValue(result["numbers"][key])
        for widget in (*self.auto_choices.values(), *spins.values()):
            widget.blockSignals(False)
        self.auto_note = result["note"]

    def replan(self, then=None):
        """Build the plan again off the window thread, so a big folder does not freeze the window,
        and draw it when it is ready. *then()* runs once it is on screen.

        Asked again while one is being built, the one in the works is thrown away when it
        arrives and a new one is built from the settings as they are by then."""
        if self.assets is None:
            return
        if then:
            self._plan_then.append(then)
        if self.plan_job is not None:
            self._plan_again = True
            self.plan_job.cancel()  # its plan is out of date already: it stops at its next step
            return
        self._plan_again = False
        opts = self.options()
        assets, found, scenes, memo = list(self.assets), self.face_data, self.scene_data, self.memo

        def work(progress, cancelled):
            def watch(stage, done, total):
                if cancelled():
                    raise Stopped
                progress(stage, done, total)

            try:
                # the memo keeps what depends on the pictures alone: a drag, a merge or a name re-reads nothing
                events = find_events(assets, opts, found, memo, watch)
                items = build_plan(assets, found, opts, scenes, events, memo, watch)
            except Stopped:
                return None
            memo.trim()
            return events, items, opts

        self.plan_job = Task(work)
        self.plan_job.progress.connect(self.plan_progress)
        self.plan_job.done.connect(self.planned)
        self.plan_job.failed.connect(self.plan_failed)
        self.b_apply.setEnabled(False)  # the plan on screen is about to be replaced
        self.status.setText(T("التقسيم بيتحدّث…"))
        self.plan_job.start()

    def plan_and_show(self, after=None):
        """Build the plan behind the loading screen, then open the result step."""
        def shown():
            self.set_busy(False)
            self.go(2)
            if after:
                after()

        self.set_busy(True)
        self.load_text.setText(T("بيجهّز النتيجة…"))
        self.replan(shown)

    def plan_progress(self, stage: str, done: int, total: int):
        """How far the plan in the works is: on the loading screen, or in the line under the result."""
        text = {"looks": T("قراءة شكل الصور…"), "outings": T("تجميع الخروجات…"),
                "counts": T("عدّ الناس في الصور…")}.get(stage, stage)
        if self.flow.currentWidget() is self.loading:
            self.on_progress(text, done, total)
        else:
            self.status.setText(T("التقسيم بيتحدّث…") + f"  {text}  {done} / {total}")

    def plan_failed(self, tb: str):
        self.plan_job = None
        self._plan_then.clear()
        self.on_failed(tb)

    def planned(self, result):
        self.plan_job = None
        if self.assets is None:  # the folder was changed or sorted meanwhile
            self._plan_then.clear()
            return
        if self._plan_again:
            self.replan()
            return
        if result is None:  # stopped from the loading screen: back to the questions, nothing changed
            self._plan_then.clear()
            if self.flow.currentWidget() is self.loading:
                self.set_busy(False)
                self.go(1)
            return
        self.events, self.items, opts = result
        app_log.write(f"Plan: {len(self.items)} shots, {len(self.events)} outings")
        node = self.tree.currentItem()
        shown = node.data(0, Qt.ItemDataRole.UserRole) if node else None
        self.draw_plan(opts)
        self.select_folder(shown)
        todo, self._plan_then = self._plan_then, []
        for then in todo:
            then()

    def draw_plan(self, opts):
        summary = summarize(self.items)
        self._building = True
        self.tree.clear()
        self.thumbs.clear()
        nodes: dict[str, QTreeWidgetItem] = {}
        for folder, row in summary.items():
            parent = self.tree.invisibleRootItem()
            path = ""
            for part in folder.split("/"):
                path = f"{path}/{part}" if path else part
                node = nodes.get(path)
                if node is None:
                    node = QTreeWidgetItem(parent, [part, "0", "0"])
                    node.setData(0, Qt.ItemDataRole.UserRole, path)
                    nodes[path] = node
                node.setText(1, str(int(node.text(1)) + row["assets"]))
                node.setText(2, str(int(node.text(2)) + row["files"]))
                parent = node
        # Every proposed outing gets a tick box. Unticked ones stay listed
        # (greyed) so they can be switched back on.
        grey = QBrush(QColor(140, 140, 140))
        for ev in self.events:
            year = str(ev.day.year) if ev.reliable else UNKNOWN_YEAR
            group_path = f"{year}/{EVENTS}"
            if ev.accepted:
                node = nodes.get(f"{group_path}/{ev.folder}")
                if node is None:
                    continue
            else:
                year_node = nodes.get(year)
                if year_node is None:
                    year_node = QTreeWidgetItem(self.tree.invisibleRootItem(), [year, "0", "0"])
                    year_node.setData(0, Qt.ItemDataRole.UserRole, year)
                    nodes[year] = year_node
                group = nodes.get(group_path)
                if group is None:
                    group = QTreeWidgetItem(None, [EVENTS, "0", "0"])
                    year_node.insertChild(0, group)
                    group.setData(0, Qt.ItemDataRole.UserRole, group_path)
                    nodes[group_path] = group
                files = sum(len(a.members) for a in ev.assets)
                node = QTreeWidgetItem(group, [ev.folder, str(len(ev.assets)), str(files)])
                node.setData(0, Qt.ItemDataRole.UserRole, "event:" + ev.key)
                for col in range(3):
                    node.setForeground(col, grey)
                node.setToolTip(0, T("مش هتتحسب خروجة: صورها هتتوزع عادي على باقي الفولدرات."))
            node.setData(0, EVENT_KEY, ev.key)
            node.setFlags(node.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            node.setCheckState(0, Qt.CheckState.Checked if ev.accepted else Qt.CheckState.Unchecked)
        for path, node in nodes.items():
            node.setExpanded(path.count("/") == 0 or path.endswith("/" + EVENTS))
        for group_path in [p for p in nodes if p.endswith("/" + EVENTS)]:
            nodes[group_path].sortChildren(0, Qt.SortOrder.AscendingOrder)
        self.places = {key: place for key, place in self.places.items() if key in nodes}
        self._building = False
        self.show_places()
        files = sum(len(it.moves) for it in self.items)
        accepted = sum(e.accepted for e in self.events)
        self.status.setText(
            T("التحليل خلص: {0} صورة/فيديو ({1} ملف) هتتوزع على {2} فولدر، منهم {3} خروجة من {4} مقترحة. شيل علامة الصح من أي واحدة مش خروجة، وكليك يمين لتسميتها. عشان تدمج كذا خروجة في واحدة، حدّدهم بـ Ctrl وكليك يمين. مفيش حاجة اتنقلت لسه.").format(len(self.items), files, len(summary), accepted, len(self.events)) + self.library_note(opts))
        self.b_apply.setEnabled(True)
        self.remember_sort()

    def remember_sort(self):
        """Keep this analysis on the list of recent sorts, with the decisions made so far."""
        if self.assets and self.analyzed_src:
            recent.remember(self.analyzed_src, self.dst.text().strip().strip('"'), len(self.items), self.rejected,
                            self.event_names, self.places, self.merges, self.moved)

    def library_note(self, opts) -> str:
        if opts.library is None:
            return ""
        from organizer.plan import _old_outing

        joined = sum(1 for a in self.assets if a.primary.path not in opts.already_there and _old_outing(a, opts))
        return (T("\nالمكتبة فيها {0} ملف: {1} صورة/فيديو من الفولدر ده موجودين فيها أصلًا واتخطّوا (هيفضلوا في فولدر الصور)، و{2} هيكمّلوا خروجات ليها فولدر.").format(len(opts.library), len(opts.already_there), joined))

    def show_folder(self, node, _prev=None):
        self.thumbs.clear()
        if node is None:
            return
        path = node.data(0, Qt.ItemDataRole.UserRole)
        if path.startswith("event:"):  # an outing the user unticked
            ev = next((e for e in self.events if e.key == path[6:]), None)
            inside = {id(a) for a in ev.assets} if ev else set()
            chosen = [it for it in self.items if id(it.asset) in inside]
        else:
            chosen = [it for it in self.items if it.folder == path or it.folder.startswith(path + "/")]
        video_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        file_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        for it in chosen[:MAX_THUMBS]:
            p = it.asset.primary.path
            icon = video_icon if it.asset.kind == "video" else file_icon
            label = p.name if it.people < 0 else f"{p.name}  [{it.people}]"
            if it.asset.kind == "video":
                label = "▶ " + label
            entry = QListWidgetItem(icon, label)
            entry.setData(Qt.ItemDataRole.UserRole, str(p))
            entry.setToolTip(f"{p}\n{it.asset.taken}  ({it.asset.primary.date_source})\n→ {it.folder}")
            if it.asset.kind in ("image", "video"):
                self.thumbs.add_photo(entry, p)  # its picture is read when it comes on screen
            else:
                self.thumbs.addItem(entry)
        if len(chosen) > MAX_THUMBS:
            self.thumbs.addItem(QListWidgetItem(f"… +{len(chosen) - MAX_THUMBS}"))

    # ------------------------------------------------------------- events
    def event_toggled(self, node, column):
        key = node.data(0, EVENT_KEY)
        if self._building or column != 0 or not key:
            return
        if node.checkState(0) == Qt.CheckState.Checked:
            self.rejected.discard(key)
        else:
            self.rejected.add(key)
        QTimer.singleShot(0, lambda: self.replan_keeping(key))

    def replan_keeping(self, key):
        """Re-plan, then put the selection back on the same outing."""
        def back_on_it():
            stack = [self.tree.invisibleRootItem()]
            while stack:
                node = stack.pop()
                if node.data(0, EVENT_KEY) == key:
                    self.tree.setCurrentItem(node)
                    return
                stack.extend(node.child(i) for i in range(node.childCount()))

        self.replan(back_on_it)

    def tree_menu(self, pos):
        node = self.tree.itemAt(pos)
        if node is None:
            return
        key = node.data(0, EVENT_KEY)
        path = node.data(0, Qt.ItemDataRole.UserRole) or ""
        menu = ui.menu(self)
        act_name = act_reset = act_merge = act_split = act_delete = None
        by_key = {e.key: e for e in self.events}
        # the outings to merge: the selected ones that are ticked, in the order of the tree
        picked = [n.data(0, EVENT_KEY) for n in self.tree.selectedItems()]
        picked = [e.key for e in self.events if e.key in picked and e.accepted]
        if key:
            act_name = menu.addAction(T("تسمية الخروجة…"))
            act_reset = menu.addAction(T("شيل الاسم"))
            act_reset.setEnabled(key in self.event_names)
            menu.addSeparator()
            if key in picked and len(picked) > 1:
                act_merge = menu.addAction(T("ادمج الـ {0} خروجات دول في خروجة واحدة").format(len(picked)))
            if by_key[key].parts > 1:
                act_split = menu.addAction(T("فك الدمج ({0} خروجات)").format(by_key[key].parts))
            if self.plan_job is None and ui.can_delete():
                act_delete = menu.addAction(T("احذف الخروجة بالصور اللي فيها ({0})…").format(len(by_key[key].assets)))
            menu.addSeparator()
        act_all = act_none = None
        if self.events:  # from any row: tick every outing, or none
            act_all = menu.addAction(T("علّم كل الخروجات"))
            act_all.setEnabled(any(not e.accepted for e in self.events))
            act_none = menu.addAction(T("شيل العلامة من كل الخروجات"))
            act_none.setEnabled(any(e.accepted for e in self.events))
        if menu.isEmpty():
            return
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == act_name:
            text, ok = QInputDialog.getText(self, T("تسمية الخروجة"), T("الاسم (مثلًا: رحلة اسكندرية):"),
                                            text=self.event_names.get(key, ""))
            if not ok:
                return
            if text.strip():
                self.event_names[key] = text.strip()
            else:
                self.event_names.pop(key, None)
        elif chosen == act_reset:
            self.event_names.pop(key, None)
        elif chosen == act_merge:
            key = self.merge_outings(picked)
        elif chosen == act_split:
            self.split_outing(key)
        elif chosen == act_delete:
            self.delete_outing(key)
            return
        elif chosen in (act_all, act_none):
            self.tick_all_outings(chosen == act_all)
            return
        else:
            return
        self.replan_keeping(key)

    def tick_all_outings(self, on: bool):
        """Accept every outing the program proposed, or none of them."""
        self.rejected = set() if on else {e.key for e in self.events}
        self.replan()

    def merge_outings(self, keys: list[str]) -> str:
        """Make the outings with these keys (oldest first) one. Returns the key of the merged outing."""
        into, others = keys[0], keys[1:]  # the earliest stays, and the others join it
        for other in others:
            self.merges[other] = into
        for member, was in list(self.merges.items()):  # outings merged earlier into one of them follow
            if was in others:
                self.merges[member] = into
        named = [k for k in keys if k in self.event_names]
        if into not in self.event_names and len(named) == 1:  # the only name given goes to the merged outing
            self.event_names[into] = self.event_names.pop(named[0])
        return into

    def delete_outing(self, key: str):
        """Delete every photo of an outing, the way any panel deletes (asked first, to the bin the
        settings name, so it can be put back). The outing goes with its photos: what is left of
        the plan is worked out again from what was kept, with no picture read."""
        event = next((e for e in self.events if e.key == key), None)
        if event is None:
            return
        paths = [a.primary.path for a in event.assets]  # the delete takes the files that go with each photo

        def after():
            if not any(p.exists() for p in paths):  # all of it went: what was decided about it goes too
                self.event_names.pop(key, None)
                self.rejected.discard(key)
                self.merges = {member: into for member, into in self.merges.items() if key not in (member, into)}
            gone = {str(p) for p in paths if not p.exists()}
            self.moved = {p: where for p, where in self.moved.items() if p not in gone}
            self.thumbs.drop_missing()  # when the grid showed them, this already takes them out of the plan
            if any(not a.primary.path.exists() for a in self.assets or []):
                self.files_deleted()  # they were not on the grid: the plan still has to let them go

        ui.delete_files(self, paths, after)

    def split_outing(self, key: str):
        """Undo a merge: the outings come back as the program found them."""
        self.merges = {member: into for member, into in self.merges.items() if into != key}

    def show_places(self):
        """Put a place picker on every row of the result, when each folder gets its own place."""
        each = self.q_where.value() == "each"
        self.tree.setColumnHidden(3, not each)
        stack = [self.tree.invisibleRootItem()]
        while stack:
            node = stack.pop()
            stack.extend(node.child(i) for i in range(node.childCount()))
            path = node.data(0, Qt.ItemDataRole.UserRole) or ""
            if not path or path.startswith("event:") or not int(node.text(2) or 0):
                continue
            if not each:
                self.tree.removeItemWidget(node, 3)
                continue
            place = self.places.get(path)
            cell = QWidget()
            row = QHBoxLayout(cell)
            row.setContentsMargins(2, 1, 2, 1)
            row.setSpacing(4)
            pick = ui.cell_button(Path(place).name or place, ui.glyph_icon(ui.ICON_FOLDER, 14)) if place \
                else ui.cell_button(T("اختيار…"))
            pick.setToolTip(T("هيطلع في:\n{0}\n\nدوس عشان تغيّر المكان.").format(Path(place) / path.rsplit('/', 1)[-1]) if place
                            else T("هيروح فولدر الناتج. دوس عشان تختارله مكان تاني."))
            pick.clicked.connect(lambda _=False, p=path: self.pick_place(p))
            row.addWidget(pick, 1)
            if place:
                drop = ui.cell_button("✕")
                drop.setFixedWidth(26)
                drop.setToolTip(T("رجّعه لفولدر الناتج"))
                drop.clicked.connect(lambda _=False, p=path: self.pick_place(p, clear=True))
                row.addWidget(drop)
            self.tree.setItemWidget(node, 3, cell)

    def pick_place(self, path: str, clear: bool = False):
        if clear:
            self.places.pop(path, None)
        else:
            self.choose_place(path)
        self.remember_sort()
        QTimer.singleShot(0, self.show_places)  # not while the clicked button is still handling its click

    def choose_place(self, path: str):
        """Ask where one result folder should go instead of the main output folder."""
        place = QFileDialog.getExistingDirectory(
            self, T("المكان اللي هيتحط فيه فولدر «{0}»").format(path.rsplit('/', 1)[-1]), self.places.get(path, ""))
        if not place:
            return
        problem = self.place_problem(Path(place))
        if problem:
            QMessageBox.warning(self, T("المكان ده ما ينفعش"), problem)
            return
        self.places[path] = str(Path(place))

    def place_problem(self, place: Path) -> str:
        src = Path(self.src.text().strip().strip('"'))
        try:
            place, src = place.resolve(), src.resolve()
        except OSError:
            return T("ما قدرتش أوصل للمكان ده.")
        if place == src or src in place.parents:
            return (T("المكان ده جوه فولدر الصور الأصلي نفسه، فالصور هتتلخبط مع اللي لسه ما اترتبش. "
                    "اختار مكان بره الفولدر الأصلي."))
        return ""

    def thumb_menu(self, menu, entry) -> dict:
        """This page's own entries in the photo menu: who the owner is."""
        path = entry.data(Qt.ItemDataRole.UserRole) if entry else None
        refs = faces.load_me_refs()
        act_me = menu.addAction(T("ده أنا (استخدم الصورة دي كمرجع)"))
        act_me.setEnabled(bool(path))
        act_clear = menu.addAction(T("امسح المراجع اللي اخترتها ({0}) وارجع للتخمين التلقائي").format(len(refs)))
        act_clear.setEnabled(bool(refs))
        own = {act_me: lambda: self.set_me(path, refs), act_clear: lambda: self.set_me(None, refs)}
        picked = [str(p) for p in self.thumbs.paths()]
        if len(picked) > 1 and self.q_events.value() == "on" and self.plan_job is None:
            # photos the program did not see as one outing: the user says they are
            own[menu.addAction(T("اعمل من الـ {0} صور دي خروجة").format(len(picked)))] = lambda: self.make_outing(picked)
        dragged = [str(p) for p in self.thumbs.paths() if str(p) in self.moved]
        if dragged:  # photos the user dragged here: they can go back to where the program put them
            more = f" ({len(dragged)})" if len(dragged) > 1 else ""
            own[menu.addAction(T("رجّعها لمكانها الأصلي{0}").format(more))] = lambda: self.unmove_photos(dragged)
        return own

    # ------------------------------------------------- dragging photos onto a folder
    def eventFilter(self, watched, event):
        if watched is self.tree.viewport():
            kind = event.type()
            if kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
                paths = ui.dragged_photos(event.mimeData())
                target = self.drop_target(self.tree.itemAt(event.position().toPoint())) if paths else None
                if target is None:
                    event.ignore()
                else:
                    event.acceptProposedAction()
                    if kind == QEvent.Type.Drop:
                        self.move_photos(paths, target)
                return True
        return super().eventFilter(watched, event)

    def drop_target(self, node) -> str | None:
        """Where photos dropped on this row of the tree go: an outing that is ticked, or a folder
        that holds photos itself. None for a row that takes none (a year, an unticked outing)."""
        if node is None or self.plan_job is not None:
            return None
        key = node.data(0, EVENT_KEY)
        if key:
            return IN_EVENT + key if node.checkState(0) == Qt.CheckState.Checked else None
        path = node.data(0, Qt.ItemDataRole.UserRole) or ""
        return path if path and not node.childCount() else None

    def move_photos(self, paths: list, target: str):
        """Send these photos to *target* in the plan. No file moves before the user applies it."""
        known = {str(it.asset.primary.path) for it in self.items}
        chosen = [str(p) for p in paths if str(p) in known]
        if not chosen:
            return
        for p in chosen:
            self.moved[p] = target
        name = next((e.folder for e in self.events if IN_EVENT + e.key == target), target.rsplit("/", 1)[-1])
        self.replan(lambda: self.status.setText(
            T("{0} صورة راحت «{1}» في التقسيم. مفيش ملف اتنقل على الجهاز لسه. عشان ترجّعها: كليك يمين عليها ← «رجّعها لمكانها الأصلي».").format(len(chosen), re.sub(r' [(][0-9]+[)]$', '', name))))

    def make_outing(self, paths: list):
        """Make one outing of these photos. It is kept as where the photos were put, like a drag
        (Options.placed), so it is remembered with the folder's other decisions, the re-plan
        reads no picture, and "put it back where it was" takes a photo out of it again."""
        known = {str(it.asset.primary.path) for it in self.items}
        chosen = [str(p) for p in paths if str(p) in known]
        if len(chosen) < 2:
            return
        taken = {e.key for e in self.events} | {where[len(IN_EVENT):] for where in self.moved.values()
                                                if where.startswith(IN_EVENT)}
        key = base = MADE + Path(chosen[0]).name
        nth = 1
        while key in taken:  # the same first photo was made an outing before: another key, not that outing again
            nth += 1
            key = f"{base}:{nth}"
        for p in chosen:
            self.moved[p] = IN_EVENT + key
        self.replan_keeping(key)
        self._plan_then.append(lambda: self.status.setText(
            T("{0} صورة بقوا خروجة واحدة في التقسيم. مفيش ملف اتنقل على الجهاز لسه. كليك يمين على الخروجة لتسميتها، ولو عايز تفكّها: كليك يمين على صورها ← «رجّعها لمكانها الأصلي».").format(len(chosen))))

    def unmove_photos(self, paths: list):
        for p in paths:
            self.moved.pop(str(p), None)
        self.replan()

    def set_me(self, path, refs):
        """Use the face in *path* as the owner, or with no path forget the chosen faces."""
        if path:
            print_ = faces.main_print(self.face_data.get(Path(path)))
            if print_ is None:
                QMessageBox.information(self, T("ده أنا"), T("مفيش وش واضح كفاية في الصورة دي. اختار صورة تانية وشّك فيها أوضح."))
                return
            faces.save_me_refs(refs + [print_])
        else:
            faces.clear_me()
        self.me_changed.emit()
        self.replan()

    def select_folder(self, path):
        """Open the folder that was open before the plan was rebuilt. An outing's name ends in its
        count, which may have changed, so names are compared without it."""
        if not path:
            return
        same = re.sub(r" \(\d+\)$", "", path)
        stack = [self.tree.invisibleRootItem()]
        while stack:
            node = stack.pop()
            if re.sub(r" \(\d+\)$", "", node.data(0, Qt.ItemDataRole.UserRole) or "") == same:
                self.tree.setCurrentItem(node)
                return
            stack.extend(node.child(i) for i in range(node.childCount()))

    # -------------------------------------------------------------- apply
    def apply(self):
        if not self.items or not self.check_folders():
            return
        dst = self.dst.text().strip().strip('"')
        mode = self.q_mode.value()
        files = sum(len(it.moves) for it in self.items)
        verb = T("نقل") if mode == "move" else T("نسخ")
        fix_dates = self.q_dates.value() == "fix"
        places = dict(self.places) if self.q_where.value() == "each" else {}
        for place in places.values():
            if self.place_problem(Path(place)):
                QMessageBox.warning(self, T("مكان ما ينفعش"), f"{place}\n\n{self.place_problem(Path(place))}")
                return
        elsewhere = "".join(f"\n•  {key}  ←  {Path(place) / key.rsplit('/', 1)[-1]}" for key, place in places.items())
        ok = QMessageBox.question(
            self, T("تأكيد"), T("هيتم {0} {1} ملف إلى:\n{2}\n").format(verb, files, dst)
            + (T("\nما عدا الفولدرات دي، هتطلع في أماكنها اللي اخترتها:{0}\n").format(elsewhere) if places else "")
            + T("\nتقدر تتراجع بعدها من زرار التراجع. نكمل؟"))
        if ok != QMessageBox.StandardButton.Yes:
            return
        items = self.items
        on_clash = fileops.RENAME
        same = fileops.clashes(items, dst, places)  # two outings merged, a photo moved: two photos, one name
        if same:
            on_clash = ui.ask_clash(self, len(same))
            if on_clash is None:
                return

        def work(progress, cancelled):
            verb_ing = T("جاري النقل…") if mode == "move" else T("جاري النسخ…")
            return fileops.apply_plan(items, dst, mode,
                                      progress=lambda d, n: progress(verb_ing, d, n),
                                      cancelled=cancelled, places=places, fix_dates=fix_dates, on_clash=on_clash)

        def finished(log_path):
            if mode == "move":  # the folder is empty now: nothing to open again
                recent.forget(self.analyzed_src, dst)
            self.places.clear()
            self.items = []
            self.assets = None
            self.b_apply.setEnabled(False)
            self.tree.clear()
            self.thumbs.clear()
            self.go(0)
            ui.store.save_setting("last_sort_dest", dst)  # the cleaning page offers to go through it next
            self.status.setText(T("تم التنفيذ. الصور دلوقتي في فولدر الناتج. سجل العملية: {0}").format(log_path.name))

        self.run_task(work, finished)

    def undo(self):
        dst = self.dst.text().strip().strip('"')
        if not dst:
            self.go(0)
            self.dst_err.fail(T("اكتب هنا فولدر الناتج اللي عايز تتراجع عن آخر تنفيذ فيه."))
            return
        log_path = fileops.last_log(dst) if Path(dst).is_dir() else None
        if log_path is None:
            self.go(0)
            self.dst_err.fail(T("مفيش عملية سابقة متسجلة في فولدر الناتج ده عشان أتراجع عنها. "
                              "اكتب هنا الفولدر اللي الصور اترتبت فيه."))
            return
        ok = QMessageBox.question(self, T("تراجع"), T("هيتم التراجع عن العملية:\n{0}\nنكمل؟").format(log_path.name))
        if ok != QMessageBox.StandardButton.Yes:
            return

        def work(progress, _cancelled):
            return fileops.undo(log_path, progress=lambda d, n: progress(T("جاري التراجع…"), d, n))

        def finished(result):
            restored, skipped = result
            self.assets = None
            self.go(0)
            self.status.setText(T("تم التراجع: {0} ملف رجع مكانه، {1} اتساب زي ما هو.").format(restored, skipped))

        self.run_task(work, finished)

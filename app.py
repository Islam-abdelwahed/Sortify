"""Sortify - photo library organizer (GUI).

Workflow: pick a folder -> Analyze (nothing is moved) -> review the proposed
folders and thumbnails -> Apply -> Undo if you do not like the result.
"""
from __future__ import annotations

import re
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QHeaderView, QProgressBar, QPushButton, QScrollArea, QSpinBox, QSplitter, QStackedWidget, QStyle,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import ui_theme as ui
from clean_tab import CleanTab
from people_tab import PeopleTab
from search_tab import SearchTab
from settings_tab import SettingsTab
import recent
from memory_page import MemoryPage
from trash_page import TrashPage, ask_delete
from backup_tab import BackupTab
from import_tab import ImportTab
from organizer import apply as fileops
from organizer import faces, library, people, scene, vision
from organizer.decide import decide
from organizer.plan import EVENTS, UNKNOWN_YEAR, Options, build_plan, find_events, summarize
from organizer.scan import scan

MAX_THUMBS = 600
apply_theme = ui.apply_theme
EVENT_KEY = Qt.ItemDataRole.UserRole + 1


class Task(QThread):
    """Run fn(progress, cancelled) off the UI thread."""

    progress = Signal(str, int, int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.done.emit(self.fn(self.progress.emit, lambda: self._cancel))
        except Exception:
            self.failed.emit(traceback.format_exc())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sortify — منظّم الصور")
        self.resize(1320, 840)
        self.assets = None
        self.face_data = {}
        self.scene_data = {}
        self.items = []
        self.task = None
        self.events = []
        self.rejected: set[str] = set()
        self.event_names: dict[str, str] = {}
        self._building = False
        self.analyzed_src = None
        self.library = None  # the sorted collection in the output folder, when adding to it
        self.already: frozenset = frozenset()  # shots of this folder the library already holds
        self.analyzed_lib = None  # the output folder the two above were read from
        self.places: dict[str, str] = {}  # result folder -> another place the user chose for it

        root = QWidget()
        self.clean_tab = CleanTab(Task)
        self.people_tab = PeopleTab(Task)
        self.search_tab = SearchTab(Task)
        self.import_tab = ImportTab(Task)
        self.import_tab.sort_requested.connect(self.sort_folder)
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.backup_tab = BackupTab(Task)
        self.settings_tab = SettingsTab(Task)
        self.settings_tab.theme_wanted.connect(self.set_theme)
        ui.delete_handler = ask_delete
        for page in (root, self.clean_tab, self.people_tab, self.search_tab, self.import_tab, self.backup_tab,
                     MemoryPage(), TrashPage(), self.settings_tab):
            self.pages.addWidget(page)

        # ---- sidebar: navigation on top, "who am I" at the bottom
        side = QFrame()
        side.setObjectName("sidebar")
        side.setMinimumWidth(220)
        side.setMaximumWidth(420)
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(14, 24, 14, 16)
        side_lay.setSpacing(4)
        brand = QLabel("Sortify")
        brand.setObjectName("brand")
        tagline = QLabel("منظّم مكتبة الصور")
        tagline.setObjectName("muted")
        side_lay.addWidget(brand)
        side_lay.addWidget(tagline)
        side_lay.addSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for glyph, title in ((ui.ICON_SORT, "ترتيب وتقسيم"), (ui.ICON_CLEAN, "جرد وتنضيف"),
                             (ui.ICON_PEOPLE, "بحث بالأشخاص"), (ui.ICON_SEARCH, "بحث بالكلام"),
                             (ui.ICON_PHONE, "استيراد من التليفون"),
                             (ui.ICON_BACKUP, "فحص النسخة الاحتياطية"), (ui.ICON_FACES, "الأشخاص"),
                             (ui.ICON_TRASH, "المحذوفات"),
                             (ui.ICON_SETTINGS, "الإعدادات")):
            self.nav.addItem(QListWidgetItem(ui.glyph_icon(glyph), "  " + title))
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)
        side_lay.addWidget(self.nav, 1)

        self.me_face = QLabel()
        self.me_face.setObjectName("face")
        self.me_face.setFixedSize(60, 60)
        self.me_face.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.me_text = QLabel()
        self.me_text.setObjectName("muted")
        self.me_text.setWordWrap(True)
        b_me = QPushButton("حدّد وشّي من صور…")
        b_me.setToolTip("اختار من 3 إلى 5 صور ليك لوحدك ووشّك واضح فيها.\n"
                        "لو الصورة فيها أكتر من شخص، البرنامج بياخد أقرب وش للكاميرا.")
        b_me.clicked.connect(self.pick_me)
        self.b_me_clear = ui.kind(QPushButton("رجّع للتخمين التلقائي"), "quiet")
        self.b_me_clear.clicked.connect(self.clear_me)
        me_top = QHBoxLayout()
        me_top.setSpacing(14)
        me_top.addWidget(self.me_face)
        me_top.addWidget(self.me_text, 1)
        me_top.addWidget(b_me)
        me_top.addWidget(self.b_me_clear)
        self.settings_tab.add_section(1, ui.card(
            ui.label("البرنامج بيستعمل وشّك عشان يفصل صورك لوحدك عن صور باقي الناس في الترتيب."),
            me_top, title="صاحب الصور"))
        self.refresh_icons()

        shell = QSplitter()
        shell.setObjectName("shell")
        shell.addWidget(side)
        shell.addWidget(self.pages)
        shell.setStretchFactor(1, 1)
        ui.remember_split(shell, "split_shell", [264, 1056])
        self.setCentralWidget(shell)
        self.update_me_bar()

        # ---- page: sort and split, as steps
        outer = ui.page_layout(root)
        outer.addWidget(ui.header(
            "ترتيب وتقسيم", "حوّل فولدر صور ملخبط لسنين وخروجات وأشخاص، على 3 خطوات."))
        self.steps = ui.Steps(["الفولدر", "الإعدادات", "النتيجة"])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1: folders
        self.src = QLineEdit()
        self.src.setPlaceholderText("الفولدر اللي فيه الصور الملخبطة")
        self.dst = QLineEdit()
        self.dst.setPlaceholderText("بيتحدد تلقائيًا جنب فولدر الصور")
        ui.browse(self.src, self.pick_source)
        ui.browse(self.dst, lambda: self.pick_into(self.dst))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(ui.row_label("فولدر الصور"), 0, 0)
        grid.addWidget(self.src, 0, 1)
        self.src_err = ui.FieldError(self.src)
        self.dst_err = ui.FieldError(self.dst)
        grid.addWidget(self.src_err, 1, 1)
        grid.addWidget(ui.row_label("فولدر الناتج"), 2, 0)
        grid.addWidget(self.dst, 2, 1)
        grid.addWidget(self.dst_err, 3, 1)
        self.src.returnPressed.connect(self.to_settings)
        self.dst.returnPressed.connect(self.to_settings)
        self.b_next = ui.kind(QPushButton("التالي: الإعدادات"), "primary")
        self.b_next.clicked.connect(self.to_settings)
        self.b_undo = ui.kind(QPushButton("تراجع عن آخر تنفيذ في فولدر الناتج"), "quiet")
        self.b_undo.clicked.connect(self.undo)
        nav1 = QHBoxLayout()
        nav1.addWidget(self.b_next)
        nav1.addStretch(1)
        nav1.addWidget(self.b_undo)
        step1 = QWidget()
        step1.setObjectName("plain")
        lay1 = QVBoxLayout(step1)
        lay1.setContentsMargins(0, 6, 0, 0)
        lay1.setSpacing(12)
        lay1.addWidget(ui.card(
            ui.label("اختار الفولدر اللي فيه الصور. مفيش حاجة هتتنقل قبل ما تشوف النتيجة وتوافق عليها.", "ask"),
            grid))
        lay1.addLayout(nav1)
        lay1.addStretch(1)
        self.flow.addWidget(step1)

        # step 2: settings, each one a question with explicit answers
        self.event_min = self._spin(2, 1000, Options.event_min)
        self.event_span = self._spin(0, 600, Options.event_span)
        self.event_gap = self._spin(5, 720, Options.event_gap)
        self.nature_min = self._spin(10, 100, int(Options.nature_min * 100))
        self.nature_min.setSuffix(" %")
        self.q_library = ui.Choice(
            "فولدر الناتج فيه صور مترتبة من قبل كده",
            [("add", "كمّل على المكتبة"), ("fresh", "اعتبره فولدر جديد")],
            {"add": "الصور الجديدة هتتوزع على نفس الفولدرات الموجودة. الصورة اللي موجودة في المكتبة أصلًا مش هتتنسخ تاني "
                    "وهتفضل في فولدر الصور، والصورة اللي من خروجة ليها فولدر هتروح فولدرها. قراءة المكتبة أول مرة بتاخد وقت.",
             "fresh": "مش هيبص على اللي في فولدر الناتج: ممكن صور تتكرر، وكل خروجة هتتعمل فولدر جديد."})
        self.q_events = ui.Choice(
            "الخروجات والرحلات والمناسبات",
            [("on", "كل خروجة في فولدر"), ("off", "من غير فولدرات خروجات")],
            {"on": "كل صور وفيديوهات الخروجة هتتلم في فولدر باسم تاريخها جوه «1 - Events»، وهتراجعهم واحدة واحدة قبل التنفيذ.",
             "off": "مفيش فولدرات خروجات. كل الصور هتتوزع حسب اللي فيها (أشخاص، طبيعة…)."},
            extra=ui.sub("الخروجة هي:", self.event_min, "صورة أو أكتر، على مدى", self.event_span,
                         "دقيقة أو أكتر، ومفيش بين صورة واللي بعدها أكتر من", self.event_gap, "دقيقة"),
            extra_for=("on",))
        self.q_decide = ui.Choice(
            "مين يختار الإعدادات",
            [("me", "أنا أختار"), ("auto", "البرنامج يختار")],
            {"me": "إنت اللي بتجاوب على الأسئلة اللي تحت.",
             "auto": "بعد التحليل البرنامج هيجاوب على الأسئلة اللي تحت من اللي لقاه في الفولدر (عدد الصور، التواريخ، "
                     "الوشوش، الأماكن)، وهيقولك اختار إيه. تقدر ترجع لـ«أنا أختار» وتغيّر أي حاجة."})
        self.q_smart = ui.Choice(
            "تجميع الخروجة",
            [("off", "بالوقت بس"), ("on", "بالوقت والشبه")],
            {"off": "الخروجة هي الصور اللي اتصورت ورا بعض في نفس الوقت.",
             "on": "بعد تجميع الوقت، البرنامج بيدوّر في الباقي على صور لنفس الناس وشبه بعض ويلمّها في خروجة، حتى لو "
                   "تاريخ التصوير مش موجود (صور واتساب والباك أب). أبطأ شوية في الفولدرات الكبيرة."})
        self.q_place = ui.Choice(
            "اسم فولدر الخروجة",
            [("on", "التاريخ والمكان"), ("off", "التاريخ بس")],
            {"on": "لو صور الخروجة متسجل فيها المكان (GPS)، اسم المدينة هيتكتب جنب التاريخ، زي «2026-06-10 Alexandria». "
                   "اللي مفيهاش مكان هتتسمى بالتاريخ بس. المكان بيتعرف من قايمة مدن على الجهاز، من غير إنترنت.",
             "off": "كل خروجة باسم تاريخها بس."})
        self.q_received = ui.Choice(
            "الصور اللي مش من كاميرتك",
            [("on", "افصلها في فولدر"), ("off", "سيبها مع الباقي")],
            {"on": "أي صورة أو فيديو مش متصور بكاميرتك (محفوظ من واتساب أو النت أو تطبيق، أو مبعوتلك من تليفون تاني) "
                   "هيروح «10 - Saved and received». ده بيتعرف من بيانات الملف نفسه مش من اسمه، فما يقدرش يقول "
                   "جاية من أنهي تطبيق. اللي مبعوتلك وتاريخه جوه خروجة بيفضل في الخروجة.",
             "off": "هتتوزع زي أي صورة تانية حسب اللي فيها."})
        self.q_selfies = ui.Choice(
            "صور السيلفي",
            [("off", "وزّعها زي باقي الصور"), ("on", "في فولدر Selfies")],
            {"off": "السيلفي هيتصنف حسب اللي فيه: لوحدك يروح «Me»، مع حد يروح «Two people»، وهكذا.",
             "on": "أي صورة متصورة بالكاميرا الأمامية هتروح «11 - Selfies»، سواء إنت لوحدك أو معاك ناس، "
                   "وبكده مش هتظهر في فولدرات الأشخاص. اللي جوه خروجة بيفضل في الخروجة. "
                   "ده بيتعرف من بيانات الصورة، وبيشتغل على الصور مش الفيديوهات."})
        self.q_people = ui.Choice(
            "الصور اللي فيها ناس",
            [("on", "قسّمها بعدد الأشخاص"), ("off", "من غير تقسيم")],
            {"on": "3 فولدرات: «2 - One person» و«3 - Two people» و«4 - Group» (تلاتة أو أكتر).",
             "off": "صور الناس مش هتتفصل: هتروح «9 - Other» مع باقي الصور."})
        self.q_me = ui.Choice(
            "صورك إنت لوحدك",
            [("on", "في فولدر Me"), ("names", "أنا وكل شخص سمّيته"), ("off", "مع باقي صور الشخص الواحد")],
            {"on": "فولدر الشخص الواحد هيتقسم: «Me» لصورك و«Others» لصور أي حد تاني لوحده.",
             "names": "زي اللي قبله، وكمان كل شخص سمّيته في صفحة «بحث بالأشخاص» صوره لوحده هتروح فولدر باسمه. "
                      "اللي مش متسمّي يفضل في «Others».",
             "off": "صورك وصور غيرك لوحدهم هيبقوا مع بعض في «2 - One person»."})
        self.q_nature = ui.Choice(
            "صور الطبيعة (سما، شجر، بحر…)",
            [("on", "في فولدر Nature"), ("off", "سيبها مع Other")],
            {"on": "أي صورة من غير ناس والبرنامج متأكد إنها منظر طبيعي بالنسبة اللي تحت هتروح «7 - Nature».",
             "off": "صور الطبيعة مش هتتفصل: هتروح «9 - Other»."},
            extra=ui.sub("تتحسب طبيعة لو البرنامج متأكد بنسبة", self.nature_min, "أو أكتر (نسبة أعلى = صور أقل وأدق)"),
            extra_for=("on",))
        self.q_buildings = ui.Choice(
            "صور المباني والمعالم (مسجد، برج، كوبري…)",
            [("nature", "مع الطبيعة"), ("own", "في فولدر Buildings"), ("other", "سيبها مع Other")],
            {"nature": "المباني بتتحسب جزء من المنظر: صورة مبنى قدام سما هتروح «7 - Nature».",
             "own": "الصور اللي المبنى واضح فيها هتروح فولدر لوحدها «8 - Buildings»، والطبيعة الصافية تفضل في Nature.",
             "other": "المباني مش بتتحسب: صورة المبنى هتروح «9 - Other»، والطبيعة الصافية بس هي اللي تروح Nature."})
        self.q_videos = ui.Choice(
            "الفيديوهات",
            [("on", "في فولدر Videos"), ("off", "وزّعها زي الصور")],
            {"on": "كل الفيديوهات اللي بره الخروجات هتروح «5 - Videos».",
             "off": "الفيديو هيتعامل زي الصورة: يتصنف حسب عدد الأشخاص اللي فيه."})
        self.q_dates = ui.Choice(
            "تاريخ الملف على الكمبيوتر",
            [("keep", "سيبه زي ما هو"), ("fix", "خليه تاريخ التصوير")],
            {"keep": "تاريخ التعديل اللي ويندوز بيعرضه مش هيتغيّر. (توزيع الصور على السنين بيستعمل تاريخ التصوير "
                     "الحقيقي في الحالتين، ولو مش موجود جوه الصورة بياخده من اسم الملف لو مكتوب فيه.)",
             "fix": "كل ملف هيتختم بتاريخ تصويره، فلما ترتّب في ويندوز بالتاريخ يطلعوا صح حتى لو النسخ كان بوّظ التواريخ. "
                    "اللي تاريخه مش معروف مش بيتلمس. التراجع بيرجّع التاريخ القديم."})
        self.q_mode = ui.Choice(
            "طريقة التنفيذ",
            [("move", "نقل"), ("copy", "نسخ")],
            {"move": "الملفات هتتنقل من فولدر الصور لفولدر الناتج. الفولدر الأصلي هيفضى، وتقدر تتراجع.",
             "copy": "الملفات هتتنسخ. الفولدر الأصلي يفضل زي ما هو، وهتحتاج مساحة قد حجم الصور."})
        # the questions the program can answer by itself: name in organizer.decide -> question
        self.auto_choices = {
            "events": self.q_events, "smart": self.q_smart, "place": self.q_place, "received": self.q_received,
            "selfies": self.q_selfies, "people": self.q_people, "me": self.q_me, "nature": self.q_nature,
            "buildings": self.q_buildings, "videos": self.q_videos, "dates": self.q_dates}
        self.auto_note = ""  # what the program chose, once it has
        self.choices = (self.q_decide, self.q_library, self.q_events, self.q_smart, self.q_place, self.q_received, self.q_selfies, self.q_people, self.q_me, self.q_nature, self.q_buildings,
                        self.q_videos, self.q_dates, self.q_mode)
        for q in self.choices:
            q.changed.connect(self.settings_changed)
        for sp in (self.event_min, self.event_span, self.event_gap, self.nature_min):
            sp.valueChanged.connect(self.replan)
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
        scroll.setWidget(body)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.b_back1 = ui.kind(QPushButton("رجوع"), "quiet")
        self.b_back1.clicked.connect(lambda: self.go(0))
        self.b_analyze = ui.kind(QPushButton("حلّل واعرض النتيجة"), "primary")
        self.b_analyze.setToolTip("بيقرا الصور ويقترح التقسيم. مفيش أي ملف بيتنقل في الخطوة دي.")
        self.b_analyze.clicked.connect(self.to_result)
        nav2 = QHBoxLayout()
        nav2.addWidget(self.b_analyze)
        nav2.addWidget(self.b_back1)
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
        self.load_hint = ui.label("أول مرة على فولدر جديد بتاخد كام دقيقة. بعدها النتيجة بتتحفظ وأي تغيير في الإعدادات بيبقى فوري.")
        self.load_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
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
        lay_l.addWidget(self.load_hint)
        lay_l.addWidget(self.b_cancel, 0, Qt.AlignmentFlag.AlignHCenter)
        lay_l.addStretch(3)
        self.flow.addWidget(loading)

        # step 3: result
        self.split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["الفولدر", "صور/فيديو", "ملفات", "هيطلع فين"])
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
        self.thumbs.files_removed.connect(self.files_deleted)
        self.thumbs.setUniformItemSizes(True)
        self.tree.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.split.addWidget(self.tree)
        self.split.addWidget(self.thumbs)
        self.split.setStretchFactor(1, 1)
        ui.remember_split(self.split, "split_sort", [440, 700])
        self.q_where = ui.Choice(
            "الناتج يطلع فين",
            [("one", "كله في فولدر واحد"), ("each", "كل فولدر في مكان")],
            {"one": "كل الفولدرات هتطلع جوه فولدر الناتج اللي اخترته في أول خطوة.",
             "each": "دوس «اختيار…» جنب أي سنة أو نوع أو خروجة وحدد مكانها. الفولدر بيتحط باسمه جوه المكان "
                     "ومعاه كل اللي تحته، واللي ما تختارلوش مكان يروح فولدر الناتج."})
        self.q_where.changed.connect(self.show_places)
        self.b_apply = ui.kind(QPushButton("تنفيذ"), "go")
        self.b_apply.setEnabled(False)
        self.b_apply.clicked.connect(self.apply)
        self.b_back2 = ui.kind(QPushButton("رجوع للإعدادات"), "quiet")
        self.b_back2.clicked.connect(lambda: self.go(1))
        nav3 = QHBoxLayout()
        nav3.addWidget(self.b_apply)
        nav3.addWidget(self.b_back2)
        nav3.addStretch(1)
        nav3.addWidget(ui.thumb_slider(self.thumbs, "thumb_sort", 160))
        step3 = QWidget()
        step3.setObjectName("plain")
        lay3 = QVBoxLayout(step3)
        lay3.setContentsMargins(0, 6, 0, 0)
        lay3.setSpacing(10)
        lay3.addWidget(self.split, 1)
        lay3.addWidget(self.q_where)
        lay3.addLayout(nav3)
        self.flow.addWidget(step3)

        self.settings_changed()
        self.go(0)
        ui.tidy_spins(self)
        saved = ui.load_settings().get("window")
        if saved:
            self.resize(*saved)
        self.fit_to_screen()

    def fit_to_screen(self):
        """Never open bigger than the screen, or partly off it (small or zoomed displays)."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        room = screen.availableGeometry()
        frame_w, frame_h = 16, 40  # the window's own border and title bar
        w = min(self.width(), room.width() - frame_w)
        h = min(self.height(), room.height() - frame_h)
        least = self.minimumSizeHint()  # the window will not go below this, so place it knowing that
        self.resize(max(w, least.width()), max(h, least.height()))
        self.move(room.x() + max((room.width() - frame_w - self.width()) // 2, 0),
                  room.y() + max((room.height() - frame_h - self.height()) // 2, 0))

    # -------------------------------------------------------------- steps
    PAGE_OF_STEP = (0, 1, 3)  # index in self.flow for steps 1-3; 2 is the loading screen
    HINTS = ("", "كل سؤال مكتوب تحته اللي هيحصل بالظبط. غيّر براحتك، مفيش حاجة بتتنقل دلوقتي.", "")

    def go(self, step: int):
        self.flow.setCurrentIndex(self.PAGE_OF_STEP[step])
        self.steps.set(step)
        if self.HINTS[step]:
            self.status.setText(self.HINTS[step])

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
        self.q_library.refresh(None if there else "مش مستخدم: فولدر الناتج فاضي أو ما اترتبش فيه حاجة قبل كده، فدي أول مرة.")

    def check_folders(self) -> bool:
        """Light the wrong folder box red and say why. True when both are usable."""
        self.dst_err.clear()
        src = ui.folder_or_fail(self.src_err, "فولدر الصور")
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
            problem = "المسار ده مش صالح. اتأكد من كتابته."
        if same:
            problem = "فولدر الناتج هو نفسه فولدر الصور. اختار فولدر تاني عشان الصور المترتبة ما تتلخبطش مع الأصل."
        elif inside:
            problem = "فولدر الناتج جوه فولدر الصور. اختاره بره عشان ما يتحللش مع الصور في المرة الجاية."
        elif dst.is_file():
            problem = "ده ملف مش فولدر. اكتب مسار فولدر (لو مش موجود البرنامج هيعمله)."
        elif not problem and not Path(dst.anchor or ".").exists():
            problem = f"الهارد {dst.anchor} مش متوصل. اختار مكان تاني لفولدر الناتج."
        if problem:
            self.go(0)
            self.dst_err.fail(problem)
            return False
        return True

    def to_result(self):
        src = self.src.text().strip()
        if self.assets is not None and self.analyzed_src == src and self.analyzed_lib == self.library_root():
            self.replan()
            self.go(2)
        else:
            self.analyze()

    def settings_changed(self):
        """Keep answers that depend on each other honest, then re-plan."""
        people_on = self.q_people.value() == "on"
        events_on = self.q_events.value() == "on"
        auto = self.q_decide.value() == "auto"
        for q in self.auto_choices.values():
            q.setEnabled(not auto)
            q.refresh("البرنامج هيختار بعد التحليل." if auto and not self.auto_note else None)
        if auto:
            self.replan()
            return
        self.auto_note = ""
        for q in (self.q_place, self.q_smart):
            q.setEnabled(events_on)
            q.refresh(None if events_on else "مش مستخدم: مفيش فولدرات خروجات أصلًا (السؤال اللي فوق).")
        self.q_me.setEnabled(people_on)
        self.q_me.refresh(None if people_on else "مش مستخدم: صور الناس مش بتتقسم أصلًا (السؤال اللي فوق).")
        if self.q_nature.value() == "off" and self.q_buildings.value() == "nature":
            self.q_buildings.refresh("الطبيعة نفسها رايحة Other، فالمباني هتروح «9 - Other» معاها. "
                                     "اختار «في فولدر Buildings» لو عايزها لوحدها.")
        else:
            self.q_buildings.refresh()
        self.replan()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible() and not self.isMaximized():
            if not getattr(self.settings_tab, "was_reset", False):  # "reset the layout" must not be undone here
                ui.save_setting("window", [self.width(), self.height()])

    def sort_folder(self, folder: str):
        """Jump to the sorting page with *folder* already filled in (used after an import)."""
        self.src.setText(folder)
        self.places.clear()
        self.dst.setText("")
        self.assets = None
        self.items = []
        self.nav.setCurrentRow(0)
        self.to_settings()

    def toggle_theme(self):
        self.set_theme("light" if ui.mode == "dark" else "dark")

    def set_theme(self, new: str):
        if new == ui.mode:
            return
        ui.save_setting("theme", new)
        ui.apply_theme(QApplication.instance(), new)
        self.refresh_icons()

    def refresh_icons(self):
        for row, glyph in enumerate((ui.ICON_SORT, ui.ICON_CLEAN, ui.ICON_PEOPLE, ui.ICON_SEARCH, ui.ICON_PHONE, ui.ICON_BACKUP,
                                     ui.ICON_SETTINGS)):
            self.nav.item(row).setIcon(ui.glyph_icon(glyph))

    # ----------------------------------------------------------------- me
    def update_me_bar(self):
        refs = faces.load_me_refs()
        self.b_me_clear.setEnabled(bool(refs))
        pic = QPixmap(str(faces.ME_PICTURE)) if refs and faces.ME_PICTURE.exists() else QPixmap()
        if pic.isNull():
            self.me_face.clear()
            self.me_face.setText("؟")
        else:
            self.me_face.setPixmap(pic.scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        if refs:
            self.me_text.setText(f"محدد من {len(refs)} صورة اخترتها.")
        else:
            self.me_text.setText("مش محدد. البرنامج هيخمّن إنه أكتر وش بيظهر لوحده.")

    def pick_me(self):
        start = self.src.text().strip() or str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(
            self, "اختار من 3 إلى 5 صور ليك ووشّك واضح فيها", start,
            "Photos (*.jpg *.jpeg *.png *.heic *.heif *.webp *.bmp)")
        if not files:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = faces.set_me_from_photos([Path(f) for f in files])
        finally:
            QApplication.restoreOverrideCursor()
        lines = []
        if result["used"]:
            lines.append(f"تمام: وشّك اتحدد من {result['used']} صورة. الصورة الصغيرة فوق هي الوش اللي اتاخد — اتأكد إنه إنت.")
        else:
            lines.append("ما اتحددش وش. التحديد القديم (لو فيه) زي ما هو.")
        if result["no_face"]:
            lines.append("مفيش وش واضح في: " + "، ".join(p.name for p in result["no_face"]))
        if result["odd"]:
            lines.append("الوش في دول شكله شخص تاني فاتسابوا: " + "، ".join(p.name for p in result["odd"]))
        QMessageBox.information(self, "صاحب الصور", "\n\n".join(lines))
        self.update_me_bar()
        self.replan()

    def clear_me(self):
        faces.clear_me()
        self.update_me_bar()
        self.replan()

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _spin(lo: int, hi: int, value: int) -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setValue(value)
        return sp

    def pick_into(self, edit: QLineEdit):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", edit.text())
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
            self.tree.clear()
            self.thumbs.clear()
            self.b_apply.setEnabled(False)

    def options(self) -> Options:
        return Options(
            event_min=self.event_min.value(),
            event_span=self.event_span.value(),
            event_gap=self.event_gap.value(),
            separate_videos=self.q_videos.value() == "on",
            split_me=self.q_me.value() in ("on", "names"),
            named_people=people.load_names() if self.q_me.value() == "names" else [],
            split_nature=self.q_nature.value() == "on",
            nature_min=self.nature_min.value() / 100,
            buildings=self.q_buildings.value(),
            rejected_events=frozenset(self.rejected),
            event_names=dict(self.event_names),
            use_events=self.q_events.value() == "on",
            smart_events=self.q_smart.value() == "on",
            split_people=self.q_people.value() == "on",
            library=self.library if self.library_root() is not None and self.analyzed_lib == self.library_root() else None,
            already_there=self.already if self.library_root() is not None and self.analyzed_lib == self.library_root() else frozenset(),
            split_received=self.q_received.value() == "on",
            split_selfies=self.q_selfies.value() == "on",
            name_places=self.q_place.value() == "on",
        )

    def run_task(self, fn, on_done):
        self.task = Task(fn)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(lambda r: (self.set_busy(False), on_done(r)))
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def set_busy(self, busy: bool):
        for w in (self.b_analyze, self.b_undo, self.b_next, self.src, self.dst):
            w.setEnabled(not busy)
        self.b_apply.setEnabled(not busy and bool(self.items))
        self.b_cancel.setVisible(busy)
        self.nav.setEnabled(not busy)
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
        self.load_text.setText(f"{text}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.status.setText("العملية ما كملتش. " + ui.explain(tb))
        ui.show_failure(self, tb)

    # ------------------------------------------------------------ analyze
    def ask_for_model(self) -> str | None:
        """The scenery model is not on this computer yet: "get", "skip" or None (cancel)."""
        mb = round(vision.missing_bytes("images") / 1e6)
        box = QMessageBox(self)
        box.setWindowTitle("موديل فهم الصور")
        box.setText(
            "فصل صور الطبيعة والمباني محتاج موديل بيفهم محتوى الصورة، ولسه مش متحمّل على الجهاز ده.\n\n"
            f"حجمه {mb} ميجا وبيتحمّل مرة واحدة بس من النت. بعد كده بيشتغل من غير نت، "
            "وصورك ما بتطلعش من جهازك في أي وقت.")
        get = box.addButton(f"حمّله ({mb} ميجا)", QMessageBox.ButtonRole.AcceptRole)
        skip = box.addButton("كمّل من غير فصل الطبيعة", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("إلغاء", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return "get" if box.clickedButton() is get else "skip" if box.clickedButton() is skip else None

    def analyze(self):
        if not self.check_folders():
            return
        src = Path(self.src.text().strip().strip('"'))
        lib_root = self.library_root()
        auto = self.q_decide.value() == "auto"
        # when the program chooses, it looks at scenery only if the model is already here: no download question
        want_scene = vision.ready("images") if auto else \
            self.q_nature.value() == "on" or self.q_buildings.value() == "own"
        if want_scene and not vision.ready("images"):
            answer = self.ask_for_model()
            if answer is None:
                return
            if answer == "skip":
                self.q_nature.seg.buttons["off"].click()
                if self.q_buildings.value() == "own":
                    self.q_buildings.seg.buttons["other"].click()
                want_scene = False

        def work(progress, cancelled):
            assets = scan(src, progress=lambda d, n: progress("قراءة التواريخ…", d, n))
            photos = [a.primary.path for a in assets
                      if a.kind in ("image", "video") and not a.primary.is_screenshot]
            found = faces.detect_many(
                photos, progress=lambda d, n: progress("البحث عن الأشخاص في الصور…", d, n),
                cancelled=cancelled)
            empty = [p for p in photos if p.suffix.lower() not in faces._scan.VIDEO_EXTS
                     and faces.count_people(found.get(p)) == 0]
            scenes = {}
            if want_scene and not cancelled():
                if not vision.ready("images"):
                    vision.download(["images"], cancelled=cancelled, progress=lambda d, n: progress(
                        "تحميل موديل فهم الصور (ميجا)…", d >> 20, n >> 20))
                if vision.ready("images"):
                    scenes = scene.measure_many(
                        empty, progress=lambda d, n: progress("البحث عن صور الطبيعة…", d, n), cancelled=cancelled)
            lib, already = None, frozenset()
            if lib_root is not None and not cancelled():
                lib = library.load(lib_root, progress=lambda d, n: progress("قراءة المكتبة…", d, n), cancelled=cancelled)
                seen = set()
                for i, a in enumerate(assets):
                    if cancelled():
                        break
                    if i % 20 == 0:
                        progress("بدوّر على الصور اللي في المكتبة أصلًا…", i, len(assets))
                    if lib.has(a.primary.path):
                        seen.add(a.primary.path)
                lib.save()
                already = frozenset(seen)
            return assets, found, scenes, cancelled(), lib, already

        def finished(result):
            assets, found, scenes, was_cancelled, lib, already = result
            if was_cancelled:
                self.status.setText("اتوقف. اللي اتحلل محفوظ، اضغط تحليل تاني للتكملة.")
                return
            if not assets:
                self.go(0)
                self.src_err.fail("الفولدر ده مفيش فيه صور ولا فيديوهات. البرنامج بيقرا الملفات اللي في الفولدر "
                                  "نفسه مش اللي جوه فولدرات فرعية، فاختار الفولدر اللي الصور فيه مباشرة.")
                return
            self.assets, self.face_data, self.scene_data = assets, found, scenes
            self.library, self.already, self.analyzed_lib = lib, already, lib_root
            new_folder = self.analyzed_src != self.src.text().strip()
            if new_folder:
                self.places.clear()
            if new_folder or not (self.rejected or self.event_names or self.places):
                # a folder analysed before comes back with what was decided about it then
                saved = recent.find(self.src.text().strip(), self.dst.text().strip().strip('"'))
                if saved:
                    self.rejected = set(saved.get("rejected") or [])
                    self.event_names = dict(saved.get("names") or {})
                    self.places = dict(saved.get("places") or {})
            self.analyzed_src = self.src.text().strip()
            if auto:
                self.choose_settings()
            self.replan()
            self.go(2)
            if auto and self.auto_note:
                self.status.setText(self.auto_note)

        self.run_task(work, finished)

    def files_deleted(self):
        """Photos were deleted from the result: they leave the plan too."""
        node = self.tree.currentItem()
        shown = node.data(0, Qt.ItemDataRole.UserRole) if node else None
        self.assets = [a for a in self.assets or [] if a.primary.path.exists()]
        self.replan()
        if not shown:
            return
        # the plan was rebuilt: open the same folder again. An outing's name ends in its count, which just changed.
        same = re.sub(r" \(\d+\)$", "", shown)
        nodes = self.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive)
        for node in nodes:
            if re.sub(r" \(\d+\)$", "", node.data(0, Qt.ItemDataRole.UserRole) or "") == same:
                self.tree.setCurrentItem(node)
                break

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

    def replan(self):
        if self.assets is None:
            return
        opts = self.options()
        self.events = find_events(self.assets, opts, self.face_data)
        self.items = build_plan(self.assets, self.face_data, opts, self.scene_data, self.events)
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
                node.setToolTip(0, "مش هتتحسب خروجة: صورها هتتوزع عادي على باقي الفولدرات.")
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
            f"التحليل خلص: {len(self.items)} صورة/فيديو ({files} ملف) هتتوزع على {len(summary)} فولدر، "
            f"منهم {accepted} خروجة من {len(self.events)} مقترحة. شيل علامة الصح من أي واحدة مش خروجة، "
            f"وكليك يمين لتسميتها. مفيش حاجة اتنقلت لسه." + self.library_note(opts))
        self.b_apply.setEnabled(True)
        self.remember_sort()

    def remember_sort(self):
        """Keep this analysis on the list of recent sorts, with the decisions made so far."""
        if self.assets and self.analyzed_src:
            recent.remember(self.analyzed_src, self.dst.text().strip().strip('"'), len(self.items), self.rejected,
                            self.event_names, self.places)

    def library_note(self, opts) -> str:
        if opts.library is None:
            return ""
        from organizer.plan import _old_outing

        joined = sum(1 for a in self.assets if a.primary.path not in opts.already_there and _old_outing(a, opts))
        return (f"\nالمكتبة فيها {len(opts.library)} ملف: {len(opts.already_there)} صورة/فيديو من الفولدر ده موجودين فيها "
                f"أصلًا واتخطّوا (هيفضلوا في فولدر الصور)، و{joined} هيكمّلوا خروجات ليها فولدر.")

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
            if it.asset.kind in ("image", "video"):
                t = faces.thumb_path(p)
                if t.exists():
                    icon = QIcon(QPixmap(str(t)))
            label = p.name if it.people < 0 else f"{p.name}  [{it.people}]"
            if it.asset.kind == "video":
                label = "▶ " + label
            entry = QListWidgetItem(icon, label)
            entry.setData(Qt.ItemDataRole.UserRole, str(p))
            entry.setToolTip(f"{p}\n{it.asset.taken}  ({it.asset.primary.date_source})\n→ {it.folder}")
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
        self.replan()
        stack = [self.tree.invisibleRootItem()]
        while stack:
            node = stack.pop()
            if node.data(0, EVENT_KEY) == key:
                self.tree.setCurrentItem(node)
                return
            stack.extend(node.child(i) for i in range(node.childCount()))

    def tree_menu(self, pos):
        node = self.tree.itemAt(pos)
        if node is None:
            return
        key = node.data(0, EVENT_KEY)
        path = node.data(0, Qt.ItemDataRole.UserRole) or ""
        menu = QMenu(self)
        act_name = act_reset = act_place = act_unplace = None
        if key:
            act_name = menu.addAction("تسمية الخروجة…")
            act_reset = menu.addAction("شيل الاسم")
            act_reset.setEnabled(key in self.event_names)
            menu.addSeparator()
        if menu.isEmpty():
            return
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == act_name:
            text, ok = QInputDialog.getText(self, "تسمية الخروجة", "الاسم (مثلًا: رحلة اسكندرية):",
                                            text=self.event_names.get(key, ""))
            if not ok:
                return
            if text.strip():
                self.event_names[key] = text.strip()
            else:
                self.event_names.pop(key, None)
        elif chosen == act_reset:
            self.event_names.pop(key, None)
        else:
            return
        self.replan_keeping(key)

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
            pick = QPushButton(f"📁 {Path(place).name or place}" if place else "اختيار…")
            pick.setStyleSheet("padding: 1px 8px; min-height: 0;")
            pick.setToolTip(f"هيطلع في:\n{Path(place) / path.rsplit('/', 1)[-1]}\n\nدوس عشان تغيّر المكان." if place
                            else "هيروح فولدر الناتج. دوس عشان تختارله مكان تاني.")
            pick.clicked.connect(lambda _=False, p=path: self.pick_place(p))
            row.addWidget(pick, 1)
            if place:
                drop = QPushButton("✕")
                drop.setFixedWidth(26)
                drop.setStyleSheet("padding: 1px 0; min-height: 0;")
                drop.setToolTip("رجّعه لفولدر الناتج")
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
            self, f"المكان اللي هيتحط فيه فولدر «{path.rsplit('/', 1)[-1]}»", self.places.get(path, ""))
        if not place:
            return
        problem = self.place_problem(Path(place))
        if problem:
            QMessageBox.warning(self, "المكان ده ما ينفعش", problem)
            return
        self.places[path] = str(Path(place))

    def place_problem(self, place: Path) -> str:
        src = Path(self.src.text().strip().strip('"'))
        try:
            place, src = place.resolve(), src.resolve()
        except OSError:
            return "ما قدرتش أوصل للمكان ده."
        if place == src or src in place.parents:
            return ("المكان ده جوه فولدر الصور الأصلي نفسه، فالصور هتتلخبط مع اللي لسه ما اترتبش. "
                    "اختار مكان بره الفولدر الأصلي.")
        return ""

    def thumb_menu(self, menu, entry) -> dict:
        """This page's own entries in the photo menu: who the owner is."""
        path = entry.data(Qt.ItemDataRole.UserRole) if entry else None
        refs = faces.load_me_refs()
        act_me = menu.addAction("ده أنا (استخدم الصورة دي كمرجع)")
        act_me.setEnabled(bool(path))
        act_clear = menu.addAction(f"امسح المراجع اللي اخترتها ({len(refs)}) وارجع للتخمين التلقائي")
        act_clear.setEnabled(bool(refs))
        return {act_me: lambda: self.set_me(path, refs), act_clear: lambda: self.set_me(None, refs)}

    def set_me(self, path, refs):
        """Use the face in *path* as the owner, or with no path forget the chosen faces."""
        if path:
            print_ = faces.main_print(self.face_data.get(Path(path)))
            if print_ is None:
                QMessageBox.information(self, "ده أنا", "مفيش وش واضح كفاية في الصورة دي. اختار صورة تانية وشّك فيها أوضح.")
                return
            faces.save_me_refs(refs + [print_])
        else:
            faces.clear_me()
        self.update_me_bar()
        current = self.tree.currentItem()
        keep = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        self.replan()
        self.select_folder(keep)

    def select_folder(self, path):
        if not path:
            return
        stack = [self.tree.invisibleRootItem()]
        while stack:
            node = stack.pop()
            if node.data(0, Qt.ItemDataRole.UserRole) == path:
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
        verb = "نقل" if mode == "move" else "نسخ"
        fix_dates = self.q_dates.value() == "fix"
        places = dict(self.places) if self.q_where.value() == "each" else {}
        for place in places.values():
            if self.place_problem(Path(place)):
                QMessageBox.warning(self, "مكان ما ينفعش", f"{place}\n\n{self.place_problem(Path(place))}")
                return
        elsewhere = "".join(f"\n•  {key}  ←  {Path(place) / key.rsplit('/', 1)[-1]}" for key, place in places.items())
        ok = QMessageBox.question(
            self, "تأكيد", f"هيتم {verb} {files} ملف إلى:\n{dst}\n"
            + (f"\nما عدا الفولدرات دي، هتطلع في أماكنها اللي اخترتها:{elsewhere}\n" if places else "")
            + "\nتقدر تتراجع بعدها من زرار التراجع. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        items = self.items

        def work(progress, cancelled):
            verb_ing = "جاري النقل…" if mode == "move" else "جاري النسخ…"
            return fileops.apply_plan(items, dst, mode,
                                      progress=lambda d, n: progress(verb_ing, d, n),
                                      cancelled=cancelled, places=places, fix_dates=fix_dates)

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
            self.status.setText(f"تم التنفيذ. الصور دلوقتي في فولدر الناتج. سجل العملية: {log_path.name}")

        self.run_task(work, finished)

    def undo(self):
        dst = self.dst.text().strip().strip('"')
        if not dst:
            self.go(0)
            self.dst_err.fail("اكتب هنا فولدر الناتج اللي عايز تتراجع عن آخر تنفيذ فيه.")
            return
        log_path = fileops.last_log(dst) if Path(dst).is_dir() else None
        if log_path is None:
            self.go(0)
            self.dst_err.fail("مفيش عملية سابقة متسجلة في فولدر الناتج ده عشان أتراجع عنها. "
                              "اكتب هنا الفولدر اللي الصور اترتبت فيه.")
            return
        ok = QMessageBox.question(self, "تراجع", f"هيتم التراجع عن العملية:\n{log_path.name}\nنكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return

        def work(progress, _cancelled):
            return fileops.undo(log_path, progress=lambda d, n: progress("جاري التراجع…", d, n))

        def finished(result):
            restored, skipped = result
            self.assets = None
            self.go(0)
            self.status.setText(f"تم التراجع: {restored} ملف رجع مكانه، {skipped} اتساب زي ما هو.")

        self.run_task(work, finished)

    def closeEvent(self, event):
        self.clean_tab.stop()
        self.people_tab.stop()
        self.search_tab.stop()
        self.import_tab.stop()
        self.backup_tab.stop()
        self.settings_tab.stop()
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    apply_theme(app)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

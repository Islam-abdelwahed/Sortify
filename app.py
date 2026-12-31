<<<<<<< HEAD
"""Sortify - photo library organizer (GUI).

Workflow: pick a folder -> Analyze (nothing is moved) -> review the proposed
folders and thumbnails -> Apply -> Undo if you do not like the result.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

# Set before OpenCV loads, including through the stock-take module.
os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QHeaderView, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QStyle,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

import recent_ops
import scan_store
import ui_theme as ui
from clean_tab import CleanTab
from find_page import FindPage
from home_page import ChoiceHub, HomePage, INVENTORY_OPTIONS, PreviousScansPage
from memory_page import MemoryPage
from trash_page import TrashPage
from people_tab import PeopleTab
from search_tab import SearchTab
from settings_tab import SettingsTab
from backup_tab import BackupTab
from import_tab import ImportTab
from organizer import apply as fileops
from organizer import clean, faces, library, people, scene, vision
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
=======
import sys
import os
import traceback
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QComboBox, QFileDialog, QStackedWidget,
    QMessageBox, QSpinBox, QColorDialog, QGroupBox, QRadioButton,
    QDialog, QProgressBar, QTextEdit
)
from PyQt6.QtGui import QColor
from PyQt6.QtCore import Qt, QThread, pyqtSignal

# Safe imports (no heavy deps)
from scripts.duplicate_split import find_and_move_duplicates as run_duplicate_split
# from scripts.duplicate_temp import find_and_move_duplicates_to_temp as run_duplicate_temp
from scripts.date_move import move_photos_by_oldest_year as run_date_move
from scripts.color_move import move_by_color as run_color_move
from scripts.pdf_duplicates import find_and_move_duplicate_pdfs as run_pdf_duplicates
from scripts.folder_compare import compare_folders_and_move_duplicates as run_folder_compare
from scripts.ocr_move import ocr_move_images as run_ocr_move

class Worker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, tool, params):
        super().__init__()
        self.tool = tool
        self.params = params

    def run(self):
        self.log_signal.emit(f"=== Processing started: {self.tool} ===\n")
        success = True
        msg = "Completed successfully."

        try:
            source = self.params.get('source', '')

            if self.tool == "Gender Filter":
                try:
                    from scripts.gender_filter import load_model, collect_gender_images
                    model = load_model()
                    collect_gender_images(source, self.params['men'], self.params['women'], model)
                except ImportError as ie:
                    raise ImportError("TensorFlow not installed. Run: pip install tensorflow") from ie

            elif self.tool == "Paper Filter":
                try:
                    from scripts.paper_filter import load_model, collect_paper_images
                    model = load_model()
                    collect_paper_images(source, self.params['paper'], model)
                except ImportError as ie:
                    raise ImportError("TensorFlow not installed. Run: pip install tensorflow") from ie

            elif self.tool == "Move by Color":
                run_color_move(
                    source,
                    self.params['target'],
                    self.params['color'],
                    self.params['delta'],
                    self.params['threshold']
                )

            elif self.tool == "OCR Move":
                run_ocr_move(source, self.params['dest'], self.params['titles'])

            elif self.tool == "Move by Date":
                run_date_move(source)

            elif self.tool == "Deduplication":
                if self.params['dedupe_type'] == 'split':
                    run_duplicate_split(source, self.params['best'], self.params['dupes'])
                else:
                    run_duplicate_temp(source, self.params['temp'])

            elif self.tool == "PDF Duplicates":
                run_pdf_duplicates(
                    source,
                    self.params['target'],
                    self.params['dup'],
                    self.params['log']
                )

            elif self.tool == "Folder Compare":
                run_folder_compare(
                    source,
                    self.params['target'],
                    self.params['dup'],
                    self.params['log'],
                    self.params['threshold']
                )

        except ImportError as ie:
            success = False
            msg = str(ie)
            self.log_signal.emit(f"\nERROR: {msg}\nPlease install missing packages and restart.")
        except Exception as e:
            success = False
            msg = str(e)
            self.log_signal.emit(f"\n{traceback.format_exc()}")
        finally:
            self.log_signal.emit("\n=== Processing finished ===\n")

        self.finished_signal.emit(success, msg)


class ProgressDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Processing...")
        self.setModal(True)
        self.resize(700, 450)

        layout = QVBoxLayout()

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # Indeterminate
        layout.addWidget(self.progress)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        layout.addWidget(self.btn_cancel)

        self.setLayout(layout)
        self.append_log("Initializing tool...\nPlease wait.\n")

    def append_log(self, text):
        self.log_text.append(text)
        self.log_text.ensureCursorVisible()

    def on_finished(self, success, msg):
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        if success:
            self.append_log("\nSUCCESS: Operation completed!")
        else:
            self.append_log(f"\nERROR: {msg}")
        self.btn_cancel.setText("Close")
        self.btn_cancel.clicked.disconnect()
        self.btn_cancel.clicked.connect(self.accept)
>>>>>>> caa09ff865db347f0d6c86e17e21fd86542b4e6d


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
<<<<<<< HEAD
        self.setWindowTitle("Sortify — منظّم الصور")
        self.resize(1320, 840)
        self.assets = None
        self.face_data = {}
        self.scene_data = {}
        self.auto_decision = {}
        self.auto_note = ""
        self._scene_skipped = False
        self.items = []
        self.task = None
        self.events = []
        self.rejected: set[str] = set()
        self.event_names: dict[str, str] = {}
        self._building = False
        self._plan_job = None
        self._plan_gen = 0
        self._plan_again = False
        self._plan_keep = None
        self.analyzed_src = None
        self.library = None  # the sorted collection in the output folder, when adding to it
        self.already: frozenset = frozenset()  # shots of this folder the library already holds
        self.duplicate_extras: frozenset = frozenset()  # extra copies kept out of the normal sort
        self.analyzed_lib = None  # the output folder the two above were read from
        self.places: dict[str, str] = {}  # result folder -> another place the user chose for it

        root = QWidget()
        self.home = HomePage()
        self.home.open_hub.connect(self.open_hub)
        self.home.open_settings.connect(self.open_settings)
        self.home.open_import.connect(self.open_import)
        self.home.open_memory.connect(self.open_memory)
        self.home.open_trash.connect(self.open_trash)
        self.home.open_scans.connect(self.open_scans)
        self.home.open_recent.connect(self.reopen_recent)
        self.inventory_hub = ChoiceHub(
            "جرد وتنظيم",
            "اختار الأداة. كل واحدة ليها شغلها، ومفيش حاجة بتتنقل قبل ما تراجع.",
            INVENTORY_OPTIONS,
        )
        self.find_page = FindPage(Task)
        self.inventory_hub.chosen.connect(self.open_feature)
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
        self.settings_tab.import_wanted.connect(self.open_import)
        self.memory_page = MemoryPage()
        self.trash_page = TrashPage()
        self.scans_page = PreviousScansPage()
        self.scans_page.chosen.connect(self.reopen_recent)
        for page in (self.home, self.inventory_hub, self.find_page, root, self.clean_tab, self.people_tab,
                     self.search_tab, self.import_tab, self.backup_tab, self.settings_tab, self.memory_page,
                     self.trash_page, self.scans_page):
            self.pages.addWidget(page)
        self.clean_tab.worked.connect(lambda folder: self.remember("clean", folder))
        self.clean_tab.step_changed.connect(lambda _step: self._refresh_place())
        self.find_page.stage_changed.connect(self._refresh_place)
        self.find_page.worked_people.connect(lambda folder: (self.memory_page.refresh(), self.remember("people", folder)))
        self.find_page.worked_search.connect(lambda folder, query: self.remember("search", folder, query=query))
        self.people_tab.worked.connect(lambda folder: self.remember("people", folder))
        self.search_tab.worked.connect(lambda folder, query: self.remember("search", folder, query=query))
        self.import_tab.worked.connect(lambda folder: self.remember("import", folder))
        self.backup_tab.worked.connect(lambda folder, dest: self.remember("backup", folder, dest=dest))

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

        top = QWidget()
        top.setObjectName("topBar")
        top.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        top_lay = QHBoxLayout(top)
        top_lay.setContentsMargins(20, 10, 20, 0)
        self.b_home = QPushButton("رجوع")
        self.b_home.setObjectName("backBtn")
        self.b_home.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_home.setIcon(ui.glyph_icon(ui.ICON_BACK, 16))
        self.b_home.setIconSize(QSize(16, 16))
        self.b_home.setToolTip("رجوع")
        self.b_home.clicked.connect(self.go_back)
        place = QVBoxLayout()
        place.setContentsMargins(8, 0, 8, 0)
        place.setSpacing(0)
        self.page_name = QLabel("")
        self.page_name.setObjectName("cardTitle")
        self.where = QLabel("")
        self.where.setObjectName("muted")
        place.addWidget(self.page_name)
        place.addWidget(self.where)
        top_lay.addWidget(self.b_home)
        top_lay.addLayout(place)
        top_lay.addStretch(1)
        self.b_settings = QToolButton()
        self.b_settings.setObjectName("gearBtn")
        self.b_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_settings.setIcon(ui.glyph_icon(ui.ICON_SETTINGS, 20))
        self.b_settings.setIconSize(QSize(20, 20))
        self.b_settings.setToolTip("الإعدادات")
        self.b_settings.clicked.connect(self.open_settings)
        self.b_trash = QToolButton()
        self.b_trash.setObjectName("gearBtn")
        self.b_trash.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_trash.setIcon(ui.glyph_icon(ui.ICON_TRASH, 20))
        self.b_trash.setIconSize(QSize(20, 20))
        self.b_trash.setToolTip("سلة المهملات")
        self.b_trash.clicked.connect(self.open_trash)
        top_lay.addWidget(self.b_trash)
        top_lay.addWidget(self.b_settings)
        self.top_bar = top

        shell = ui.GradientCanvas()
        shell_lay = QVBoxLayout(shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)
        shell_lay.addWidget(self.top_bar)
        shell_lay.addWidget(self.pages, 1)
        self.setCentralWidget(shell)
        self.refresh_icons()
        self.update_me_bar()
        self.show_home()

        # ---- page: sort and split, as steps
        outer = ui.page_layout(root)
        outer.addWidget(ui.header(
            "ترتيب وتقسيم", "حوّل فولدر صور ملخبط لسنين وخروجات وأشخاص، على 3 خطوات."))
        self.steps = ui.Steps(["اختيار الفولدر", "الإعدادات", "النتيجة"])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1: setup
        self.src = QLineEdit()
        self.src.setPlaceholderText("لسه ما اخترتش فولدر الصور")
        self.src.setReadOnly(True)
        self.dst = QLineEdit()
        self.dst.setPlaceholderText("المكان الافتراضي للحفظ")
        self.b_dest = QPushButton("اختيار فولدر")
        self.b_dest.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_dest.clicked.connect(lambda: self.pick_into(self.dst))
        self.save_box = QWidget()
        save_lay = QVBoxLayout(self.save_box)
        save_lay.setContentsMargins(0, 4, 0, 0)
        save_lay.setSpacing(8)
        save_lay.addWidget(ui.label("مكان الحفظ اختياري. لو سبته، الصور هتتحفظ في المكان الافتراضي."))
        dest_row = QHBoxLayout()
        dest_row.setSpacing(10)
        dest_row.addWidget(self.dst, 65)
        dest_row.addWidget(self.b_dest, 35)
        save_lay.addLayout(dest_row)
        self.src_err = ui.FieldError(self.src)
        self.dst_err = ui.FieldError(self.dst)
        self.src.textChanged.connect(self._refresh_setup)
        self.src.textChanged.connect(self._save_sort_prefs)
        self.dst.textChanged.connect(self._save_sort_prefs)
        self.dst.returnPressed.connect(self.to_settings)
        self.b_pick = QPushButton("اختيار فولدر الصور")
        self.b_pick.setObjectName("pickBtn")
        self.b_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_pick.clicked.connect(self.pick_source)
        self.chk_sub = QCheckBox("وكل الفولدرات اللي تحته")
        self.chk_sub.setChecked(True)
        self.chk_sub.toggled.connect(self._save_sort_prefs)
        self.b_next = QPushButton("التالي")
        self.b_next.setObjectName("nextBtn")
        self.b_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_next.setEnabled(False)
        self.b_next.clicked.connect(self.to_settings)
        self.b_undo = ui.kind(QPushButton("تراجع عن آخر تنفيذ في فولدر الناتج"), "quiet")
        self.b_undo.clicked.connect(self.undo)
        self.b_clean_sorted = ui.kind(QPushButton("جرد وتنظيف فولدر الناتج"), "quiet")
        self.b_clean_sorted.clicked.connect(self.clean_sorted)
        self.b_clean_sorted.hide()
        self._sorted_dest = ""
        setup = ui.card(
            ui.label("فين فولدر الصور؟", "ask"),
            ui.label("اختار الفولدر اللي فيه الصور. مفيش حاجة هتتنقل قبل ما تشوف النتيجة وتوافق عليها."),
            self.b_pick,
            self.src,
            self.src_err,
            self.chk_sub,
            self.save_box,
            self.dst_err,
            title="الإعداد",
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
        box_col.addWidget(self.b_clean_sorted, 0, Qt.AlignmentFlag.AlignCenter)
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

        # step 2: settings, each one a question with explicit answers
        self.event_min = self._spin(2, 1000, Options.event_min)
        self.event_span = self._spin(0, 600, Options.event_span)
        self.event_gap = self._spin(5, 720, Options.event_gap)
        self.nature_min = self._spin(10, 100, int(Options.nature_min * 100))
        self.nature_min.setSuffix(" %")
        self.q_library = ui.Choice(
            "فولدر الناتج فيه صور مترتبة من قبل كده",
            [("auto", "التطبيق يحدد"), ("add", "كمّل على المكتبة"), ("fresh", "اعتبره فولدر جديد")],
            {"add": "الصور الجديدة هتتوزع على نفس الفولدرات الموجودة. الصورة اللي موجودة في المكتبة أصلًا مش هتتنسخ تاني "
                    "وهتفضل في فولدر الصور، والصورة اللي من خروجة ليها فولدر هتروح فولدرها. قراءة المكتبة أول مرة بتاخد وقت.",
             "fresh": "مش هيبص على اللي في فولدر الناتج: ممكن صور تتكرر، وكل خروجة هتتعمل فولدر جديد.",
             "auto": "بعد ما يشوف فولدر الناتج: لو فيه ترتيب سابق يكمّل عليه، ولو فاضي يعتبره فولدر جديد."})
        self.q_events = ui.Choice(
            "الخروجات والرحلات والمناسبات",
            [("auto", "التطبيق يحدد"), ("on", "كل خروجة في فولدر"), ("off", "من غير فولدرات خروجات")],
            {"on": "كل صور وفيديوهات الخروجة هتتلم في فولدر جوه «1 - Events». لو التاريخ معروف الفولدر بياخد التاريخ، ولو مش معروف بياخد اسم زي «خروجة». هتراجعهم واحدة واحدة قبل التنفيذ.",
             "off": "مفيش فولدرات خروجات. كل الصور هتتوزع حسب اللي فيها (أشخاص، طبيعة…).",
             "auto": "بعد التحليل التطبيق يقرر يعمل فولدرات خروجات ولا لأ، ويختار عدد الصور والمدة والفاصل حسب اللي لقاه."},
            extra=ui.sub("الخروجة هي:", self.event_min, "صورة أو أكتر، على مدى", self.event_span,
                         "دقيقة أو أكتر، ومفيش بين صورة واللي بعدها أكتر من", self.event_gap, "دقيقة"),
            extra_for=("on",))
        self.q_smart = ui.Choice(
            "تجميع أذكى للخروجات",
            [("auto", "التطبيق يحدد"), ("on", "شغّال"), ("off", "الوقت بس")],
            {"on": "البرنامج يركز على الناس. لو نفس الأشخاص ظاهرين، أو الصور شبه بعض ومن نفس الخروجة، يلمّها في فولدر "
                   "باسم زي «خروجة» حتى لو التاريخ مش متسجل ومن غير ما يستنى عدد كبير. الصورة اللي فيها ناس ومكانها Other ترجع مع الناس.",
             "off": "الخروجة تتحسب بالوقت والتاريخ المسجّل جوه الصورة بس، زي القواعد اللي فوق.",
             "auto": "بعد ما يشوف التواريخ والوشوش والصور المستلمة، يقرر يشغّل التجميع الأذكى أو يكتفي بالوقت."})
        self.q_place = ui.Choice(
            "اسم فولدر الخروجة",
            [("auto", "التطبيق يحدد"), ("on", "التاريخ والمكان"), ("off", "التاريخ بس")],
            {"on": "لو صور الخروجة متسجل فيها المكان (GPS)، اسم المدينة هيتكتب جنب التاريخ، زي «2026-06-10 Alexandria». "
                   "اللي مفيهاش مكان هتتسمى بالتاريخ بس. المكان بيتعرف من قايمة مدن على الجهاز، من غير إنترنت.",
             "off": "كل خروجة باسم تاريخها بس.",
             "auto": "لو صور كتير فيها مكان، الاسم يبقى التاريخ والمكان. غير كده التاريخ بس."})
        self.q_received = ui.Choice(
            "الصور اللي مش من كاميرتك",
            [("auto", "التطبيق يحدد"), ("on", "افصلها في فولدر"), ("off", "سيبها مع الباقي")],
            {"on": "أي صورة أو فيديو مش متصور بكاميرتك (محفوظ من واتساب أو النت أو تطبيق، أو مبعوتلك من تليفون تاني) "
                   "هيروح «10 - Saved and received». ده بيتعرف من بيانات الملف نفسه مش من اسمه، فما يقدرش يقول "
                   "جاية من أنهي تطبيق. اللي مبعوتلك وتاريخه جوه خروجة بيفضل في الخروجة.",
             "off": "هتتوزع زي أي صورة تانية حسب اللي فيها.",
             "auto": "لو الصور المستلمة كتير، تتفصل في فولدر. لو قليلة، تتوزع مع الباقي."})
        self.q_selfies = ui.Choice(
            "صور السيلفي",
            [("auto", "التطبيق يحدد"), ("off", "وزّعها زي باقي الصور"), ("on", "في فولدر Selfies")],
            {"off": "السيلفي هيتصنف حسب اللي فيه: لوحدك يروح «Me»، مع حد يروح «Two people»، وهكذا.",
             "on": "أي صورة متصورة بالكاميرا الأمامية هتروح «11 - Selfies»، سواء إنت لوحدك أو معاك ناس، "
                   "وبكده مش هتظهر في فولدرات الأشخاص. اللي جوه خروجة بيفضل في الخروجة. "
                   "ده بيتعرف من بيانات الصورة، وبيشتغل على الصور مش الفيديوهات.",
             "auto": "لو السيلفي كتير يتعمل لها فولدر. لو قليلة تتوزع زي باقي الصور."})
        self.q_people = ui.Choice(
            "الصور اللي فيها ناس",
            [("auto", "التطبيق يحدد"), ("on", "قسّمها بعدد الأشخاص"), ("off", "من غير تقسيم")],
            {"on": "3 فولدرات: «2 - One person» و«3 - Two people» و«4 - Group» (تلاتة أو أكتر).",
             "off": "صور الناس مش هتتفصل: هتروح «9 - Other» مع باقي الصور.",
             "auto": "لو التحليل لقى ناس في الصور، يتقسموا بعددهم. لو مفيش وشوش واضحة، من غير تقسيم."})
        self.q_me = ui.Choice(
            "صورك إنت لوحدك",
            [("auto", "التطبيق يحدد"), ("on", "في فولدر Me"), ("names", "أنا وكل شخص سمّيته"), ("off", "مع باقي صور الشخص الواحد")],
            {"on": "فولدر الشخص الواحد هيتقسم: «Me» لصورك و«Others» لصور أي حد تاني لوحده.",
             "names": "زي اللي قبله، وكمان كل شخص سمّيته في صفحة «بحث بالأشخاص» صوره لوحده هتروح فولدر باسمه. "
                      "اللي مش متسمّي يفضل في «Others».",
             "off": "صورك وصور غيرك لوحدهم هيبقوا مع بعض في «2 - One person».",
             "auto": "لو قدر يتعرّف على وشك من الصور، صورك لوحدك تروح فولدر Me. غير كده تفضل مع صور الشخص الواحد."})
        self.q_nature = ui.Choice(
            "صور الطبيعة (سما، شجر، بحر…)",
            [("auto", "التطبيق يحدد"), ("on", "في فولدر Nature"), ("off", "سيبها مع Other")],
            {"on": "أي صورة من غير ناس والبرنامج متأكد إنها منظر طبيعي بالنسبة اللي تحت هتروح «7 - Nature».",
             "off": "صور الطبيعة مش هتتفصل: هتروح «9 - Other».",
             "auto": "الموديل يبص على الصور اللي من غير ناس. لو لقى مناظر واضحة، يعمل فولدر Nature ويختار نسبة التأكد."},
            extra=ui.sub("تتحسب طبيعة لو البرنامج متأكد بنسبة", self.nature_min, "أو أكتر (نسبة أعلى = صور أقل وأدق)"),
            extra_for=("on",))
        self.q_buildings = ui.Choice(
            "صور المباني والمعالم (مسجد، برج، كوبري…)",
            [("auto", "التطبيق يحدد"), ("nature", "مع الطبيعة"), ("own", "في فولدر Buildings"), ("other", "سيبها مع Other")],
            {"nature": "المباني بتتحسب جزء من المنظر: صورة مبنى قدام سما هتروح «7 - Nature».",
             "own": "الصور اللي المبنى واضح فيها هتروح فولدر لوحدها «8 - Buildings»، والطبيعة الصافية تفضل في Nature.",
             "other": "المباني مش بتتحسب: صورة المبنى هتروح «9 - Other»، والطبيعة الصافية بس هي اللي تروح Nature.",
             "auto": "الموديل يعدّ صور المباني. لو كتير تاخد فولدر لوحدها، ولو الطبيعة متقسمة تنضم لها، وغير كده تروح Other."})
        self.q_videos = ui.Choice(
            "الفيديوهات",
            [("auto", "التطبيق يحدد"), ("on", "في فولدر Videos"), ("off", "وزّعها زي الصور")],
            {"on": "كل الفيديوهات اللي بره الخروجات هتروح «5 - Videos».",
             "off": "الفيديو هيتعامل زي الصورة: يتصنف حسب عدد الأشخاص اللي فيه.",
             "auto": "لو الفيديوهات كتير تروح فولدر Videos. لو قليلة تتوزع زي الصور."})
        self.q_dates = ui.Choice(
            "تاريخ الملف على الكمبيوتر",
            [("auto", "التطبيق يحدد"), ("keep", "سيبه زي ما هو"), ("fix", "خليه تاريخ التصوير")],
            {"keep": "تاريخ التعديل اللي ويندوز بيعرضه مش هيتغيّر. (توزيع الصور على السنين بيستعمل تاريخ التصوير "
                     "الحقيقي في الحالتين، ولو مش موجود جوه الصورة بياخده من اسم الملف لو مكتوب فيه.)",
             "fix": "كل ملف هيتختم بتاريخ تصويره، فلما ترتّب في ويندوز بالتاريخ يطلعوا صح حتى لو النسخ كان بوّظ التواريخ. "
                    "اللي تاريخه مش معروف مش بيتلمس. التراجع بيرجّع التاريخ القديم.",
             "auto": "لو تاريخ ويندوز بايظ في صور كتير بسبب النسخ، يتظبط على تاريخ التصوير. غير كده يفضل زي ما هو."})
        self.q_mode = ui.Choice(
            "طريقة التنفيذ",
            [("move", "نقل"), ("copy", "نسخ")],
            {"move": "الملفات هتتنقل من فولدر الصور لفولدر الناتج. الفولدر الأصلي هيفضى، وتقدر تتراجع.",
             "copy": "الملفات هتتنسخ. الفولدر الأصلي يفضل زي ما هو، وهتحتاج مساحة قد حجم الصور."})
        self.choices = (self.q_library, self.q_events, self.q_smart, self.q_place, self.q_received, self.q_selfies, self.q_people, self.q_me, self.q_nature, self.q_buildings,
                        self.q_videos, self.q_dates, self.q_mode)
        self._prefs_ready = False
        self._restore_sort_choices()
        for q in self.choices:
            q.changed.connect(self.settings_changed)
        for sp in (self.event_min, self.event_span, self.event_gap, self.nature_min):
            sp.valueChanged.connect(self._sort_spin_changed)
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 8, 0)
        body_lay.setSpacing(10)
        for q in self.choices:
            body_lay.addWidget(q)
        body_lay.addStretch(1)
        body_lay.insertWidget(0, ui.label("لو اخترت «التطبيق يحدد»، بعد التحليل البرنامج يختار الأنسب من الصور. تقدر تغيّر أي اختيار بإيدك."))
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
        self.load_hint = ui.label("كل ضغطة على «حلّل» بتقرا الفولدر من الأول. تغيير الإعدادات بعد النتيجة بيعيد التقسيم من غير قراءة تانية.")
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
        self.thumbs.files_removed.connect(self.forget_deleted)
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
        saved_where = (ui.load_settings().get("sort_prefs") or {}).get("where")
        if saved_where:
            self.q_where.set_value(saved_where)
        self.q_where.changed.connect(self._save_sort_prefs)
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
        self._restore_sort_folders()
        self._prefs_ready = True
        self._save_sort_prefs()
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
        if self.pages.currentIndex() == self.PAGE_SORT:
            self._refresh_place()

    def to_settings(self):
        if self.check_folders():
            self.refresh_library_question()
            self.go(1)

    def library_root(self) -> Path | None:
        """The output folder, when the user wants this sort added to what it already holds."""
        dst = Path(self.dst.text().strip().strip('"'))
        wants_add = self.q_library.value() == "add" or (
            self.q_library.value() == "auto" and library.looks_like_one(dst))
        if wants_add and self.dst.text().strip() and library.looks_like_one(dst):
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
            self.dst.setText(str(ui.sort_dest_for(self.src.text())))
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
        # Every press reads the folder again. Changing a setting after the
        # result is on screen still re-plans without reading the photos again.
        self.analyze()

    def settings_changed(self):
        """Keep answers that depend on each other honest, then re-plan."""
        people_on = self.q_people.value() in ("on", "auto")
        events_on = self.q_events.value() in ("on", "auto")
        self.q_place.setEnabled(events_on)
        self.q_place.refresh(None if events_on else "مش مستخدم: مفيش فولدرات خروجات أصلًا (السؤال اللي فوق).")
        self.q_smart.setEnabled(events_on)
        self.q_smart.refresh(None if events_on else "مش مستخدم: مفيش فولدرات خروجات أصلًا.")
        self.q_me.setEnabled(people_on)
        self.q_me.refresh(None if people_on else "مش مستخدم: صور الناس مش بتتقسم أصلًا (السؤال اللي فوق).")
        if self.q_nature.value() == "off" and self.q_buildings.value() == "nature":
            self.q_buildings.refresh("الطبيعة نفسها رايحة Other، فالمباني هتروح «9 - Other» معاها. "
                                     "اختار «في فولدر Buildings» لو عايزها لوحدها.")
        else:
            self.q_buildings.refresh()
        self._save_sort_prefs()
        self.replan()

    def _sort_spin_changed(self, *_args):
        self._save_sort_prefs()
        self.replan()

    def _sort_choice_map(self) -> dict:
        return {
            "library": self.q_library, "events": self.q_events, "smart": self.q_smart, "place": self.q_place,
            "received": self.q_received, "selfies": self.q_selfies, "people": self.q_people, "me": self.q_me,
            "nature": self.q_nature, "buildings": self.q_buildings, "videos": self.q_videos,
            "dates": self.q_dates, "mode": self.q_mode,
        }

    def _restore_sort_choices(self):
        prefs = ui.load_settings().get("sort_prefs") or {}
        choices = prefs.get("choices") or {}
        for name, widget in self._sort_choice_map().items():
            if name in choices:
                widget.set_value(str(choices[name]))
        for key, spin in (("event_min", self.event_min), ("event_span", self.event_span),
                          ("event_gap", self.event_gap), ("nature_min", self.nature_min)):
            if key in prefs:
                spin.setValue(int(prefs[key]))
        if "chk_sub" in prefs:
            self.chk_sub.setChecked(bool(prefs["chk_sub"]))

    def _restore_sort_folders(self):
        prefs = ui.load_settings().get("sort_prefs") or {}
        src = str(prefs.get("src") or "").strip()
        dst = str(prefs.get("dst") or "").strip()
        if src and Path(src).is_dir():
            self.src.setText(src)
        if dst:
            self.dst.setText(dst)
            self._auto_dest = ""
        self._refresh_setup()

    def _save_sort_prefs(self, *_args):
        if not getattr(self, "_prefs_ready", False):
            return
        ui.save_setting("sort_prefs", {
            "choices": {name: widget.value() for name, widget in self._sort_choice_map().items()},
            "event_min": self.event_min.value(),
            "event_span": self.event_span.value(),
            "event_gap": self.event_gap.value(),
            "nature_min": self.nature_min.value(),
            "chk_sub": self.chk_sub.isChecked(),
            "where": self.q_where.value() if hasattr(self, "q_where") else "one",
            "src": self.src.text().strip().strip('"'),
            "dst": self.dst.text().strip().strip('"'),
        })

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible() and not self.isMaximized():
            if not getattr(self.settings_tab, "was_reset", False):  # "reset the layout" must not be undone here
                ui.save_setting("window", [self.width(), self.height()])

    PAGE_HOME, PAGE_INVENTORY, PAGE_SEARCH_HUB = 0, 1, 2
    PAGE_SORT, PAGE_CLEAN, PAGE_PEOPLE, PAGE_SEARCH = 3, 4, 5, 6
    PAGE_IMPORT, PAGE_BACKUP, PAGE_SETTINGS, PAGE_MEMORY, PAGE_TRASH, PAGE_SCANS = 7, 8, 9, 10, 11, 12
    PAGE_OF = {
        "sort": 3, "clean": 4, "people": 5, "search": 6, "import": 7, "backup": 8, "settings": 9,
    }
    PAGE_TITLES = {
        1: "جرد وتنظيم", 2: "بحث",
        3: "ترتيب وتقسيم", 4: "جرد وتنظيف", 5: "بحث بالأشخاص", 6: "بحث بالكلام",
        7: "استيراد من التليفون", 8: "فحص النسخة الاحتياطية", 9: "الإعدادات",
        10: "ذاكرة الوشوش",
        11: "سلة المهملات",
        12: "التحليلات السابقة",
    }
    HUB_OF = {
        "sort": 1, "clean": 1, "backup": 1,
        "people": 2, "search": 2,
    }
    PARENT_OF = {
        3: "جرد وتنظيم", 4: "جرد وتنظيم", 8: "جرد وتنظيم",
        5: "بحث", 6: "بحث",
    }
    BACK_TO = {
        0: "رجوع للرئيسية",
        1: "رجوع لجرد وتنظيم",
        2: "رجوع للبحث",
        3: "رجوع للترتيب",
        4: "رجوع للجرد",
        5: "رجوع للأشخاص",
        6: "رجوع للبحث بالكلام",
        7: "رجوع للاستيراد",
        8: "رجوع لفحص النسخة",
        9: "رجوع للإعدادات",
    }
    DOING = {
        1: "اختار أداة واحدة من اللي تحت.",
        2: "اختار طريقة البحث.",
        5: "اختار فولدر، وبعدين وش أو أكتر عشان تشوف صورهم.",
        6: "اختار فولدر، واكتب اللي بتدوّر عليه.",
        7: "وصّل التليفون وانسخ الصور للكمبيوتر.",
        8: "قارن الأصل بالنسخة قبل ما تمسح أي حاجة.",
        9: "غيّر شكل البرنامج ومكان الحفظ الافتراضي.",
        10: "الوشوش القديمة محفوظة هنا. دبل كليك على وش عشان تسمّيه.",
        11: "راجع الصور المحذوفة. رجّع اللي محتاجه، أو أكّد المسح.",
        12: "اختار تحليل سابق عشان ترجع لنتيجته.",
    }
    SORT_DOING = (
        "الخطوة 1 من 3: اختار فولدر الصور. مفيش حاجة هتتنقل.",
        "الخطوة 2 من 3: ظبّط إعدادات الترتيب. لسه مفيش حاجة اتنقلت.",
        "الخطوة 3 من 3: راجع النتيجة، وبعدين نفّذ لو تمام.",
    )
    CLEAN_DOING = (
        "الخطوة 1 من 3: اختار الفولدر اللي هتجرده. مفيش حاجة هتتنقل.",
        "الخطوة 2 من 3: اختار هتدوّر على إيه. لسه مفيش حاجة اتنقلت.",
        "الخطوة 3 من 3: راجع اللي اتعلّم عليه، وبعدين انقل للمراجعة لو تمام.",
    )

    def show_home(self):
        self._trail = [self.PAGE_HOME]
        self.home.refresh()
        self.pages.setCurrentIndex(self.PAGE_HOME)
        self.top_bar.hide()

    def show_page(self, index: int):
        self.pages.setCurrentIndex(index)
        self._refresh_place()
        self.top_bar.show()
        self.b_settings.setVisible(index != self.PAGE_SETTINGS)
        self.b_trash.setVisible(index != self.PAGE_TRASH)

    def _refresh_place(self):
        index = self.pages.currentIndex()
        title = self.PAGE_TITLES.get(index, "")
        parent = self.PARENT_OF.get(index)
        self.page_name.setText(f"{parent}  ›  {title}" if parent else title)
        doing = self.DOING.get(index, "")
        if index == self.PAGE_SORT:
            doing = self.SORT_DOING[self._sort_step()]
        elif index == self.PAGE_CLEAN:
            doing = self.CLEAN_DOING[self._clean_step()]
        elif index == self.PAGE_SEARCH_HUB:
            doing = self.find_page.doing()
        self.where.setText(doing)
        self.where.setVisible(bool(doing))
        prev = self._trail[-2] if len(getattr(self, "_trail", [])) > 1 else self.PAGE_HOME
        self.b_home.setText(self.BACK_TO.get(prev, "رجوع"))

    def _sort_step(self) -> int:
        page = self.flow.currentIndex()
        return 2 if page == 3 else 1 if page == 1 else 0

    def _clean_step(self) -> int:
        page = self.clean_tab.flow.currentIndex()
        return 2 if page == 3 else 1 if page == 1 else 0

    def open_hub(self, key: str):
        page = self.PAGE_INVENTORY if key == "inventory" else self.PAGE_SEARCH_HUB
        self._trail = [self.PAGE_HOME, page]
        self.show_page(page)

    def open_feature(self, key: str):
        if key == "import":
            self.open_import()
            return
        hub = self.HUB_OF[key]
        self._trail = [self.PAGE_HOME, hub, self.PAGE_OF[key]]
        if key == "clean":
            self.clean_tab.offer_sorted(ui.load_settings().get("last_sort_dest") or "")
        self.show_page(self.PAGE_OF[key])

    def open_trash(self):
        here = self.pages.currentIndex()
        if here == self.PAGE_TRASH:
            self.trash_page.refresh()
            return
        self.trash_page.refresh()
        self._trail = [self.PAGE_HOME, self.PAGE_TRASH] if here == self.PAGE_HOME else [
            self.PAGE_HOME, here, self.PAGE_TRASH]
        self.show_page(self.PAGE_TRASH)

    def forget_deleted(self):
        """Drop photos whose files were deleted, then rebuild the sort plan off the window."""
        if not self.assets:
            return
        kept = []
        for asset in self.assets:
            if not asset.primary.path.exists():
                continue
            asset.members = [m for m in asset.members if m.path.exists()]
            kept.append(asset)
        if len(kept) == len(self.assets):
            return
        self.assets = kept
        self.items = [it for it in self.items if it.asset.primary.path.exists()]
        current = self.tree.currentItem()
        keep = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        if current is not None:
            self.show_folder(current)
        self.status.setText("الصورة اتمسحت. التقسيم بيتحدّث.")
        self._replan_later(keep)

    def _replan_later(self, keep=None):
        """Rebuild the plan on a worker so deleting a photo does not freeze the window."""
        self._plan_keep = keep
        if self._plan_job is not None and self._plan_job.isRunning():
            self._plan_again = True
            return
        if self.assets is None:
            return
        self._decide_auto()
        opts = self.options()
        assets = list(self.assets)
        faces = self.face_data
        scenes = self.scene_data
        self._plan_gen += 1
        gen = self._plan_gen

        def work(_progress, _cancelled):
            items = build_plan(assets, faces, opts, scenes)
            events = find_events(assets, opts, faces)
            return items, events

        job = Task(work)
        self._plan_job = job

        def done(result):
            if gen != self._plan_gen:
                return
            if self._plan_again or len(self.assets or []) != len(assets):
                self._plan_again = False
                self._replan_later(self._plan_keep)
                return
            self.items, self.events = result
            self._draw_plan()
            self.select_folder(keep)

        def failed(tb):
            if gen != self._plan_gen:
                return
            self.status.setText("التقسيم ما اتحدّثش بعد الحذف. " + ui.explain(tb))

        job.done.connect(done)
        job.failed.connect(failed)
        job.start()

    def open_memory(self):
        here = self.pages.currentIndex()
        if here == self.PAGE_MEMORY:
            return
        self.memory_page.refresh()
        self._trail = [self.PAGE_HOME, self.PAGE_MEMORY] if here == self.PAGE_HOME else [
            self.PAGE_HOME, here, self.PAGE_MEMORY]
        self.show_page(self.PAGE_MEMORY)

    def open_import(self):
        here = self.pages.currentIndex()
        if here == self.PAGE_IMPORT:
            return
        self._trail = [self.PAGE_HOME, self.PAGE_IMPORT] if here == self.PAGE_HOME else [
            self.PAGE_HOME, here, self.PAGE_IMPORT]
        self.show_page(self.PAGE_IMPORT)

    def open_scans(self):
        here = self.pages.currentIndex()
        if here == self.PAGE_SCANS:
            self.scans_page.reload()
            return
        self.scans_page.reload()
        self._trail = [self.PAGE_HOME, self.PAGE_SCANS] if here == self.PAGE_HOME else [
            self.PAGE_HOME, here, self.PAGE_SCANS]
        self.show_page(self.PAGE_SCANS)

    def open_settings(self):
        here = self.pages.currentIndex()
        if here == self.PAGE_SETTINGS:
            return
        self._trail = [self.PAGE_HOME, self.PAGE_SETTINGS] if here == self.PAGE_HOME else [
            self.PAGE_HOME, here, self.PAGE_SETTINGS]
        self.show_page(self.PAGE_SETTINGS)

    def go_back(self):
        if len(getattr(self, "_trail", [])) <= 1:
            self.show_home()
            return
        self._trail.pop()
        target = self._trail[-1]
        if target == self.PAGE_HOME:
            self.show_home()
        else:
            self.show_page(target)

    def remember(self, kind: str, folder: str = "", dest: str = "", query: str = ""):
        name = recent_ops.folder_name(folder) if folder else recent_ops.KINDS[kind]
        detail = query or recent_ops.folder_name(dest) or folder
        title = f"{recent_ops.KINDS[kind]} — {name}" if folder else recent_ops.KINDS[kind]
        recent_ops.record(kind, title, detail=detail, folder=folder, dest=dest, query=query)
        from home_page import mark_user_photos
        mark_user_photos()
        self.home.refresh()

    def open_saved_scan(self, folder: str, dest: str):
        """Open an old scan on the result step, then load its photos there."""
        if not self.check_folders():
            return
        self._plan_gen += 1
        self._plan_again = False
        self.assets = None
        self.items = []
        self.events = []
        self.tree.clear()
        self.thumbs.clear()
        self.b_apply.setEnabled(False)
        self.rejected.clear()
        self.event_names.clear()
        self.places.clear()
        self.go(2)
        self.status.setText("بيحمّل نتيجة التحليل والصور…")
        lib_root = self.library_root()
        want_scene = self._want_scene()
        recursive = self.chk_sub.isChecked()
        choices = {name: widget.value() for name, widget in self._sort_choice_map().items()}
        spins = {
            "event_min": self.event_min.value(),
            "event_span": self.event_span.value(),
            "event_gap": self.event_gap.value(),
            "nature_min": self.nature_min.value(),
        }
        library_sorted = bool(self.dst.text().strip()) and library.looks_like_one(Path(self.dst.text().strip().strip('"')))
        scene_skipped = self._scene_skipped
        src = Path(folder)

        def work(progress, cancelled):
            progress("بيحمّل نتيجة التحليل…", 0, 3)
            saved = scan_store.load(folder, dest) if folder else None
            if saved is None:
                progress("بيقرا الصور…", 1, 3)
                assets = scan(src, recursive=recursive)
                photos = [a.primary.path for a in assets
                          if a.kind in ("image", "video") and not a.primary.is_screenshot]
                found = faces.detect_many(photos, cancelled=cancelled, refresh=False)
                scenes = {}
                if want_scene and vision.ready("images") and not cancelled():
                    empty = [p for p in photos if p.suffix.lower() not in faces._scan.VIDEO_EXTS
                             and faces.count_people(found.get(p)) == 0]
                    scenes = scene.measure_many(empty, cancelled=cancelled)
                extras = clean.extra_copies(assets, cancelled=cancelled) if not cancelled() else frozenset()
                already = frozenset()
                recursive_used = recursive
            else:
                assets, found, scenes = saved["assets"], saved["faces"], saved["scenes"]
                extras, already = saved["extras"], saved["already"]
                recursive_used = saved["recursive"]
                from organizer.scan import refresh_dates
                refresh_dates(assets)
                if want_scene and not scenes and vision.ready("images") and not cancelled():
                    photos = [a.primary.path for a in assets
                              if a.kind == "image" and not a.primary.is_screenshot
                              and faces.count_people(found.get(a.primary.path)) == 0]
                    scenes = scene.measure_many(photos, cancelled=cancelled)
            lib = None
            if lib_root is not None and not cancelled():
                progress("بيقرا المكتبة…", 2, 3)
                lib = library.load(lib_root, cancelled=cancelled)
                if saved is None:
                    seen = set()
                    for asset in assets:
                        if lib.has(asset.primary.path):
                            seen.add(asset.primary.path)
                    lib.save()
                    already = frozenset(seen)
            from organizer.decide import decide
            decision = decide(
                assets, found, scenes, choices, spins,
                scene_ready=bool(scenes) and not scene_skipped,
                library_sorted=library_sorted,
            )
            resolved = decision["choices"]
            numbers = decision["numbers"]
            buildings = resolved.get("buildings", "other")
            opts = Options(
                event_min=numbers["event_min"] if choices.get("events") == "auto" else spins["event_min"],
                event_span=numbers["event_span"] if choices.get("events") == "auto" else spins["event_span"],
                event_gap=numbers["event_gap"] if choices.get("events") == "auto" else spins["event_gap"],
                separate_videos=resolved.get("videos") == "on",
                split_me=resolved.get("me") in ("on", "names"),
                named_people=people.load_names() if resolved.get("me") == "names" else [],
                split_nature=resolved.get("nature") == "on",
                nature_min=(numbers["nature_min"] if choices.get("nature") == "auto" else spins["nature_min"]) / 100,
                buildings=buildings if buildings != "auto" else "other",
                rejected_events=frozenset(self.rejected),
                event_names=dict(self.event_names),
                use_events=resolved.get("events") == "on",
                smart_events=resolved.get("smart") == "on",
                split_people=resolved.get("people") == "on",
                library=lib,
                already_there=already,
                duplicate_extras=extras,
                split_received=resolved.get("received") == "on",
                split_selfies=resolved.get("selfies") == "on",
                name_places=resolved.get("place") == "on",
            )
            progress("بيجهّز النتيجة…", 3, 3)
            items = build_plan(assets, found, opts, scenes)
            events = find_events(assets, opts, found)
            return assets, found, scenes, extras, already, lib, recursive_used, items, events, cancelled(), decision

        def finished(result):
            assets, found, scenes, extras, already, lib, recursive_used, items, events, was_cancelled, decision = result
            self.auto_decision = decision
            self.auto_note = decision.get("note") or ""
            if was_cancelled or not assets:
                self.status.setText("التحميل اتوقف." if was_cancelled else "الفولدر ده مفيش فيه صور.")
                return
            self.chk_sub.setChecked(recursive_used)
            self.assets, self.face_data, self.scene_data = assets, found, scenes
            self.duplicate_extras, self.already = extras, already
            self.library, self.analyzed_lib = lib, lib_root
            self.analyzed_src = self.src.text().strip()
            self.items, self.events = items, events
            self._draw_plan()
            self._show_first_folder()
            if saved_missing:
                scan_store.save(self.analyzed_src, dest, assets, found, scenes, extras, already, recursive_used)

        saved_missing = not scan_store.kept(folder, dest)
        self.task = Task(work)
        self.task.progress.connect(lambda text, done, total: self.status.setText(f"{text}  {done} / {total}"))
        self.task.done.connect(finished)
        self.task.failed.connect(self.on_failed)
        self.task.start()

    def reopen_recent(self, op: dict):
        kind = op.get("kind")
        folder = op.get("folder") or ""
        dest = op.get("dest") or ""
        query = op.get("query") or ""
        if kind == "sort":
            if folder and not Path(folder).is_dir():
                QMessageBox.information(self, "الفولدر مش موجود",
                                        "فولدر التحليل ده مش موجود دلوقتي. اختار فولدر تاني لو عايز تكمّل.")
                return
            if folder:
                self.src.setText(folder)
            if dest:
                self.dst.setText(dest)
            self.open_feature("sort")
            self.open_saved_scan(folder, dest)
        elif kind == "clean":
            if folder:
                self.clean_tab.folder.setText(folder)
            self.open_feature("clean")
        elif kind == "people":
            self.open_hub("search")
            if folder:
                self.find_page.open_folder(folder, kind="people")
        elif kind == "search":
            self.open_hub("search")
            if folder:
                self.find_page.open_folder(folder, query=query, kind="things")
        elif kind == "import":
            self.open_feature("import")
        elif kind == "backup":
            if folder:
                self.backup_tab.source.setText(folder)
            if dest:
                self.backup_tab.backup.setText(dest)
            self.open_feature("backup")

    def clean_sorted(self):
        dest = self._sorted_dest or ui.load_settings().get("last_sort_dest") or ""
        if dest:
            self.clean_tab.use_folder(dest)
            self.open_feature("clean")

    def sort_folder(self, folder: str):
        """Jump to the sorting page with *folder* already filled in (used after an import)."""
        self.src.setText(folder)
        self.places.clear()
        self.dst.setText("")
        self.assets = None
        self.items = []
        self.open_feature("sort")
        self.to_settings()

    def toggle_theme(self):
        self.set_theme("light" if ui.mode == "dark" else "dark")

    def set_theme(self, new: str):
        if new == ui.mode:
            return
        ui.save_setting("theme", new)
        ui.apply_theme(QApplication.instance(), new)
        self.centralWidget().update()
        self.refresh_icons()

    def refresh_icons(self):
        self.b_settings.setIcon(ui.glyph_icon(ui.ICON_SETTINGS, 20))
        self.b_trash.setIcon(ui.glyph_icon(ui.ICON_TRASH, 20))
        self.b_home.setIcon(ui.glyph_icon(ui.ICON_BACK, 16))
        self.home.refresh_icons()
        self.inventory_hub.refresh_icons()
        self.settings_tab.refresh_icons()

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

    def _refresh_setup(self):
        ready = Path(self.src.text().strip().strip('"')).is_dir() if self.src.text().strip() else False
        self.b_next.setEnabled(ready)
        if hasattr(self, "save_box"):
            self.save_box.setVisible(True)
            self.dst_err.setVisible(bool(self.dst_err.text()))
        if not self.dst.text().strip() or self.dst.text().strip() == getattr(self, "_auto_dest", ""):
            self._auto_dest = str(ui.sort_dest_for(self.src.text() if ready else ""))
            self.dst.setText(self._auto_dest)

    def pick_into(self, edit: QLineEdit):
        folder = QFileDialog.getExistingDirectory(self, "اختيار فولدر", edit.text())
        if folder:
            edit.setText(str(Path(folder)))
        return folder

    def pick_source(self):
        if self.pick_into(self.src):
            self.dst.setText(str(ui.sort_dest_for(self.src.text())))
            self.assets = None
            self.duplicate_extras = frozenset()
            self.items = []
            self.events = []
            self.rejected.clear()
            self.event_names.clear()
            self.tree.clear()
            self.thumbs.clear()
            self.b_apply.setEnabled(False)

    def _want_scene(self) -> bool:
        if self._scene_skipped:
            return False
        return self.q_nature.value() in ("on", "auto") or self.q_buildings.value() in ("own", "auto")

    def _decide_auto(self):
        """After the scan values exist, resolve every setting left on auto."""
        if self.assets is None:
            return
        from organizer.decide import decide

        choices = {name: widget.value() for name, widget in self._sort_choice_map().items()}
        spins = {
            "event_min": self.event_min.value(),
            "event_span": self.event_span.value(),
            "event_gap": self.event_gap.value(),
            "nature_min": self.nature_min.value(),
        }
        dst = Path(self.dst.text().strip().strip('"')) if self.dst.text().strip() else None
        library_sorted = bool(dst) and library.looks_like_one(dst)
        self.auto_decision = decide(
            self.assets, self.face_data, self.scene_data, choices, spins,
            scene_ready=bool(self.scene_data) and not self._scene_skipped,
            library_sorted=library_sorted,
        )
        self.auto_note = self.auto_decision.get("note") or ""

    def _resolved(self, key: str, fallback: str) -> str:
        widget = self._sort_choice_map()[key]
        if widget.value() != "auto":
            return widget.value()
        chosen = (self.auto_decision.get("choices") or {}).get(key)
        return chosen or fallback

    def _resolved_number(self, key: str, spin) -> int:
        source = "events" if key != "nature_min" else "nature"
        if self._sort_choice_map()[source].value() != "auto":
            return spin.value()
        numbers = self.auto_decision.get("numbers") or {}
        return int(numbers.get(key, spin.value()))

    def options(self) -> Options:
        me = self._resolved("me", "off")
        buildings = self._resolved("buildings", "other")
        if buildings == "auto":
            buildings = "other"
        return Options(
            event_min=self._resolved_number("event_min", self.event_min),
            event_span=self._resolved_number("event_span", self.event_span),
            event_gap=self._resolved_number("event_gap", self.event_gap),
            separate_videos=self._resolved("videos", "off") == "on",
            split_me=me in ("on", "names"),
            named_people=people.load_names() if me == "names" else [],
            split_nature=self._resolved("nature", "off") == "on",
            nature_min=self._resolved_number("nature_min", self.nature_min) / 100,
            buildings=buildings,
            rejected_events=frozenset(self.rejected),
            event_names=dict(self.event_names),
            use_events=self._resolved("events", "on") == "on",
            smart_events=self._resolved("smart", "on") == "on",
            split_people=self._resolved("people", "on") == "on",
            library=self.library if self.library_root() is not None and self.analyzed_lib == self.library_root() else None,
            already_there=self.already if self.library_root() is not None and self.analyzed_lib == self.library_root() else frozenset(),
            duplicate_extras=self.duplicate_extras,
            split_received=self._resolved("received", "off") == "on",
            split_selfies=self._resolved("selfies", "off") == "on",
            name_places=self._resolved("place", "off") == "on",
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
        self.b_home.setEnabled(not busy)
        self.b_settings.setEnabled(not busy)
        self.home.setEnabled(not busy)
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

    def analyze(self, refresh: bool = True):
        if not self.check_folders():
            return
        self._plan_gen += 1
        self._plan_again = False
        src = Path(self.src.text().strip().strip('"'))
        lib_root = self.library_root()
        self._scene_skipped = False
        want_scene = self._want_scene()
        if want_scene and not vision.ready("images"):
            answer = self.ask_for_model()
            if answer is None:
                return
            if answer == "skip":
                if self.q_nature.value() == "on":
                    self.q_nature.seg.buttons["off"].click()
                if self.q_buildings.value() == "own":
                    self.q_buildings.seg.buttons["other"].click()
                self._scene_skipped = True
                want_scene = False

        def work(progress, cancelled):
            assets = scan(src, recursive=self.chk_sub.isChecked(),
                          progress=lambda d, n: progress("قراءة التواريخ…", d, n))
            photos = [a.primary.path for a in assets
                      if a.kind in ("image", "video") and not a.primary.is_screenshot]
            found = faces.detect_many(
                photos, progress=lambda d, n: progress("البحث عن الأشخاص في الصور…", d, n),
                cancelled=cancelled, refresh=refresh)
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
            extras = frozenset()
            if not cancelled():
                extras = clean.extra_copies(
                    assets, progress=lambda _label, d, n: progress("بدوّر على الصور المكررة…", d, n),
                    cancelled=cancelled)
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
            return assets, found, scenes, cancelled(), lib, already, extras

        def finished(result):
            assets, found, scenes, was_cancelled, lib, already, extras = result
            if was_cancelled:
                self.status.setText("اتوقف. اللي اتحلل محفوظ، اضغط تحليل تاني للتكملة.")
                return
            if not assets:
                self.go(0)
                self.src_err.fail("الفولدر ده مفيش فيه صور ولا فيديوهات."
                                  + ("" if self.chk_sub.isChecked() else " جرّب تعلّم على «وكل الفولدرات اللي تحته»."))
                return
            self.assets, self.face_data, self.scene_data = assets, found, scenes
            self.library, self.already, self.analyzed_lib = lib, already, lib_root
            self.duplicate_extras = extras
            self.rejected.clear()
            self.event_names.clear()
            self.places.clear()
            self.analyzed_src = self.src.text().strip()
            self._save_sort_prefs()
            self._decide_auto()
            self.replan()
            dest = self.dst.text().strip().strip('"')
            self.remember("sort", self.analyzed_src, dest=dest)
            scan_store.save(self.analyzed_src, dest, self.assets, self.face_data, self.scene_data,
                            self.duplicate_extras, self.already, self.chk_sub.isChecked())
            self.go(2)

        self.run_task(work, finished)

    def replan(self):
        if self.assets is None:
            return
        self._plan_gen += 1
        self._plan_again = False
        self._decide_auto()
        opts = self.options()
        self.items = build_plan(self.assets, self.face_data, opts, self.scene_data)
        self.events = find_events(self.assets, opts, self.face_data)
        self._draw_plan()

    def _draw_plan(self):
        opts = self.options()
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
            f"وكليك يمين لتسميتها. مفيش حاجة اتنقلت لسه."
            + (f" النسخ الزيادة ({len(opts.duplicate_extras)}) هتروح فولدر Duplicates، واتسمّت من 1 لـ {len(opts.duplicate_extras)}."
               if opts.duplicate_extras else "")
            + ((" " + self.auto_note) if self.auto_note else "")
            + self.library_note(opts))
        self.b_apply.setEnabled(True)

    def _show_first_folder(self):
        """Open the first result folder so its photos appear in the grid."""
        if self.tree.topLevelItemCount() == 0:
            return
        year = self.tree.topLevelItem(0)
        year.setExpanded(True)
        node = year.child(0) if year.childCount() else year
        self.tree.setCurrentItem(node)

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
                elif it.asset.kind == "image":
                    reader = QImageReader(str(p))
                    reader.setAutoTransform(True)
                    reader.setScaledSize(QSize(160, 160))
                    image = reader.read()
                    if not image.isNull():
                        icon = QIcon(QPixmap.fromImage(image))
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
        fix_dates = self._resolved("dates", "keep") == "fix"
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
            self.places.clear()
            self.items = []
            self.assets = None
            self.b_apply.setEnabled(False)
            self.tree.clear()
            self.thumbs.clear()
            self.go(0)
            self.remember("sort", self.src.text().strip().strip('"'), dest=dst)
            self._sorted_dest = dst
            ui.save_setting("last_sort_dest", dst)
            self.b_clean_sorted.show()
            self.status.setText(f"تم التنفيذ. الصور دلوقتي في فولدر الناتج. تقدر تجرده من الزرار اللي تحت. سجل العملية: {log_path.name}")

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
        self.find_page.stop()
        self.people_tab.stop()
        self.search_tab.stop()
        self.import_tab.stop()
        self.backup_tab.stop()
        self.settings_tab.stop()
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)
        self._save_sort_prefs()
        event.accept()
=======
        self.setWindowTitle("File Management Dashboard")
        self.setGeometry(100, 100, 800, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)

        common_group = QGroupBox("Common Settings")
        common_layout = QVBoxLayout()
        self.source_folder = QLineEdit()
        btn_source = QPushButton("Select Source Folder")
        btn_source.clicked.connect(lambda: self.select_folder(self.source_folder))
        common_layout.addWidget(QLabel("Source Folder:"))
        common_layout.addWidget(self.source_folder)
        common_layout.addWidget(btn_source)
        common_group.setLayout(common_layout)
        main_layout.addWidget(common_group)

        selector_layout = QHBoxLayout()
        selector_layout.addWidget(QLabel("Select Tool:"))
        self.tool_selector = QComboBox()
        self.tool_selector.addItems([
            "Gender Filter",
            "Paper Filter",
            "Move by Color",
            "OCR Move",
            "Move by Date",
            "Deduplication",
            "PDF Duplicates",
            "Folder Compare"
        ])
        self.tool_selector.currentIndexChanged.connect(self.update_tool_fields)
        selector_layout.addWidget(self.tool_selector)
        main_layout.addLayout(selector_layout)

        self.tool_stack = QStackedWidget()
        main_layout.addWidget(self.tool_stack)

        self.add_gender_filter_widget()
        self.add_paper_filter_widget()
        self.add_color_move_widget()
        self.add_ocr_move_widget()
        self.add_date_move_widget()
        self.add_deduplication_widget()
        self.add_pdf_duplicates_widget()
        self.add_folder_compare_widget()

        self.btn_run = QPushButton("Run Selected Tool")
        self.btn_run.clicked.connect(self.run_selected_tool)
        main_layout.addWidget(self.btn_run)

    def update_tool_fields(self, index):
        self.tool_stack.setCurrentIndex(index)

    def add_gender_filter_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.gender_men = QLineEdit()
        self.gender_women = QLineEdit()
        btn_men = QPushButton("Select Men Folder")
        btn_men.clicked.connect(lambda: self.select_folder(self.gender_men))
        btn_women = QPushButton("Select Women Folder")
        btn_women.clicked.connect(lambda: self.select_folder(self.gender_women))
        layout.addWidget(QLabel("Men Folder:"))
        layout.addWidget(self.gender_men)
        layout.addWidget(btn_men)
        layout.addWidget(QLabel("Women Folder:"))
        layout.addWidget(self.gender_women)
        layout.addWidget(btn_women)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_paper_filter_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.paper_paper = QLineEdit()
        btn_paper = QPushButton("Select Paper Folder")
        btn_paper.clicked.connect(lambda: self.select_folder(self.paper_paper))
        layout.addWidget(QLabel("Paper Folder:"))
        layout.addWidget(self.paper_paper)
        layout.addWidget(btn_paper)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_color_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.color_target = QLineEdit()
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.color_target))
        self.color_color = QLabel("Target Color: (0,0,0)")
        self.color_color.setStyleSheet("background-color: rgb(0,0,0); color: white;")
        btn_color = QPushButton("Choose Color")
        btn_color.clicked.connect(self.choose_color)
        self.color_delta = QSpinBox()
        self.color_delta.setRange(0, 255)
        self.color_delta.setValue(15)
        self.color_threshold = QSpinBox()
        self.color_threshold.setRange(0, 100)
        self.color_threshold.setValue(50)
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.color_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Target Color:"))
        layout.addWidget(self.color_color)
        layout.addWidget(btn_color)
        layout.addWidget(QLabel("Color Delta:"))
        layout.addWidget(self.color_delta)
        layout.addWidget(QLabel("Percentage Threshold:"))
        layout.addWidget(self.color_threshold)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)
        self.target_color = (0, 0, 0)

    def choose_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.target_color = (color.red(), color.green(), color.blue())
            self.color_color.setText(f"Target Color: {self.target_color}")
            self.color_color.setStyleSheet(f"background-color: rgb{self.target_color}; color: white;")

    def add_ocr_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.ocr_dest = QLineEdit()
        btn_dest = QPushButton("Select Destination Folder")
        btn_dest.clicked.connect(lambda: self.select_folder(self.ocr_dest))
        self.ocr_titles = QLineEdit()
        layout.addWidget(QLabel("Destination Folder:"))
        layout.addWidget(self.ocr_dest)
        layout.addWidget(btn_dest)
        layout.addWidget(QLabel("Search Titles (comma-separated):"))
        layout.addWidget(self.ocr_titles)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_date_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.addWidget(QLabel("No additional settings needed. Files will be moved to year-based subfolders in source."))
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_deduplication_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.dedupe_type = QGroupBox("Deduplication Type")
        type_layout = QVBoxLayout()
        self.radio_split = QRadioButton("Split: Keep best in best folder, duplicates in duplicates folder")
        self.radio_temp = QRadioButton("To Temp: Keep best in source, move duplicates to temp folder")
        self.radio_split.setChecked(True)
        type_layout.addWidget(self.radio_split)
        type_layout.addWidget(self.radio_temp)
        self.dedupe_type.setLayout(type_layout)

        self.dedupe_best = QLineEdit()
        self.dedupe_dupes = QLineEdit()
        self.dedupe_temp = QLineEdit()
        btn_best = QPushButton("Select Best Folder")
        btn_best.clicked.connect(lambda: self.select_folder(self.dedupe_best))
        btn_dupes = QPushButton("Select Duplicates Folder")
        btn_dupes.clicked.connect(lambda: self.select_folder(self.dedupe_dupes))
        btn_temp = QPushButton("Select Temp Folder")
        btn_temp.clicked.connect(lambda: self.select_folder(self.dedupe_temp))

        self.split_options = QWidget()
        split_layout = QVBoxLayout()
        split_layout.addWidget(QLabel("Best Folder:"))
        split_layout.addWidget(self.dedupe_best)
        split_layout.addWidget(btn_best)
        split_layout.addWidget(QLabel("Duplicates Folder:"))
        split_layout.addWidget(self.dedupe_dupes)
        split_layout.addWidget(btn_dupes)
        self.split_options.setLayout(split_layout)

        self.temp_options = QWidget()
        temp_layout = QVBoxLayout()
        temp_layout.addWidget(QLabel("Temp Folder:"))
        temp_layout.addWidget(self.dedupe_temp)
        temp_layout.addWidget(btn_temp)
        self.temp_options.setLayout(temp_layout)
        self.temp_options.setVisible(False)

        self.radio_split.toggled.connect(self.update_dedupe_options)
        self.radio_temp.toggled.connect(self.update_dedupe_options)

        layout.addWidget(self.dedupe_type)
        layout.addWidget(self.split_options)
        layout.addWidget(self.temp_options)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def update_dedupe_options(self):
        if self.radio_split.isChecked():
            self.split_options.setVisible(True)
            self.temp_options.setVisible(False)
        else:
            self.split_options.setVisible(False)
            self.temp_options.setVisible(True)

    def add_pdf_duplicates_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.pdf_target = QLineEdit()
        self.pdf_dup = QLineEdit()
        self.pdf_log = QLineEdit()
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.pdf_target))
        btn_dup = QPushButton("Select Duplicate Folder")
        btn_dup.clicked.connect(lambda: self.select_folder(self.pdf_dup))
        btn_log = QPushButton("Select Log File")
        btn_log.clicked.connect(lambda: self.select_file(self.pdf_log))
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.pdf_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Duplicate Folder:"))
        layout.addWidget(self.pdf_dup)
        layout.addWidget(btn_dup)
        layout.addWidget(QLabel("Log File:"))
        layout.addWidget(self.pdf_log)
        layout.addWidget(btn_log)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_folder_compare_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.comp_target = QLineEdit()
        self.comp_dup = QLineEdit()
        self.comp_log = QLineEdit()
        self.comp_threshold = QSpinBox()
        self.comp_threshold.setRange(0, 100)
        self.comp_threshold.setValue(5)
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.comp_target))
        btn_dup = QPushButton("Select Duplicate Folder")
        btn_dup.clicked.connect(lambda: self.select_folder(self.comp_dup))
        btn_log = QPushButton("Select Log File")
        btn_log.clicked.connect(lambda: self.select_file(self.comp_log))
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.comp_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Duplicate Folder:"))
        layout.addWidget(self.comp_dup)
        layout.addWidget(btn_dup)
        layout.addWidget(QLabel("Log File:"))
        layout.addWidget(self.comp_log)
        layout.addWidget(btn_log)
        layout.addWidget(QLabel("Hash Distance Threshold:"))
        layout.addWidget(self.comp_threshold)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def run_selected_tool(self):
        tool = self.tool_selector.currentText()
        source = self.source_folder.text().strip()
        if not source:
            QMessageBox.warning(self, "Error", "Please select source folder.")
            return

        params = {'source': source}

        if tool == "Gender Filter":
            men = self.gender_men.text().strip()
            women = self.gender_women.text().strip()
            if not (men and women):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['men'] = men
            params['women'] = women

        elif tool == "Paper Filter":
            paper = self.paper_paper.text().strip()
            if not paper:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['paper'] = paper

        elif tool == "Move by Color":
            target = self.color_target.text().strip()
            if not target:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['color'] = self.target_color
            params['delta'] = self.color_delta.value()
            params['threshold'] = self.color_threshold.value()

        elif tool == "OCR Move":
            dest = self.ocr_dest.text().strip()
            titles_str = self.ocr_titles.text().strip()
            titles = [t.strip() for t in titles_str.split(',') if t.strip()]
            if not (dest and titles):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['dest'] = dest
            params['titles'] = titles

        elif tool == "Move by Date":
            pass

        elif tool == "Deduplication":
            if self.radio_split.isChecked():
                best = self.dedupe_best.text().strip()
                dupes = self.dedupe_dupes.text().strip()
                if not (best and dupes):
                    QMessageBox.warning(self, "Error", "Please fill all fields.")
                    return
                params['dedupe_type'] = 'split'
                params['best'] = best
                params['dupes'] = dupes
            else:
                temp = self.dedupe_temp.text().strip()
                if not temp:
                    QMessageBox.warning(self, "Error", "Please fill all fields.")
                    return
                params['dedupe_type'] = 'temp'
                params['temp'] = temp

        elif tool == "PDF Duplicates":
            target = self.pdf_target.text().strip()
            dup = self.pdf_dup.text().strip()
            log = self.pdf_log.text().strip()
            if not (target and dup and log):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['dup'] = dup
            params['log'] = log

        elif tool == "Folder Compare":
            target = self.comp_target.text().strip()
            dup = self.comp_dup.text().strip()
            log = self.comp_log.text().strip()
            threshold = self.comp_threshold.value()
            if not (target and dup and log):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['dup'] = dup
            params['log'] = log
            params['threshold'] = threshold

        self.btn_run.setEnabled(False)

        dialog = ProgressDialog(self)
        worker = Worker(tool, params)
        worker.log_signal.connect(dialog.append_log)
        worker.finished_signal.connect(dialog.on_finished)

        dialog.exec()

        self.btn_run.setEnabled(True)

    def select_folder(self, line_edit):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            line_edit.setText(folder)

    def select_file(self, line_edit):
        file, _ = QFileDialog.getSaveFileName(self, "Select File", "", "Text Files (*.txt)")
        if file:
            line_edit.setText(file)
>>>>>>> caa09ff865db347f0d6c86e17e21fd86542b4e6d


if __name__ == "__main__":
    app = QApplication(sys.argv)
<<<<<<< HEAD
    apply_theme(app)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
=======
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
>>>>>>> caa09ff865db347f0d6c86e17e21fd86542b4e6d

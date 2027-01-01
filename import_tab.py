"""The "import from iPhone" page: find the phone, pick months, copy them to a folder."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import iphone, link

FOLDERS = Qt.ItemDataRole.UserRole


def mb(n: int) -> str:
    return f"{n / 1e9:.2f} جيجا" if n >= 1e9 else f"{n / 1e6:.0f} ميجا"


class ImportTab(QWidget):
    sort_requested = Signal(str)  # the folder the photos were imported into
    worked = Signal(str)  # folder the photos were copied into
    step_changed = Signal(int)
    album_received = Signal(str, object)  # from the web server's thread
    phone_visited = Signal()

    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        self.came_from = 0
        self.dest: Path | None = None
        self.network: link.OwnNetwork | None = None
        self.server: link.Server | None = None
        self.albums: dict[str, list[dict]] = {}
        self.album_received.connect(self.add_album)
        self.link_started = 0.0
        self.link_timer = QTimer(self)
        self.link_timer.setInterval(1000)
        self.link_timer.timeout.connect(self.watch_link)

        outer = ui.page_layout(self)
        outer.addWidget(ui.header(
            "استيراد من التليفون",
            "بينسخ الصور والفيديوهات من التليفون للكمبيوتر، على 3 خطوات. مفيش حاجة بتتمسح من التليفون إلا لو اخترت النقل بنفسك."))
        self.steps = ui.Steps(["التليفون", "أستورد إيه", "النتيجة"])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1: find the phone
        self.b_find = ui.kind(QPushButton("دوّر على التليفون"), "primary")
        self.b_find.clicked.connect(self.find)
        self.find_err = ui.label("", "fieldError")
        self.find_err.hide()
        nav1 = QHBoxLayout()
        nav1.addStretch(1)
        nav1.addWidget(self.b_find)
        nav1.addStretch(1)
        step1 = QWidget()
        step1.setObjectName("plain")
        lay1 = QVBoxLayout(step1)
        lay1.setContentsMargins(0, 6, 0, 0)
        lay1.setSpacing(12)
        lay1.addWidget(ui.card(
            ui.label("جهّز التليفون الأول:", "ask"),
            ui.label("1.  وصّل التليفون (آيفون أو أندرويد) بالكمبيوتر بالكابل.", "plainText"),
            ui.label("2.  افتح قفل الشاشة وسيبها مفتوحة طول النسخ.", "plainText"),
            ui.label("3.  آيفون: لو طلعت رسالة «Trust This Computer» أو «Allow»، وافق.", "plainText"),
            ui.label("     أندرويد: انزل بالإشعارات، دوس على إشعار USB، واختار «File transfer / نقل الملفات».", "plainText"),
            ui.label("كارت الميموري مش بيتقرا؛ الاستيراد من ذاكرة التليفون نفسها.", "plainText"),
            ui.label("نصيحة للآيفون: لو النسخ بيقطع، غيّر على التليفون Settings ← Photos ← Transfer to Mac or PC "
                     "إلى «Keep Originals». الصور اللي أصلها على iCloud بس ومش متنزّلة على التليفون مش هتظهر."),
            self.find_err))
        lay1.addLayout(nav1)
        lay1.addStretch(1)
        self.flow.addWidget(step1)

        # step 2: which months, and where to
        self.phone_name = ui.label("", "ask")
        self.months = QListWidget()
        self.months.itemChanged.connect(self.update_count)
        b_all = ui.kind(QPushButton("علّم الكل"), "quiet")
        b_none = ui.kind(QPushButton("شيل الكل"), "quiet")
        b_all.clicked.connect(lambda: self.tick_all(True))
        b_none.clicked.connect(lambda: self.tick_all(False))
        self.count = ui.label("", "outcome")
        self.months_err = ui.label("", "fieldError")
        self.months_err.hide()
        pick_row = QHBoxLayout()
        pick_row.addWidget(b_all)
        pick_row.addWidget(b_none)
        pick_row.addSpacing(10)
        pick_row.addWidget(self.count, 1)

        self.folder = QLineEdit()
        self.folder.setPlaceholderText("الفولدر اللي الصور هتتنسخ فيه (لو مش موجود البرنامج هيعمله)")
        self.folder_err = ui.FieldError(self.folder)
        self.folder.returnPressed.connect(self.start)
        ui.browse(self.folder, self.pick)
        dest_row = QHBoxLayout()
        dest_row.setSpacing(10)
        dest_row.addWidget(ui.row_label("فولدر الحفظ"))
        dest_row.addWidget(self.folder, 1)

        self.q_mode = ui.Choice(
            "بعد النسخ",
            [("copy", "سيبها على التليفون"), ("move", "امسحها من التليفون")],
            {"copy": "نسخ بس. الصور هتفضل على التليفون زي ما هي.",
             "move": "نقل: أي صورة اتنسخت كاملة واتأكدنا من حجمها هتتمسح من التليفون. "
                     "المسح نهائي: مش بتروح Recently Deleted ومفيش تراجع. اللي ما اتنسخش بيفضل على التليفون."})
        self.q_mode.changed.connect(self.mode_changed)
        self.move_warn = ui.label(
            "⚠  تحذير: النقل من التليفون عملية مش عكسية. الصور اللي هتتمسح من التليفون مش هترجع مكانها عليه تاني، "
            "لا من البرنامج ولا من Recently Deleted. النسخة اللي على الكمبيوتر هتبقى الوحيدة.", "warnBox")
        self.move_warn.hide()
        # the other way to choose what to import: albums picked on the phone
        self.q_how = ui.Choice(
            "أستورد إزاي",
            [("months", "بالشهور"), ("albums", "بالألبومات")],
            {"months": "كل صور الشهور اللي تعلّم عليها، في فولدر واحد.",
             "albums": "الآيفون مش بيعرض الألبومات على الكابل، فهتختار صور الألبوم من التليفون نفسه. "
                       "كل ألبوم هيتنسخ في فولدر باسمه."})
        self.q_how.changed.connect(self.how_changed)
        self.b_link = ui.kind(QPushButton("اعمل الشبكة واعرض الكودين"), "primary")
        self.b_link.clicked.connect(self.start_link)
        self.qr_wifi, self.qr_page = QLabel(), QLabel()
        self.cap_wifi, self.cap_page = ui.label("", "plainText"), ui.label("", "plainText")
        codes = QHBoxLayout()
        codes.setSpacing(24)
        self.code_boxes = []
        for picture, caption in ((self.qr_wifi, self.cap_wifi), (self.qr_page, self.cap_page)):
            box = QWidget()
            col = QVBoxLayout(box)
            col.setContentsMargins(0, 0, 0, 0)
            picture.setFixedSize(190, 190)
            picture.setScaledContents(True)
            caption.setFixedWidth(230)
            col.addWidget(picture, 0, Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(caption)
            box.hide()
            self.code_boxes.append(box)
            codes.addWidget(box)
        codes.addStretch(1)
        self.link_status = ui.label("", "outcome")
        self.album_list = QListWidget()
        self.album_list.setMaximumHeight(120)
        b_drop = ui.kind(QPushButton("شيل الألبوم المحدد"), "quiet")
        b_drop.clicked.connect(self.drop_album)
        self.albums_err = ui.label("", "fieldError")
        self.albums_err.hide()
        got = QHBoxLayout()
        got.addWidget(ui.label("الألبومات اللي وصلت من التليفون:", "plainText", wrap=False))
        got.addStretch(1)
        got.addWidget(b_drop)
        link_row = QHBoxLayout()
        link_row.addWidget(self.b_link)
        link_row.addSpacing(10)
        link_row.addWidget(self.link_status, 1)
        self.albums_card = ui.card(
            ui.label("البرنامج هيعمل شبكة واي فاي مؤقتة باسمه. بكاميرا الآيفون: الكود الأول يدخّلك الشبكة، "
                     "والتاني يفتح صفحة تختار منها صور الألبوم. الصفحة بتبعت أسماء الصور بس، والنسخ بييجي من الكابل."),
            link_row, codes, got, self.album_list, self.albums_err)

        self.b_start = ui.kind(QPushButton("ابدأ النسخ"), "go")
        self.b_start.clicked.connect(self.start)
        b_back = ui.kind(QPushButton("رجوع"), "back")
        b_back.clicked.connect(lambda: self.go(0))
        nav2 = QHBoxLayout()
        nav2.setSpacing(20)
        nav2.addStretch(1)
        nav2.addWidget(self.b_start)
        nav2.addWidget(b_back)
        nav2.addStretch(1)
        step2 = QWidget()
        step2.setObjectName("plain")
        lay2 = QVBoxLayout(step2)
        lay2.setContentsMargins(0, 6, 0, 0)
        lay2.setSpacing(10)
        months_card = ui.card(
            self.phone_name,
            ui.label("علّم على الشهور اللي عايز تنسخها. اللي اتنسخ قبل كده في نفس فولدر الحفظ مش هيتنسخ تاني."),
            self.months, pick_row, self.months_err)
        lay2.addWidget(self.q_how)
        self.how_stack = QStackedWidget()
        self.how_stack.addWidget(months_card)
        self.how_stack.addWidget(self.albums_card)
        lay2.addWidget(self.how_stack, 1)
        lay2.addWidget(ui.card(dest_row, self.folder_err))
        lay2.addWidget(self.q_mode)
        lay2.addWidget(self.move_warn)
        # the questions scroll on a short screen; the buttons under them always stay in view
        scroll2 = QScrollArea()
        scroll2.setObjectName("bare")
        scroll2.setWidgetResizable(True)
        scroll2.setWidget(step2)
        scroll2.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder2 = QWidget()
        holder2.setObjectName("plain")
        hold_lay = QVBoxLayout(holder2)
        hold_lay.setContentsMargins(0, 0, 0, 0)
        hold_lay.setSpacing(10)
        hold_lay.addWidget(scroll2, 1)
        hold_lay.addLayout(nav2)
        self.flow.addWidget(holder2)

        # loading screen
        self.load_text = ui.label("", "big")
        self.load_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        load_hint = ui.label("سيب شاشة التليفون مفتوحة وما تفصلش الكابل. لو وقّفت أو قطع، شغّل الاستيراد تاني وهيكمّل من مكانه.")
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

        # step 3: what happened
        self.done_title = ui.label("", "big")
        self.done_text = ui.label("", "plainText")
        self.done_warn = ui.label("", "fieldError")
        self.failed_list = QListWidget()
        self.failed_list.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.b_sort = ui.kind(QPushButton("رتّبهم دلوقتي"), "primary")
        self.b_sort.clicked.connect(lambda: self.dest and self.sort_requested.emit(str(self.dest)))
        b_open = ui.kind(QPushButton("افتح الفولدر"), "back")
        b_open.clicked.connect(lambda: self.dest and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dest))))
        self.b_again = ui.kind(QPushButton("كمّل / استورد تاني"), "quiet")
        self.b_again.clicked.connect(lambda: self.go(1))
        nav3 = QHBoxLayout()
        nav3.setSpacing(20)
        nav3.addStretch(1)
        nav3.addWidget(self.b_sort)
        nav3.addWidget(b_open)
        nav3.addWidget(self.b_again)
        nav3.addStretch(1)
        step3 = QWidget()
        step3.setObjectName("plain")
        lay3 = QVBoxLayout(step3)
        lay3.setContentsMargins(0, 6, 0, 0)
        lay3.setSpacing(10)
        lay3.addWidget(ui.card(self.done_title, self.done_text, self.done_warn, self.failed_list))
        lay3.addLayout(nav3)
        lay3.addStretch(1)
        self.flow.addWidget(step3)

        self.folder.setText(ui.load_settings().get("import_dest", ""))
        self.go(0)

    # --------------------------------------------------------------- steps
    PAGE_OF_STEP = (0, 1, 3)  # index in self.flow; 2 is the loading screen

    def go(self, step: int):
        self.flow.setCurrentIndex(self.PAGE_OF_STEP[step])
        self.steps.set(step)
        self.status.setText("")
        self.step_changed.emit(step)

    def run_task(self, fn, on_done):
        self.task = self.Task(fn)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(lambda r: (self.set_busy(False), on_done(r)))
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def set_busy(self, busy: bool):
        self.b_find.setEnabled(not busy)
        self.b_start.setEnabled(not busy)
        if busy:
            self.came_from = self.flow.currentIndex()
            self.flow.setCurrentIndex(2)
        else:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)
            if self.flow.currentIndex() == 2:
                self.flow.setCurrentIndex(self.came_from)

    def on_progress(self, text: str, done: int, total: int):
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.load_text.setText(f"{text}  {done} / {total}")

    def on_failed(self, tb: str):
        self.set_busy(False)
        if "PhoneError" in tb:  # something the user can fix: say it in place, no dialog
            message = tb.strip().splitlines()[-1].split("PhoneError:", 1)[-1].strip()
            self.go(0)
            self.fail_find(message)
            return
        self.status.setText("العملية ما كملتش. " + ui.explain(tb))
        ui.show_failure(self, tb)

    def fail_find(self, message: str):
        self.find_err.setText("⚠  " + message)
        self.find_err.show()

    # ---------------------------------------------------------------- find
    def find(self):
        self.find_err.hide()
        if not iphone.available():
            self.fail_find("الاستيراد من التليفون شغال على ويندوز بس.")
            return
        self.load_text.setText("بدوّر على التليفون…")

        def work(_progress, _cancelled):
            return iphone.find()

        def finished(found):
            if found is None:
                self.fail_find("مش لاقي تليفون متوصل. اتأكد من الكابل وافتح قفل الشاشة. آيفون: دوس «Trust». "
                               "أندرويد: اختار «File transfer / نقل الملفات» من إشعار USB. وجرّب تاني.")
                return
            name, months = found
            self.fill_months(name, months)
            self.go(1)

        self.run_task(work, finished)

    def fill_months(self, name: str, months: list[iphone.Month]):
        grouped: dict[str, list[str]] = {}
        ticked: dict[str, bool] = {}
        for m in months:
            grouped.setdefault(m.label, []).append(m.name)
            ticked[m.label] = ticked.get(m.label, True) and m.preselect
        self.months.blockSignals(True)
        self.months.clear()
        for label, folders in grouped.items():
            item = QListWidgetItem(label)
            item.setData(FOLDERS, folders)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if ticked[label] else Qt.CheckState.Unchecked)
            self.months.addItem(item)
        self.months.blockSignals(False)
        self.apple = iphone.is_apple(name)
        self.unit = "شهر" if self.apple else "فولدر"
        self.phone_name.setText(f"لقيت التليفون ({name}) وفيه صور من {len(grouped)} شهر" if self.apple
                                else f"لقيت التليفون ({name}) وفيه {len(grouped)} فولدر صور وفيديو")
        # albums-by-page and deleting after the copy were built and tested for the iPhone only
        self.q_how.seg.set("months")
        self.how_changed()
        self.q_how.setVisible(self.apple)
        self.q_mode.seg.set("copy")
        self.q_mode.setVisible(self.apple)
        self.mode_changed()
        self.update_count()

    def tick_all(self, on: bool):
        self.months.blockSignals(True)
        for i in range(self.months.count()):
            self.months.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.months.blockSignals(False)
        self.update_count()

    def chosen(self) -> list[str]:
        out = []
        for i in range(self.months.count()):
            item = self.months.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                out.extend(item.data(FOLDERS))
        return out

    def update_count(self, *_):
        ticked = sum(self.months.item(i).checkState() == Qt.CheckState.Checked for i in range(self.months.count()))
        self.months_err.hide()
        self.count.setText(f"← هيتنسخ {ticked} {getattr(self, 'unit', 'شهر')} من {self.months.count()}. "
                           "عدد الملفات هيتعرف لما النسخ يبدأ.")

    # ---------------------------------------------------------------- copy
    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "فولدر الحفظ", self.folder.text())
        if folder:
            self.folder.setText(str(Path(folder)))

    def check_dest(self) -> Path | None:
        text = self.folder.text().strip().strip('"')
        if not text:
            self.folder_err.fail("الخانة دي فاضية. اكتب مسار فولدر الحفظ أو دوس «اختيار…».")
            return None
        dest = Path(text)
        try:
            if dest.is_file():
                self.folder_err.fail("ده ملف مش فولدر. اكتب مسار فولدر.")
                return None
            if not dest.is_absolute():
                self.folder_err.fail("اكتب المسار كامل، زي D:\\Photos\\iPhone.")
                return None
            if not Path(dest.anchor).exists():
                self.folder_err.fail(f"الهارد {dest.anchor} مش متوصل. اختار مكان تاني.")
                return None
        except OSError:
            self.folder_err.fail("المسار ده مش صالح. اتأكد من كتابته.")
            return None
        self.folder_err.clear()
        return dest

    def start(self):
        if self.q_how.value() == "albums":
            return self.start_albums()
        names = self.chosen()
        if not names:
            self.months_err.setText("⚠  مفيش ولا شهر متعلّم عليه. علّم على شهر واحد على الأقل.")
            self.months_err.show()
            return
        dest = self.check_dest()
        if dest is None:
            return
        move = self.q_mode.value() == "move"
        if move and not self.confirm_move(dest):
            self.q_mode.seg.set("copy")
            self.mode_changed()
            return
        ui.save_setting("import_dest", str(dest))
        self.dest = dest

        def work(progress, cancelled):
            return iphone.import_months(names, dest, progress=progress, cancelled=cancelled, delete_after=move)

        self.run_task(work, self.show_result)

    # -------------------------------------------------------------- albums
    def how_changed(self):
        by_album = self.q_how.value() == "albums"
        self.how_stack.setCurrentIndex(1 if by_album else 0)
        if not by_album:
            self.stop_link()
        self.mode_changed()

    def start_link(self):
        """Create the program's own Wi-Fi network and start the page the phone opens."""
        self.albums_err.hide()
        self.stop_link()
        self.load_text.setText("بعمل شبكة Sortify…")
        self.bar.setRange(0, 0)  # busy animation: there is nothing to count

        def work(_progress, _cancelled):
            network = link.OwnNetwork()
            return network if network.start() else None

        def finished(network):
            self.server = link.Server(lambda title, files: self.album_received.emit(title, files),
                                      on_visit=self.phone_visited.emit)
            self.network = network
            if network is not None:
                address = network.address
                self.qr_wifi.setPixmap(self.qr(link.wifi_qr_text(network.ssid, network.password)))
                self.cap_wifi.setText(f"1.  وجّه كاميرا الآيفون هنا ودوس Join.\nالشبكة: {network.ssid}")
                self.cap_page.setText("2.  بعد ما التليفون يدخل الشبكة، وجّه الكاميرا هنا وافتح الرابط.")
                self.link_status.setText(f"← شبكة {network.ssid} شغالة ومستنية التليفون. لو التليفون قال مفيش إنترنت، خليك عليها.")
                self.code_boxes[0].show()
            else:
                address = link.lan_address()
                if address is None:
                    self.server.stop()
                    self.server = None
                    self.albums_err.setText("⚠  الكمبيوتر ده ما قدرش يعمل شبكة واي فاي ومش متصل بأي شبكة. "
                                            "وصّل الكمبيوتر بالواي فاي وجرّب تاني.")
                    self.albums_err.show()
                    return
                self.code_boxes[0].hide()
                self.cap_page.setText("وجّه كاميرا الآيفون هنا وافتح الرابط. التليفون لازم يكون على نفس واي فاي الكمبيوتر.")
                self.link_status.setText("← كارت الواي فاي ما قدرش يعمل شبكة، فالصفحة شغالة على الواي فاي العادي. "
                                         "لو ما فتحتش على التليفون يبقى الراوتر عازل الأجهزة عن بعض.")
            self.qr_page.setPixmap(self.qr(self.server.url(address)))
            self.code_boxes[1].show()
            self.link_note = self.link_status.text()
            self.joined_at = 0.0
            self.link_timer.start()
            self.b_link.setText("اعمل شبكة جديدة")

        self.run_task(work, finished)

    @staticmethod
    def qr(text: str) -> QPixmap:
        picture = QPixmap()
        picture.loadFromData(link.qr_png(text))
        return picture

    def watch_link(self):
        """Say, live, how far the phone has got: joined the network, opened the page."""
        import time

        if self.server is None:
            self.link_timer.stop()
            return
        if self.albums and self.server.visits:
            return  # add_album's message is the newest news
        if self.server.visits:
            self.link_status.setText("← التليفون فتح الصفحة ✓  اكتب اسم الألبوم، اختار صوره، وابعتها.")
        elif self.network is not None and self.network.clients:
            self.joined_at = self.joined_at or time.time()
            if time.time() - self.joined_at < 40:
                self.link_status.setText("← التليفون دخل الشبكة ✓  دلوقتي وجّه الكاميرا على الكود التاني.")
            else:
                self.link_status.setText(
                    f"← التليفون دخل الشبكة بس الصفحة لسه ما اتفتحتش. لو بتحمّل ومش بتفتح: افتح Settings ← Wi-Fi على "
                    f"التليفون واتأكد إن علامة الصح على {self.network.ssid} (الآيفون ساعات بيرجع لشبكته لوحده لأن دي "
                    "مفيهاش إنترنت)، وبعدين افتح الرابط تاني.")
        else:
            self.link_status.setText(self.link_note)

    def stop_link(self):
        self.link_timer.stop()
        if self.server is not None:
            self.server.stop()
            self.server = None
        if self.network is not None:
            self.network.stop()
            self.network = None
        for box in self.code_boxes:
            box.hide()
        self.link_status.setText("")
        self.b_link.setText("اعمل الشبكة واعرض الكودين")

    def add_album(self, title: str, files: list):
        self.albums.setdefault(title, []).extend(files)
        self.albums_err.hide()
        self.refresh_albums()
        took = self.server.last_seconds if self.server else 0
        self.link_status.setText(f"← وصل ألبوم «{title}»: {len(files)} صورة/فيديو"
                                 + (f" (التليفون جهّزهم في {took:.0f} ثانية)." if took else "."))

    def refresh_albums(self):
        self.album_list.clear()
        for title, files in self.albums.items():
            self.album_list.addItem(f"{title}  —  {len(files)} صورة/فيديو  ←  فولدر «{iphone.folder_name_for(title)}»")

    def drop_album(self):
        row = self.album_list.currentRow()
        if row >= 0:
            del self.albums[list(self.albums)[row]]
            self.refresh_albums()

    def start_albums(self):
        if not self.albums:
            self.albums_err.setText("⚠  لسه مفيش ألبوم وصل من التليفون. اعمل الشبكة، افتح الصفحة على التليفون، واختار صور الألبوم وابعتها.")
            self.albums_err.show()
            return
        dest = self.check_dest()
        if dest is None:
            return
        move = self.q_mode.value() == "move"
        if move and not self.confirm_move(dest, albums=True):
            self.q_mode.seg.set("copy")
            self.mode_changed()
            return
        ui.save_setting("import_dest", str(dest))
        self.dest = dest
        albums = [(title, list(files)) for title, files in self.albums.items()]
        self.stop_link()  # the names are here; the copy itself comes over the cable

        def work(progress, cancelled):
            return iphone.import_albums(albums, dest, progress=progress, cancelled=cancelled, delete_after=move)

        def finished(result):
            if not result.stopped:
                self.albums.clear()
                self.refresh_albums()
            self.show_result(result)

        self.run_task(work, finished)

    def mode_changed(self):
        move = self.q_mode.value() == "move"
        self.q_mode.refresh()
        self.move_warn.setVisible(move)
        self.b_start.setText("ابدأ النقل" if move else "ابدأ النسخ")

    def confirm_move(self, dest: Path, albums: bool = False) -> bool:
        """The last stop before anything can be deleted from the phone: the delete
        button stays disabled until the user ticks that they understand."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("تحذير: عملية مش عكسية")
        box.setText("النقل من التليفون مش عكسي.")
        box.setInformativeText(
            "بعد النسخ، الصور هتتمسح من التليفون نهائيًا:\n"
            "•  مش هتلاقيها في Recently Deleted.\n"
            "•  البرنامج ما يقدرش يرجّعها مكانها على التليفون.\n"
            "•  زرار «تراجع» في البرنامج ما بيشتغلش على العملية دي.\n"
            + ("•  الصورة هتتشال من التليفون كله، يعني من أي ألبوم تاني هي فيه كمان.\n" if albums else "")
            + "\n"
            f"النسخة الوحيدة هتبقى في:\n{dest}\n\n"
            "لو فولدر الحفظ على هارد خارجي أو فلاشة، اتأكد إنه سليم الأول.")
        agree = QCheckBox("فاهم إن الصور هتتمسح من التليفون ومش هينفع ترجع مكانها")
        box.setCheckBox(agree)
        yes = box.addButton("امسح من التليفون بعد النسخ", QMessageBox.ButtonRole.DestructiveRole)
        no = box.addButton("لأ، نسخ بس", QMessageBox.ButtonRole.RejectRole)
        yes.setEnabled(False)
        agree.toggled.connect(yes.setEnabled)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        return box.clickedButton() is yes and agree.isChecked()

    def show_result(self, r: iphone.Result):
        self.go(2)
        if self.dest:
            self.worked.emit(str(self.dest))
        if r.stopped:
            self.done_title.setText("النسخ وقف قبل ما يخلص")
        elif r.failed:
            self.done_title.setText("النسخ خلص، بس فيه ملفات ما اتنسختش")
        else:
            self.done_title.setText("النسخ خلص")
        self.done_text.setText(
            f"اتنسخ {r.copied} ملف ({mb(r.bytes)}). "
            + (f"{r.skipped} ملف كانوا موجودين من قبل فاتسابوا. " if r.skipped else "")
            + (f"\nاتمسح من التليفون: {r.deleted} ملف. " if r.deleted else "")
            + (f"{r.kept} ملف اتسابوا على التليفون لأن جزء من صورتهم ما اتنسخش. " if r.kept and r.deleted + r.delete_failed else "")
            + f"\nالفولدر: {self.dest}")
        warn = r.stopped
        if r.failed:
            warn += ("\n" if warn else "") + f"{len(r.failed)} ملف ما اتنسخش (القايمة تحت). شغّل الاستيراد تاني يحاول فيهم بس."
        if r.unmatched:
            warn += ("\n" if warn else "") + (f"{len(r.unmatched)} صورة من اللي اخترتها ملقتهاش على التليفون بالكابل "
                                              "(غالبًا أصلها على iCloud ومش متنزّلة على التليفون). القايمة تحت.")
        if r.delete_failed:
            warn += ("\n" if warn else "") + f"{r.delete_failed} ملف اتنسخوا بس التليفون رفض يمسحهم؛ لسه عليه."
        self.done_warn.setText(("⚠  " + warn) if warn else "")
        self.done_warn.setVisible(bool(warn))
        self.failed_list.clear()
        for name, why in r.failed:
            self.failed_list.addItem(f"{name} — {why}")
        for album, name in r.unmatched:
            self.failed_list.addItem(f"{album} / {name} — مش موجودة على التليفون بالكابل")
        self.failed_list.setVisible(bool(r.failed or r.unmatched))
        self.b_sort.setEnabled(r.copied + r.skipped > 0)

    def stop(self):
        self.stop_link()
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

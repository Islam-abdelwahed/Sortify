"""The first page: what the program can do and the sorts analysed lately.
Also the bar above every page, which leads back here."""
from __future__ import annotations

from lang import T

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget

import licence
import recent
import ui_theme as ui

# key, icon, name, what it is for
FEATURES = [
    ("sort", ui.ICON_SORT, T("ترتيب وتقسيم"), T("حوّل فولدر ملخبط لسنين وخروجات وأشخاص.")),
    ("clean", ui.ICON_CLEAN, T("جرد وتنضيف"), T("طلّع المكرر والمهزوز والفيديوهات القصيرة.")),
    ("find", ui.ICON_SEARCH, T("بحث"), T("دوّر بالأشخاص أو بالكلام، أو بالاتنين مع بعض.")),
    ("import", ui.ICON_PHONE, T("استيراد من التليفون"), T("انقل صور الموبايل للكمبيوتر.")),
    ("backup", ui.ICON_BACKUP, T("فحص النسخة الاحتياطية"), T("اتأكد إن النسخة فيها كل ملفاتك.")),
]
# the pages reached from the icons of the bar
SHORTCUTS = [("people", ui.ICON_FACES, T("الأشخاص")), ("trash", ui.ICON_TRASH, T("المحذوفات")),
             ("licence", ui.ICON_KEY, T("الاشتراك")), ("settings", ui.ICON_SETTINGS, T("الإعدادات"))]
# the pages only the full version opens, and the feature of licence.FEATURES each one needs
PAID_PAGES = {"find": "faces", "people": "faces", "backup": "backup"}
RECENT_SHOWN = 5


class Tile(QFrame):
    """One thing the program does. The whole tile is the button."""

    clicked = Signal()

    def __init__(self, glyph: str, title: str, hint: str):
        super().__init__()
        self.setObjectName("tile")
        self.glyph = glyph
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        self.icon = QLabel()
        name = QLabel(title)
        name.setObjectName("big")
        about = QLabel(hint)
        about.setObjectName("muted")
        about.setWordWrap(True)
        self.paid = QLabel(T("النسخة الكاملة"))  # shown while the feature is locked
        self.paid.setObjectName("muted")
        self.paid.hide()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 22)
        lay.setSpacing(8)
        lay.addWidget(self.icon)
        lay.addSpacing(6)
        lay.addWidget(name)
        lay.addWidget(about)
        lay.addStretch(1)
        lay.addWidget(self.paid)
        self.refresh_icon()

    def refresh_icon(self):
        self.icon.setPixmap(ui.glyph_icon(self.glyph, 28, ui.c["accent"]).pixmap(QSize(28, 28)))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class HomePage(QWidget):
    open_page = Signal(str)  # the key of a feature
    open_recent = Signal(dict)  # a row of recent.py

    def __init__(self):
        super().__init__()
        lay = ui.page_layout(self)
        # The banner: which version is running (the trial's days, or that it is over) and a link to subscribe.
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        self.plan_text = ui.label("", "plainText", wrap=False)
        self.b_plan = ui.kind(QPushButton(T("اشترك")), "quiet")
        self.b_plan.clicked.connect(lambda: self.open_page.emit("licence"))
        strip = QHBoxLayout(self.banner)
        strip.setContentsMargins(16, 4, 16, 4)
        strip.setSpacing(6)
        strip.addWidget(self.plan_text)
        strip.addWidget(self.b_plan)
        strip.addStretch(1)
        lay.addWidget(self.banner)
        lay.addWidget(ui.header(T("عايز تعمل إيه؟"), T("كل حاجة بتحصل على جهازك، ومفيش ملف بيتنقل أو يتمسح من غير ما تأكّد.")))
        grid = QGridLayout()
        grid.setSpacing(14)
        self.tiles = {}
        for n, (key, glyph, title, hint) in enumerate(FEATURES):
            tile = Tile(glyph, title, hint)
            tile.clicked.connect(lambda k=key: self.open_page.emit(k))
            grid.addWidget(tile, n // 3, n % 3)
            self.tiles[key] = tile
        for col in range(3):
            grid.setColumnStretch(col, 1)
        lay.addLayout(grid)

        self.recent_rows = QVBoxLayout()
        self.recent_rows.setSpacing(2)
        self.recent_card = ui.card(self.recent_rows, title=T("كمّل ترتيب بدأته"))
        lay.addWidget(self.recent_card)
        lay.addStretch(1)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        """Show the sorts analysed lately whose folder is still there; no card when there is none."""
        found = licence.state()
        paying = found.plan in (licence.YEARLY, licence.LIFETIME)
        self.banner.setVisible(licence.enabled() and not paying)
        headline = licence.describe(found)[0]
        if found.plan == licence.TRIAL:
            self.plan_text.setText(T("إنت على التجربة الكاملة، باقي {0}.").format(licence.days_text(found.days_left)))
        elif found.known and not found.stale and not found.key:
            self.plan_text.setText(T("التجربة خلصت وإنت على النسخة المجانية."))
        else:
            self.plan_text.setText(headline + ".")
        for key, tile in self.tiles.items():
            tile.paid.setVisible(key in PAID_PAGES and not licence.allows(PAID_PAGES[key]))
        while self.recent_rows.count():
            line = self.recent_rows.takeAt(0).layout()
            while line.count():
                widget = line.takeAt(0).widget()  # None for the stretch between the link and its details
                if widget is not None:
                    widget.deleteLater()
        rows = recent.shown()[:RECENT_SHOWN]
        for row in rows:
            dest = f"  ←  {Path(row['dest']).name}" if row.get("dest") else ""
            link = ui.kind(QPushButton(Path(row["folder"]).name + dest), "quiet")
            link.setToolTip(T("{0}\nيفتح نتيجة الترتيب ده تاني، بكل اللي قررته فيه.").format(row['folder']))
            link.clicked.connect(lambda _=False, r=row: self.open_recent.emit(r))
            about = QLabel(T("{0} صورة  ·  {1:%Y-%m-%d %H:%M}").format(row.get('shots', 0), datetime.fromtimestamp(row.get('when', 0))))
            about.setObjectName("muted")
            line = QHBoxLayout()
            line.addWidget(link)
            line.addStretch(1)
            line.addWidget(about)
            self.recent_rows.addLayout(line)
        self.recent_card.setVisible(bool(rows))

    def refresh_icons(self):
        for tile in self.tiles.values():
            tile.refresh_icon()


class TopBar(QFrame):
    """Above every page: the way home on one side, the small pages on the other."""

    open_page = Signal(str)
    back = Signal()  # a step back in the page, or to the page before it

    def __init__(self):
        super().__init__()
        self.setObjectName("topbar")
        self.b_back = ui.kind(QPushButton(T("رجوع")), "outline")
        self.b_back.clicked.connect(self.back.emit)
        self.brand = QLabel("Sortify")
        self.brand.setObjectName("brand")
        self.tagline = QLabel(T("منظّم مكتبة الصور"))
        self.tagline.setObjectName("muted")
        self.b_home = ui.kind(QPushButton(T("الرئيسية")), "quiet")
        self.b_home.setToolTip(T("ارجع للصفحة الرئيسية"))
        self.b_home.clicked.connect(lambda: self.open_page.emit("home"))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(28, 12, 24, 0)
        lay.setSpacing(10)
        lay.addWidget(self.b_back)
        lay.addWidget(self.b_home)
        lay.addWidget(self.brand)
        lay.addWidget(self.tagline)
        lay.addStretch(1)
        self.icons = {}
        for key, glyph, title in SHORTCUTS:
            b = QToolButton()
            b.setObjectName("barIcon")
            b.setToolTip(title)
            b.setAccessibleName(title)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)  # lit while its page is the one shown
            b.clicked.connect(lambda _=False, k=key: self.open_page.emit(k))
            lay.addWidget(b)
            self.icons[key] = (b, glyph)
        self.refresh_icons()
        self.show_for("home")

    def show_for(self, key: str):
        home = key == "home"
        self.b_home.setVisible(not home)
        self.b_back.setVisible(not home)
        self.brand.setVisible(home)
        self.tagline.setVisible(home)
        for k, (button, _glyph) in self.icons.items():
            button.setChecked(k == key)

    def refresh_icons(self):
        self.b_home.setIcon(ui.glyph_icon(ui.ICON_HOME, 16, ui.c["accent"]))
        for button, glyph in self.icons.values():
            button.setIcon(ui.glyph_icon(glyph, 20))

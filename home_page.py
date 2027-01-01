"""The Sortify home page: two feature cards, and a button for previous scans."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

import recent_ops
import ui_theme as ui
from app_paths import home_dir
from organizer.faces import THUMB_DIR

ICON_STAR = "\uE734"
ICON_STAR_ON = "\uE735"

INVENTORY_OPTIONS = [
    ("sort", "ترتيب وتقسيم", "حوّل فولدر ملخبط لسنين وخروجات وأشخاص", ui.ICON_SORT),
    ("clean", "جرد وتنظيف", "المكرر والمهزوز والفيديوهات القصيرة", ui.ICON_CLEAN),
    ("backup", "فحص النسخة الاحتياطية", "اتأكد إن النسخة فيها كل الملفات", ui.ICON_BACKUP),
]
SEARCH_OPTIONS = [
    ("people", "بحث بالأشخاص", "جمّع الوشوش وشوف صور كل شخص", ui.ICON_PEOPLE),
    ("search", "بحث بالكلام", "اكتب قطة أو بحر أو تورتة عيد ميلاد", ui.ICON_SEARCH),
]
ICON_OPEN = "\uE76B"


def _load(path: Path) -> QPixmap | None:
    pix = QPixmap(str(path))
    return None if pix.isNull() else pix


def _stock(kind: str) -> list[QPixmap]:
    pics = []
    for i in (1, 2, 3):
        pix = _load(home_dir() / f"{kind}_{i}.jpg")
        if pix is not None:
            pics.append(pix)
    return pics


def _user_thumbs() -> list[QPixmap]:
    pics = []
    if not THUMB_DIR.is_dir():
        return pics
    files = sorted(THUMB_DIR.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        pix = _load(path)
        if pix is not None:
            pics.append(pix)
        if len(pics) >= 6:
            break
    return pics


def card_photos(kind: str) -> list[QPixmap]:
    """Stock photos until the user has done some work; then their own pictures."""
    stock = _stock(kind)
    if not ui.load_settings().get("home_user_photos"):
        return stock
    thumbs = _user_thumbs()
    if kind == "search":
        chosen = thumbs[3:6] or thumbs[:3]
    else:
        chosen = thumbs[:3]
    if len(chosen) >= 3:
        return chosen[:3]
    return (chosen + stock)[:3]


def mark_user_photos() -> None:
    if _user_thumbs():
        ui.save_setting("home_user_photos", True)


class PhotoMosaic(QWidget):
    """Inventory: three stacked photos. Search: three other photos under a search bar."""

    def __init__(self, search: bool = False):
        super().__init__()
        self.search = search
        self.photos: list[QPixmap] = []
        self.zoom = 1.0
        self.reload()
        self.setMinimumHeight(148)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_zoom(self, zoom: float):
        self.zoom = zoom
        self.update()

    def reload(self):
        self.photos = card_photos("search" if self.search else "inventory")
        self.update()

    def _draw_photo(self, painter: QPainter, rect: QRectF, pix: QPixmap | None, radius: float = 12):
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.save()
        painter.setClipPath(path)
        if pix is not None:
            scaled = pix.scaled(rect.size().toSize(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(rect.toRect(), scaled,
                               QRect((scaled.width() - int(rect.width())) // 2,
                                     (scaled.height() - int(rect.height())) // 2,
                                     int(rect.width()), int(rect.height())))
        else:
            painter.fillPath(path, QColor(ui.c["raised"]))
        painter.restore()
        painter.setPen(QPen(QColor(ui.c["border"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, radius, radius)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        if self.zoom != 1.0:
            painter.translate(w / 2, h / 2)
            painter.scale(self.zoom, self.zoom)
            painter.translate(-w / 2, -h / 2)
        if self.search:
            self._paint_search(painter, w, h)
        else:
            self._paint_stack(painter, w, h)
        painter.end()

    def _paint_stack(self, painter: QPainter, w: int, h: int):
        tiles = (
            (0.08, 0.18, 0.46, 0.70, -8),
            (0.28, 0.08, 0.48, 0.74, 5),
            (0.48, 0.20, 0.44, 0.68, 11),
        )
        for i, (x, y, tw, th, angle) in enumerate(tiles):
            rect = QRectF(x * w, y * h, tw * w, th * h)
            painter.save()
            painter.translate(rect.center())
            painter.rotate(angle)
            painter.translate(-rect.center())
            self._draw_photo(painter, rect, self.photos[i] if i < len(self.photos) else None)
            painter.restore()

    def _paint_search(self, painter: QPainter, w: int, h: int):
        gap = 8
        top = 4
        photo_h = h * 0.64
        photo_w = (w - gap * 2) / 3
        for i in range(3):
            rect = QRectF(i * (photo_w + gap), top, photo_w, photo_h)
            self._draw_photo(painter, rect, self.photos[i] if i < len(self.photos) else None, 12)
        bar = QRectF(4, top + photo_h + 8, w - 8, 34)
        painter.setPen(QPen(QColor(ui.c["border"]), 1))
        painter.setBrush(QColor(ui.c["raised"]))
        painter.drawRoundedRect(bar, 20, 20)
        cx, cy, r = bar.left() + 22, bar.center().y(), 7
        painter.setPen(QPen(QColor(ui.c["accent"]), 2.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        painter.drawLine(int(cx + r * 0.7), int(cy + r * 0.7), int(cx + r * 1.45), int(cy + r * 1.45))
        font = QFont()
        font.setFamilies(["Segoe UI", "Tahoma"])
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(QColor(ui.c["muted"]))
        painter.drawText(QRectF(bar.left() + 40, bar.top(), bar.width() - 52, bar.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                         "دوّر: قطة، بحر، تورتة…")


class FeatureCard(QFrame):
    clicked = Signal()

    def __init__(self, title: str, subtitle: str, search: bool = False):
        super().__init__()
        self.setObjectName("featureCard")
        self.setProperty("hot", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self.mosaic = PhotoMosaic(search)
        lay.addWidget(self.mosaic, 1)
        head = QLabel(title)
        head.setObjectName("cardTitle")
        blurb = QLabel(subtitle)
        blurb.setObjectName("muted")
        blurb.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(blurb)
        self._lift = 0.0
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(0)
        self.shadow.setOffset(0, 0)
        self.shadow.setColor(QColor(0, 0, 0, 0))
        self.setGraphicsEffect(self.shadow)
        self.lift_anim = QVariantAnimation(self)
        self.lift_anim.setDuration(180)
        self.lift_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.lift_anim.valueChanged.connect(self._set_lift)

    def reload_photos(self):
        self.mosaic.reload()

    def refresh_theme(self):
        self._set_lift(self._lift)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover(False)
        super().leaveEvent(event)

    def _hover(self, on: bool):
        self.setProperty("hot", on)
        self.style().unpolish(self)
        self.style().polish(self)
        self.lift_anim.stop()
        self.lift_anim.setStartValue(self._lift)
        self.lift_anim.setEndValue(1.0 if on else 0.0)
        self.lift_anim.start()

    def _set_lift(self, value):
        self._lift = float(value)
        glow = QColor(ui.c["shadow"])
        glow.setAlpha(int(28 + 78 * self._lift))
        self.shadow.setColor(glow)
        self.shadow.setBlurRadius(4 + 22 * self._lift)
        self.shadow.setOffset(0, 1 + 7 * self._lift)
        self.mosaic.set_zoom(1.0 + 0.035 * self._lift)
        slot = self.parentWidget()
        if isinstance(slot, CardSlot):
            slot.set_lift(self._lift)


class CardSlot(QWidget):
    """Holds a home card and leaves room for it to rise on hover."""

    ROOM = 10
    LIFT = 7

    def __init__(self, card: FeatureCard):
        super().__init__()
        self.card = card
        self._lift = 0.0
        card.setParent(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_lift(self, lift: float):
        self._lift = lift
        self._place()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place()

    def _place(self):
        height = max(1, self.height() - self.ROOM)
        y = self.ROOM - self.LIFT * self._lift
        self.card.setGeometry(0, int(round(y)), self.width(), height)


class ChoiceCard(QFrame):
    chosen = Signal(str)

    def __init__(self, key: str, title: str, hint: str, glyph: str):
        super().__init__()
        self.key = key
        self.glyph = glyph
        self.setObjectName("choiceCard")
        self.setProperty("hot", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(108)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 16, 18, 16)
        row.setSpacing(14)
        self.icon = QLabel()
        self.icon.setObjectName("choiceIcon")
        self.icon.setFixedSize(48, 48)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QVBoxLayout()
        text.setSpacing(4)
        name = QLabel(title)
        name.setObjectName("cardTitle")
        note = QLabel(hint)
        note.setObjectName("muted")
        note.setWordWrap(True)
        text.addWidget(name)
        text.addWidget(note)
        self.open_mark = QLabel()
        self.open_mark.setFixedSize(18, 18)
        self.open_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.icon)
        row.addLayout(text, 1)
        row.addWidget(self.open_mark)
        self.refresh_icon()

    def refresh_icon(self):
        self.icon.setPixmap(ui.glyph_icon(self.glyph, 24, ui.c["accent"]).pixmap(24, 24))
        self.open_mark.setPixmap(ui.glyph_icon(ICON_OPEN, 16, ui.c["muted"]).pixmap(16, 16))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.key)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self.setProperty("hot", True)
        self.style().unpolish(self)
        self.style().polish(self)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setProperty("hot", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().leaveEvent(event)


class ChoiceHub(QWidget):
    chosen = Signal(str)

    def __init__(self, title: str, subtitle: str, options: list[tuple[str, str, str, str]]):
        super().__init__()
        self.setObjectName("page")
        self.cards: list[ChoiceCard] = []
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(title, subtitle))
        self.column = QWidget()
        col = QVBoxLayout(self.column)
        col.setContentsMargins(0, 4, 0, 0)
        col.setSpacing(12)
        for key, name, hint, glyph in options:
            card = ChoiceCard(key, name, hint, glyph)
            card.chosen.connect(self.chosen.emit)
            col.addWidget(card)
            self.cards.append(card)
        row = QHBoxLayout()
        row.setSpacing(0)
        row.addStretch(1)
        row.addWidget(self.column)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)

    def refresh_icons(self):
        for card in self.cards:
            card.refresh_icon()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        room = max(280, self.width() - 56)
        wide = min(760, max(int(self.width() * 0.60), min(room, 520)))
        self.column.setFixedWidth(min(wide, room))


class PreviousScansPage(QWidget):
    """Last six analyses, shown inside the app like the other pages."""

    chosen = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 22, 32, 20)
        lay.setSpacing(10)
        title = QLabel("التحليلات السابقة")
        title.setObjectName("pageTitle")
        hint = QLabel("آخر 6 تحليلات. اختار واحدة عشان ترجع لنتيجتها.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.list = QListWidget()
        self.list.itemClicked.connect(self._open)
        lay.addWidget(title)
        lay.addWidget(hint)
        lay.addWidget(self.list, 1)
        self.reload()

    def reload(self):
        self.list.clear()
        rows = recent_ops.recent_scans()
        if not rows:
            item = QListWidgetItem("لسه مفيش تحليلات محفوظة.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
            return
        for op in rows:
            when = datetime.fromtimestamp(op.get("when") or 0).strftime("%Y-%m-%d   %H:%M")
            name = recent_ops.folder_name(op.get("folder") or "") or op.get("title") or "تحليل"
            dest = recent_ops.folder_name(op.get("dest") or "")
            text = f"{name}\n{when}" + (f"  ·  {dest}" if dest else "")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, op)
            self.list.addItem(item)

    def _open(self, item):
        op = item.data(Qt.ItemDataRole.UserRole)
        if op:
            self.chosen.emit(op)


class DummyLogo(QWidget):
    """Temporary mark until a real Sortify logo is chosen."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(48, 48)
        self.setToolTip("مكان اللوجو")

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ui.c["accent"]))
        painter.drawRoundedRect(rect, 14, 14)
        painter.setPen(QPen(QColor(ui.c["on_accent"]), 2.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        frame = QRectF(13, 15, 22, 18)
        painter.drawRoundedRect(frame, 3, 3)
        painter.drawEllipse(QRectF(17, 18, 5, 5))
        hill = QPainterPath()
        hill.moveTo(15, 30)
        hill.lineTo(21, 24)
        hill.lineTo(26, 28)
        hill.lineTo(30, 23)
        hill.lineTo(33, 30)
        painter.drawPath(hill)
        painter.end()


class FeatureButton(QPushButton):
    """Oval feature button: icon and label sit together in the middle."""

    def __init__(self, text: str, icon: QIcon):
        super().__init__(text)
        self.setObjectName("featureBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIcon(icon)
        self.setIconSize(QSize(28, 28))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFlat(True)
        self._hot = False

    def set_feature_icon(self, icon: QIcon):
        self.setIcon(icon)

    def enterEvent(self, event):
        self._hot = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hot = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = rect.height() / 2
        fill = QColor(ui.c["accent_hi"] if self._hot or self.isDown() else ui.c["accent"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, radius, radius)

        ink = QColor(ui.c["on_accent"])
        font = QFont()
        font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Tahoma"])
        font.setPixelSize(17 if self.width() >= 200 else 14)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        label = metrics.elidedText(self.text(), Qt.TextElideMode.ElideRight, max(20, self.width() - 68))
        icon_side = 28
        gap = 10
        text_w = metrics.horizontalAdvance(label)
        total = icon_side + gap + text_w
        x = (self.width() - total) / 2
        y = (self.height() - icon_side) / 2
        pix = self.icon().pixmap(icon_side, icon_side)
        painter.drawPixmap(int(x), int(y), pix)
        painter.setPen(ink)
        painter.drawText(
            QRectF(x + icon_side + gap, 0, text_w + 2, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )
        painter.end()


class FeatureRow(QWidget):
    """Three feature buttons on one row: 10% edges, 5% gaps, equal buttons in between."""

    EDGE = 0.10
    GAP = 0.05
    BUTTON = (1.0 - 2 * EDGE - 2 * GAP) / 3

    def __init__(self, buttons: list[FeatureButton]):
        super().__init__()
        self.buttons = buttons
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(72)
        for button in buttons:
            button.setParent(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place()

    def showEvent(self, event):
        super().showEvent(event)
        self._place()

    def _place(self):
        width = max(1, self.width())
        height = self.height()
        edge = width * self.EDGE
        gap = width * self.GAP
        btn_w = width * self.BUTTON
        btn_h = min(64, height - 4)
        y = (height - btn_h) / 2
        for i, button in enumerate(self.buttons):
            x = edge + i * (btn_w + gap)
            button.setGeometry(int(round(x)), int(round(y)), int(round(btn_w)), int(round(btn_h)))


class HomePage(QWidget):
    open_hub = Signal(str)
    open_settings = Signal()
    open_import = Signal()
    open_memory = Signal()
    open_trash = Signal()
    open_recent = Signal(dict)
    open_scans = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 22, 0, 20)
        outer.setSpacing(18)

        top = QWidget()
        top.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        top.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        top_lay = QHBoxLayout(top)
        top_lay.setContentsMargins(32, 0, 32, 0)
        self.top_bar = top
        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        brand_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.logo = DummyLogo()
        brand = QLabel("Sortify")
        brand.setObjectName("brand")
        brand.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        tag = QLabel("منظّم مكتبة الصور")
        tag.setObjectName("muted")
        tag.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        brand_row.addWidget(self.logo)
        brand_row.addWidget(brand)
        brand_row.addWidget(tag)
        top_lay.addLayout(brand_row)
        top_lay.addStretch(1)
        self.b_trash = QToolButton()
        self.b_trash.setObjectName("gearBtn")
        self.b_trash.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_trash.setIcon(ui.glyph_icon(ui.ICON_TRASH, 26))
        self.b_trash.setIconSize(QSize(26, 26))
        self.b_trash.setFixedSize(42, 42)
        self.b_trash.setToolTip("سلة المهملات")
        self.b_trash.clicked.connect(self.open_trash.emit)
        self.b_settings = QToolButton()
        self.b_settings.setObjectName("gearBtn")
        self.b_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_settings.setIcon(ui.glyph_icon(ui.ICON_SETTINGS, 26))
        self.b_settings.setIconSize(QSize(26, 26))
        self.b_settings.setFixedSize(42, 42)
        self.b_settings.setToolTip("الإعدادات")
        self.b_settings.clicked.connect(self.open_settings.emit)
        top_lay.addWidget(self.b_trash)
        top_lay.addWidget(self.b_settings)
        outer.addWidget(top)

        self.cards_wrap = QWidget()
        self.cards_wrap.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        cards_outer = QVBoxLayout(self.cards_wrap)
        cards_outer.setContentsMargins(32, 0, 32, 0)
        cards_outer.setSpacing(0)
        self.cards_box = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.cards_box.setSpacing(16)
        cards_outer.addLayout(self.cards_box)
        self.inventory = FeatureCard(
            "جرد وتنظيم",
            "رتّب المكتبة ونضّفها: سنين وخروجات وأشخاص، وبعدين شيل المكرر والمهزوز.",
        )
        self.search = FeatureCard(
            "بحث",
            "اختار فولدر، وبعدين دوّر على أشخاص أو حاجات من شريط واحد.",
            search=True,
        )
        self.inventory.clicked.connect(lambda: self.open_hub.emit("inventory"))
        self.search.clicked.connect(lambda: self.open_hub.emit("search"))
        self.inventory_slot = CardSlot(self.inventory)
        self.search_slot = CardSlot(self.search)
        self.cards_box.addWidget(self.inventory_slot, 1)
        self.cards_box.addWidget(self.search_slot, 1)
        outer.addWidget(self.cards_wrap)

        ink = ui.c["on_accent"]
        self.b_memory = FeatureButton("الوشوش المحفوظة", ui.memory_icon(28, ink))
        self.b_memory.setToolTip("الأشخاص اللي البرنامج حفظ وشوشهم")
        self.b_memory.clicked.connect(self.open_memory.emit)
        self.b_import = FeatureButton("التليفون", ui.import_phone_icon(28, ink))
        self.b_import.setToolTip("استيراد من التليفون")
        self.b_import.clicked.connect(self.open_import.emit)
        self.b_scans = FeatureButton("التحليلات السابقة", ui.glyph_icon("\uE81C", 28, ink))
        self.b_scans.setToolTip("التحليلات السابقة")
        self.b_scans.clicked.connect(self.open_scans.emit)
        self.feature_row = FeatureRow([self.b_memory, self.b_import, self.b_scans])
        outer.addSpacing(22)
        outer.addWidget(self.feature_row)
        outer.addStretch(1)
        self.refresh()

    def refresh_icons(self):
        ink = ui.c["on_accent"]
        self.b_memory.set_feature_icon(ui.memory_icon(28, ink))
        self.b_import.set_feature_icon(ui.import_phone_icon(28, ink))
        self.b_trash.setIcon(ui.glyph_icon(ui.ICON_TRASH, 26))
        self.b_settings.setIcon(ui.glyph_icon(ui.ICON_SETTINGS, 26))
        self.b_scans.set_feature_icon(ui.glyph_icon("\uE81C", 28, ink))
        self.logo.update()
        self.b_memory.update()
        self.b_import.update()
        self.b_scans.update()
        self.inventory.refresh_theme()
        self.search.refresh_theme()
        self.refresh()

    def refresh(self):
        self.inventory.reload_photos()
        self.search.reload_photos()
        self._fit_cards()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_cards()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_cards()

    def _fit_cards(self):
        """Keep the two cards at the marked proportion, and leave room under them."""
        width, height = self.width(), self.height()
        if width < 40 or height < 40:
            return
        narrow = width < 860
        self.cards_box.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        )
        side = 18 if width < 1100 else 32
        self.layout().setContentsMargins(0, 18 if height < 720 else 22, 0, 16)
        self.top_bar.layout().setContentsMargins(side, 0, side, 0)
        self.cards_wrap.layout().setContentsMargins(side, 0, side, 0)
        header = 92
        gaps = 58 + self.feature_row.height()
        room = height - header - gaps
        if narrow:
            room = max(200, (room - 16) // 2)
            card_h = max(200, min(int(height * 0.30), room, 360))
        else:
            card_h = max(260, min(int(height * 0.54), room, 620))
        slot_h = card_h + CardSlot.ROOM
        self.inventory_slot.setFixedHeight(slot_h)
        self.search_slot.setFixedHeight(slot_h)

    def minimumSizeHint(self):
        return QSize(720, 560)

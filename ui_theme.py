"""Look and feel shared by every page: light / dark colours, stylesheet, building blocks."""
from __future__ import annotations

import lang
from lang import T

import json
import threading
from collections import OrderedDict, deque
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QIcon, QImage, QMouseEvent, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
    QCheckBox, QLayout, QLineEdit, QListWidget, QMessageBox, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
    QMenu,
    QSizePolicy, QStyle,
)

UI_DIR = Path.home() / ".sortify" / "ui"
SETTINGS = UI_DIR / "settings.json"

THEMES = {
    # Colours follow DESIGN.md (Apple): one action blue, near-black ink, parchment and hairlines, no shadows.
    "dark": dict(
        bg="#1d1d1f", side="#161617", surface="#1d1d1f", raised="#2a2a2c", pearl="#323234", border="#3a3a3c",
        line="#6e6e73", text="#f5f5f7", muted="#a1a1a6", faint="#6e6e73", accent="#2997ff", accent_hi="#52abff",
        focus="#2997ff", ok="#2997ff", ok_hi="#52abff", bad="#ff6961", select="#1f3550", hover="#2a2a2c",
        handle="#48484a", handle_hi="#6e6e73",
    ),
    "light": dict(
        bg="#ffffff", side="#f5f5f7", surface="#ffffff", raised="#f5f5f7", pearl="#fafafc", border="#e0e0e0",
        line="#b8b8bd", text="#1d1d1f", muted="#6e6e73", faint="#a1a1a6", accent="#0066cc", accent_hi="#0071e3",
        focus="#0071e3", ok="#0066cc", ok_hi="#0071e3", bad="#d70015", select="#e8f1fb", hover="#ececf0",
        handle="#d2d2d7", handle_hi="#a1a1a6",
    ),
}
c = dict(THEMES["dark"])  # the colours in use; updated by apply_theme
mode = "dark"

ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
ICON_SORT, ICON_CLEAN, ICON_PEOPLE = "\uE8B7", "\uE9D5", "\uE716"  # clean: a checklist
ICON_PHONE = "\uE8EA"
ICON_SEARCH = "\uE721"
ICON_SETTINGS, ICON_HOME = "\uE713", "\uE80F"
ICON_KEY = "\uE8D7"
ICON_TRASH, ICON_PHOTO, ICON_FACES = "\uE74D", "\uE91B", "\uE77B"
ICON_FOLDER, ICON_FIND = "\uE838", "\uE721"
ICON_BACKUP = "\uE73E"  # a tick: "is it all there?"
ICON_SUN, ICON_MOON = "\uE706", "\uE708"

_QSS = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", "Tahoma"; font-size: 10pt; color: @text; }
QMainWindow, QWidget#shell, QWidget#page, QStackedWidget, QWidget#plain { background: @bg; }
QToolTip { background: @surface; color: @text; border: 1px solid @border; padding: 6px 8px; }

QFrame#topbar { background: @bg; border: none; }
QFrame#tile { background: @surface; border: 1px solid @border; border-radius: 18px; }
QFrame#tile:hover { border-color: @accent; }
QFrame#tile:focus { border: 2px solid @focus; }
QFrame#tile QLabel { background: transparent; }
QToolButton#barIcon { background: transparent; border: none; border-radius: 8px; padding: 7px; }
QToolButton#barIcon:hover, QToolButton#barIcon:checked { background: @hover; }
QLabel#brand { font-size: 17pt; font-weight: 600; }
QLabel#muted, QLabel#status { color: @muted; }
QLabel#pageTitle { font-size: 20pt; font-weight: 600; }
QLabel#cardTitle { color: @text; font-size: 10.5pt; font-weight: 600; }
QLabel#rowLabel { color: @muted; }
QLabel#plainText { color: @text; }
QLabel#ask { font-size: 10.5pt; font-weight: 600; }
QLabel#outcome { color: @muted; }
QLabel#big { font-size: 14pt; font-weight: 600; }
QLabel#face { background: @raised; border: 1px solid @border; border-radius: 8px; color: @muted; font-size: 16pt; }
QLabel#stepOn { color: @text; font-weight: 600; }
QLabel#stepOff { color: @faint; }
QLabel#dotOn { background: @accent; color: white; border-radius: 12px; font-weight: 600; }
QLabel#dotDone { background: @text; color: @bg; border-radius: 12px; font-weight: 600; }
QLabel#count { background: @accent; color: white; border-radius: 12px; padding: 3px 12px; font-weight: 600; }
QLabel#dotOff { background: @raised; color: @muted; border-radius: 12px; }
QFrame#stepLine { background: @border; max-height: 1px; min-height: 1px; border: none; }


QFrame#banner { background: @raised; border: 1px solid @border; border-radius: 12px; }
QFrame#banner QLabel { background: transparent; }
QFrame#card { background: @surface; border: 1px solid @border; border-radius: 18px; }
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton { background: transparent; }
QFrame#sub { background: @raised; border: none; border-radius: 11px; }
QFrame#sub QLabel { background: transparent; color: @muted; }
QFrame#dupeGroup { border: none; border-bottom: 1px solid @border; border-radius: 0; background: transparent; }
QFrame#dupeGroup QLabel { border: none; background: transparent; }
QFrame#copy { border: 1px solid @border; border-radius: 11px; background: @surface; }
QFrame#copy[best="true"] { border: 2px solid @focus; }
QFrame#copy QLabel, QFrame#copy QCheckBox { border: none; background: transparent; }
QLabel#bestTag { color: @accent; font-weight: 600; }

QPushButton { background: @pearl; border: 1px solid @border; border-radius: 11px; padding: 7px 14px; min-height: 20px; }
QPushButton:hover { background: @raised; }
QPushButton:pressed { background: @hover; }
QPushButton:disabled { color: @faint; }
QPushButton[kind="primary"], QPushButton[kind="go"] { background: @accent; border: 1px solid @accent; color: white; border-radius: 18px; padding: 8px 22px; }
QPushButton[kind="primary"]:hover, QPushButton[kind="go"]:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton[kind="primary"]:pressed, QPushButton[kind="go"]:pressed { background: @accent; border-color: @accent; }
QPushButton[kind="primary"]:disabled, QPushButton[kind="go"]:disabled { background: @raised; border-color: @raised; color: @faint; }
QPushButton[part="mainL"] { border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 8px 14px 8px 22px; }
QPushButton[part="mainR"] { border-top-left-radius: 0; border-bottom-left-radius: 0; padding: 8px 22px 8px 14px; }
QPushButton[part="arrowR"] { border-top-left-radius: 0; border-bottom-left-radius: 0; padding: 8px 12px 8px 9px; }
QPushButton[part="arrowL"] { border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 8px 9px 8px 12px; }
QPushButton[part="arrowR"]::menu-indicator, QPushButton[part="arrowL"]::menu-indicator { image: none; width: 0; }
QPushButton[kind="outline"] { background: transparent; border: 1px solid @accent; color: @accent; border-radius: 18px; padding: 8px 22px; }
QPushButton[kind="outline"]:hover { background: @raised; border-color: @accent_hi; color: @accent_hi; }
QPushButton[kind="outline"]:pressed { background: @border; }
QPushButton[kind="outline"]:disabled { border-color: @border; color: @faint; }
QPushButton[kind="quiet"] { background: transparent; border: 1px solid transparent; color: @accent; padding: 7px 8px; }
QPushButton[kind="quiet"]:hover { color: @accent_hi; text-decoration: underline; background: transparent; }
QPushButton[kind="quiet"]:disabled { color: @faint; }
QPushButton#browse { background: @surface; border: 1px solid @border; border-radius: 11px; color: @text; padding: 7px 14px; min-height: 20px; }
QPushButton#browse:hover { background: @raised; }
QPushButton#browse:pressed { background: @border; }
QPushButton#browse:disabled { color: @faint; background: @raised; }
QToolButton#fold { background: transparent; border: none; color: @muted; font-size: 9pt; font-weight: 600; padding: 2px; }
QToolButton#fold:hover { color: @text; }

QFrame#seg { background: @raised; border: none; border-radius: 11px; }
QPushButton[seg="true"] { background: transparent; border: 2px solid transparent; border-radius: 9px; padding: 5px 15px; color: @muted; }
QPushButton[seg="true"]:hover { color: @text; background: transparent; }
QPushButton[seg="true"]:checked { background: @surface; border-color: @focus; color: @text; font-weight: 600; }
QPushButton[seg="true"]:disabled { color: @faint; }
QPushButton[seg="true"]:checked:disabled { border-color: @border; color: @muted; }

QLineEdit, QSpinBox, QDoubleSpinBox { background: @surface; border: 1px solid @border; border-radius: 11px; padding: 7px 12px; min-height: 20px; selection-background-color: @accent; selection-color: white; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid @focus; padding: 6px 11px; }
QLineEdit#search { border-radius: 18px; padding: 8px 16px; }
QLineEdit#search:focus { padding: 7px 15px; }
QLineEdit:disabled { color: @faint; background: @raised; }
QLineEdit[bad="true"], QLineEdit[bad="true"]:focus { border: 2px solid @bad; padding: 6px 11px; }
QLabel#warnBox { color: @bad; font-weight: 600; border: 1px solid @bad; border-radius: 11px; padding: 10px 12px; background: @surface; }
QLabel#fieldError { color: @bad; font-weight: 600; background: transparent; }

QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QTreeView::indicator, QListView::indicator { width: 16px; height: 16px; border: 1px solid @line; border-radius: 5px; background: @surface; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked { background: @accent; border-color: @accent; image: url(@check); }
QRadioButton::indicator { width: 14px; height: 14px; border: 1px solid @line; border-radius: 8px; background: @surface; }
QRadioButton::indicator:checked { border: 5px solid @accent; background: white; width: 6px; height: 6px; }

QProgressBar { background: @raised; border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }
QProgressBar::chunk { background: @accent; border-radius: 2px; }
QSlider::groove:horizontal { height: 3px; background: @border; border-radius: 1px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: @surface; border: 1px solid @line; }
QSlider::handle:horizontal:hover { border-color: @accent; }
QSlider::FILLED-page:horizontal { background: @accent; border-radius: 1px; }

QTreeWidget, QListWidget, QScrollArea { background: @surface; border: 1px solid @border; border-radius: 18px; outline: 0; padding: 6px; }
QScrollArea#bare { background: transparent; border: none; padding: 0; }
QScrollArea#bare > QWidget > QWidget { background: transparent; }
QTreeWidget::item { padding: 5px 2px; }
QTreeWidget::item:selected { background: @select; color: @text; }
QListWidget::item { border-radius: 8px; padding: 4px; border: 2px solid transparent; }
QListWidget::item:selected { background: @select; color: @text; border: 2px solid @focus; }
QListWidget::item:hover, QTreeWidget::item:hover { background: @raised; }
QListWidget::item:selected:hover { background: @select; }
QHeaderView::section { background: @surface; color: @muted; border: none; border-bottom: 1px solid @border; padding: 7px 6px; font-weight: 600; }
QScrollArea > QWidget > QWidget { background: @surface; }

QSplitter::handle { background: transparent; image: url(@grip); }
QSplitter::handle:horizontal { width: 12px; }
QSplitter::handle:hover { background: @raised; border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: @handle; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @handle_hi; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: @handle; border-radius: 3px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; border: none; width: 0; height: 0; }

QMenu { background: @surface; border: 1px solid @border; border-radius: 11px; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 8px; }
QMenu::item:selected { background: @accent; color: white; }
QMenu::item:disabled { color: @faint; }
QMenu::separator { height: 1px; background: @border; margin: 5px 10px; }
QMessageBox, QInputDialog { background: @surface; }
"""


# ------------------------------------------------------------- settings

def load_settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(key: str, value) -> None:
    data = load_settings()
    data[key] = value
    UI_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(data), "utf-8")


# ---------------------------------------------------------------- theme

def apply_theme(app: QApplication, wanted: str | None = None) -> str:
    """wanted: "light", "dark" or None (last choice, else what Windows uses)."""
    global mode
    if wanted is None:
        wanted = load_settings().get("theme")
    if wanted not in THEMES:
        system_dark = app.styleHints().colorScheme() != Qt.ColorScheme.Light
        wanted = "dark" if system_dark else "light"
    mode = wanted
    c.clear()
    c.update(THEMES[mode])

    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in (
        (QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "surface"),
        (QPalette.ColorRole.AlternateBase, "raised"), (QPalette.ColorRole.Button, "raised"),
        (QPalette.ColorRole.WindowText, "text"), (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.ToolTipBase, "raised"),
        (QPalette.ColorRole.ToolTipText, "text"), (QPalette.ColorRole.Highlight, "accent"),
        (QPalette.ColorRole.PlaceholderText, "muted"),
    ):
        pal.setColor(role, QColor(c[key]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["faint"]))
    app.setPalette(pal)

    qss = _QSS.replace("@check", _check_image()).replace("@grip", _grip_image())
    # A slider grows from the right in Arabic, and there Qt calls the part up to the handle the
    # "add" page, so the blue goes on that one: it always fills from the small end to the handle.
    qss = qss.replace("FILLED-page", "add-page" if lang.RTL else "sub-page")
    for key in sorted(c, key=len, reverse=True):
        qss = qss.replace("@" + key, c[key])
    app.setStyleSheet(qss)
    return mode


def _check_image() -> str:
    UI_DIR.mkdir(parents=True, exist_ok=True)
    path = UI_DIR / "check.png"
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = painter.pen()
    pen.setColor(QColor("white"))
    pen.setWidthF(4.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPolyline([QPoint(7, 17), QPoint(13, 23), QPoint(25, 9)])
    painter.end()
    pix.save(str(path))
    return path.as_posix()


def _grip_image() -> str:
    """Three dots drawn on splitter handles so it is clear they can be dragged."""
    path = UI_DIR / f"grip_{mode}.png"
    pix = QPixmap(6, 34)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(c["line"]))
    for y in (5, 15, 25):
        painter.drawEllipse(1, y, 4, 4)
    painter.end()
    pix.save(str(path))
    return path.as_posix()


# ------------------------------------------------------ building blocks

def kind(button: QPushButton, name: str) -> QPushButton:
    """primary = the main step, go = commits changes, outline = the step back, quiet = secondary."""
    button.setProperty("kind", name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def glyph_icon(glyph: str, size: int = 22, colour: str | None = None) -> QIcon:
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    font = QFont()
    font.setFamilies(ICON_FONTS)
    font.setPixelSize(int(size * 1.5))
    painter.setFont(font)
    painter.setPen(QColor(colour or c["text"]))
    painter.drawText(QRect(0, 0, size * 2, size * 2), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pix)


def browse(edit: QLineEdit, slot, tip: str = T("اختيار فولدر…")) -> QLineEdit:
    """Make the button that opens the folder chooser for *edit*: a button of its own with a
    folder on it, to stand beside the field as it does in other programs. The caller puts
    edit._browse next to the field."""
    button = QPushButton(T("اختار فولدر…"))
    button.setObjectName("browse")
    button.setIcon(glyph_icon(ICON_FOLDER, 16, c["muted"]))
    button.setToolTip(tip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda *_: slot())
    edit._browse = button

    class _Follow(QObject):  # a field switched off while the page works takes its button with it
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.EnabledChange:
                button.setEnabled(edit.isEnabled())
            return False

    edit._browse_follow = _Follow(edit)
    edit.installEventFilter(edit._browse_follow)
    return edit


def search_field(edit: QLineEdit, slot) -> QLineEdit:
    """A pill-shaped search box: Enter or the magnifier runs *slot*."""
    edit.setObjectName("search")
    act = edit.addAction(glyph_icon(ICON_FIND, 16, c["muted"]), QLineEdit.ActionPosition.LeadingPosition)
    act.triggered.connect(lambda *_: slot())
    edit.returnPressed.connect(slot)
    edit._find = act
    return edit


def _fill(layout, content) -> None:
    for item in content:
        if isinstance(item, QLayout):
            layout.addLayout(item)
        else:
            layout.addWidget(item)


def card(*content, title: str | None = None) -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(12)
    if title:
        label = QLabel(title)
        label.setObjectName("cardTitle")
        lay.addWidget(label)
    _fill(lay, content)
    return frame


def header(title: str, subtitle: str) -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(2, 0, 2, 6)
    lay.setSpacing(4)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    s = QLabel(subtitle)
    s.setObjectName("muted")
    s.setWordWrap(True)
    lay.addWidget(t)
    lay.addWidget(s)
    return box


def label(text: str, name: str = "muted", wrap: bool = True) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


def row_label(text: str, width: int = 92) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("rowLabel")
    lab.setFixedWidth(width)
    return lab


def page_layout(page: QWidget) -> QVBoxLayout:
    page.setObjectName("page")
    lay = QVBoxLayout(page)
    lay.setContentsMargins(28, 24, 28, 18)
    lay.setSpacing(14)
    return lay


def tidy_spins(root: QWidget) -> None:
    """Number boxes without the tiny arrow buttons: type, or use the wheel / arrow keys."""
    for sp in root.findChildren(QAbstractSpinBox):
        sp.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        sp.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sp.setMinimumWidth(64)
        sp.setMaximumWidth(96)


class Segmented(QFrame):
    """One question, a few mutually exclusive answers shown side by side."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], value: str | None = None):
        super().__init__()
        self.setObjectName("seg")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(3)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in options:
            b = QPushButton(text)
            b.setCheckable(True)
            b.setProperty("seg", "true")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            # The chosen answer is drawn bolder, so it needs the room of its bold text from the start.
            b.ensurePolished()
            bold = QFont(b.font())
            bold.setWeight(QFont.Weight.DemiBold)
            b.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(text) + 38)
        self.set(value or options[0][0])
        self.group.buttonClicked.connect(lambda _b: self.changed.emit(self.value()))

    def value(self) -> str:
        return next(k for k, b in self.buttons.items() if b.isChecked())

    def set(self, key: str) -> None:
        self.buttons[key].setChecked(True)

class SplitButton(QWidget):
    """A main button with an arrow at its side. The button does the thing; the arrow opens a
    short menu that changes which thing that is (copy or move, say). The button's own words
    always say the one chosen, so nothing is done by a setting out of sight."""

    clicked = Signal()
    changed = Signal(str)

    def __init__(self, choices: list[tuple[str, str]], style: str = "primary"):
        super().__init__()
        self.main = kind(QPushButton(""), style)
        self.arrow = kind(QPushButton("▾"), style)
        self.arrow.setCursor(Qt.CursorShape.PointingHandCursor)
        self.main.setProperty("part", "mainR" if lang.RTL else "mainL")
        self.arrow.setProperty("part", "arrowL" if lang.RTL else "arrowR")
        self.menu = QMenu(self)
        self.acts = {}
        for key, text in choices:
            act = self.menu.addAction(text)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, k=key: self.set(k))
            self.acts[key] = act
        self.key = choices[0][0]
        self.acts[self.key].setChecked(True)
        self.arrow.clicked.connect(self.open_menu)
        self.main.clicked.connect(self.clicked.emit)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)  # a hairline of the page between the two halves
        lay.addWidget(self.main, 1)
        lay.addWidget(self.arrow)

    def open_menu(self):
        self.menu.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def value(self) -> str:
        return self.key

    def set(self, key: str):
        for k, act in self.acts.items():
            act.setChecked(k == key)
        if key != self.key:
            self.key = key
            self.changed.emit(key)

    def setText(self, text: str):
        self.main.setText(text)

    def set_switchable(self, on: bool):
        """With nothing to switch to, the arrow goes and the button is whole again."""
        self.arrow.setVisible(on)
        part = ("mainR" if lang.RTL else "mainL") if on else ""
        if self.main.property("part") != part:
            self.main.setProperty("part", part)
            self.main.style().unpolish(self.main)
            self.main.style().polish(self.main)

    def text(self) -> str:
        return self.main.text()


class Choice(QFrame):
    """A settings card: the question, the answers, and a line saying exactly
    what the chosen answer will do. *outcome* maps each answer to that line."""

    changed = Signal()

    def __init__(self, question: str, options: list[tuple[str, str]], outcome: dict[str, str],
                 value: str | None = None, extra: QWidget | None = None, extra_for: tuple[str, ...] = ()):
        super().__init__()
        self.setObjectName("card")
        self.outcome = outcome
        self.extra, self.extra_for = extra, extra_for
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label(question, "ask", wrap=False))
        top.addStretch(1)
        self.seg = Segmented(options, value)
        top.addWidget(self.seg)
        lay.addLayout(top)
        self.result = label("", "outcome")
        lay.addWidget(self.result)
        if extra is not None:
            lay.addWidget(extra)
        self.seg.changed.connect(lambda _v: (self.refresh(), self.changed.emit()))
        self.refresh()

    def value(self) -> str:
        return self.seg.value()

    def refresh(self, note: str | None = None) -> None:
        self.result.setText(("← " if lang.RTL else "→ ") + (note or self.outcome[self.value()]))
        if self.extra is not None:
            self.extra.setVisible(self.value() in self.extra_for)


def sub(*widgets) -> QFrame:
    """An inset row of fine-tuning controls under a Choice."""
    frame = QFrame()
    frame.setObjectName("sub")
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(8)
    for w in widgets:
        lay.addWidget(QLabel(w) if isinstance(w, str) else w)
    lay.addStretch(1)
    return frame


class Steps(QWidget):
    """The 1 - 2 - 3 indicator at the top of a step-by-step page."""

    def __init__(self, titles: list[str]):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(8)
        self.dots, self.names = [], []
        for i, title in enumerate(titles):
            dot = QLabel(str(i + 1))
            dot.setFixedSize(24, 24)
            dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name = QLabel(title)
            self.dots.append(dot)
            self.names.append(name)
            lay.addWidget(dot)
            lay.addWidget(name)
            if i < len(titles) - 1:
                line = QFrame()
                line.setObjectName("stepLine")
                lay.addWidget(line, 1)
        self.set(0)

    def set(self, current: int) -> None:
        for i, (dot, name) in enumerate(zip(self.dots, self.names)):
            dot.setObjectName("dotOn" if i == current else "dotDone" if i < current else "dotOff")
            dot.setText("✓" if i < current else str(i + 1))
            name.setObjectName("stepOn" if i <= current else "stepOff")
            for w in (dot, name):
                w.style().unpolish(w)
                w.style().polish(w)


class FieldError(QLabel):
    """The red line under an input. fail() lights the input red and says why;
    it goes away by itself as soon as the user edits the input."""

    def __init__(self, edit: QLineEdit):
        super().__init__()
        self.edit = edit
        self.setObjectName("fieldError")
        self.setWordWrap(True)
        self.hide()
        edit.textChanged.connect(self.clear)

    def fail(self, message: str) -> None:
        self.setText("⚠  " + message)
        self.show()
        self._paint(True)
        self.edit.setFocus()

    def clear(self, *_):
        if self.isHidden() and not self.edit.property("bad"):
            return
        self.hide()
        self._paint(False)

    def _paint(self, bad: bool) -> None:
        self.edit.setProperty("bad", "true" if bad else None)
        self.edit.style().unpolish(self.edit)
        self.edit.style().polish(self.edit)


def folder_or_fail(error: FieldError, what: str = T("الفولدر")):
    """The folder typed in the input, or None after marking the input red."""
    text = error.edit.text().strip().strip('"')
    if not text:
        error.fail(T("الخانة دي فاضية. اكتب مسار {0} أو دوس «اختيار…».").format(what))
        return None
    path = Path(text)
    try:
        if not path.exists():
            error.fail(T("مفيش فولدر بالمسار ده. اتأكد إنه مكتوب صح، وإن الهارد أو الفلاشة متوصلة.").format())
            return None
        if not path.is_dir():
            error.fail(T("ده ملف مش فولدر. اختار الفولدر اللي فيه الصور."))
            return None
        next(path.iterdir(), None)
    except PermissionError:
        error.fail(T("ويندوز مانع البرنامج يفتح الفولدر ده. جرّب فولدر تاني أو غيّر صلاحياته."))
        return None
    except OSError:
        error.fail(T("المسار ده مش صالح. اتأكد من كتابته."))
        return None
    error.clear()
    return path


def explain(tb: str) -> str:
    """Turn a traceback into one sentence a person can act on."""
    last = tb.strip().splitlines()[-1] if tb.strip() else ""
    if "Could not download" in tb:
        return (T("تحميل موديل فهم الصور ما كملش لأن الاتصال بالنت بيقطع. اتأكد من النت واضغط تاني: "
                "التحميل هيكمّل من مكان ما وقف."))
    if "arrived damaged" in tb:
        return T("ملف الموديل نزل تالف. اضغط تاني وهيتحمّل من جديد.")
    if "PermissionError" in tb or "WinError 32" in tb or "WinError 5" in tb:
        return (T("فيه ملف مفتوح في برنامج تاني أو ويندوز مانع الوصول له. "
                "اقفل أي برنامج فاتح الصور (عارض الصور، OneDrive، برنامج تاني بينسخ) وجرّب تاني."))
    if "WinError 112" in tb or "No space left" in tb:
        return T("المساحة خلصت على الهارد اللي فيه فولدر الناتج. فضّي مساحة أو اختار «نقل» بدل «نسخ».")
    if "FileNotFoundError" in tb or "WinError 3" in tb or "WinError 2" in tb:
        return T("فيه ملف أو فولدر اختفى أثناء الشغل (اتنقل أو اتمسح أو الهارد اتفصل). اعمل التحليل من جديد.")
    if "MemoryError" in tb:
        return T("الذاكرة مش مكفية. اقفل برامج تانية وجرّب تاني.")
    if "onnx" in tb.lower() and ("NoSuchFile" in tb or "not exist" in tb.lower()):
        return T("ملفات الموديلات (organizer/models) ناقصة. نزّل المشروع كامل من جديد.")
    return T("حصل خطأ غير متوقع: ") + last


def show_failure(parent: QWidget, tb: str, doing: str = "") -> None:
    """One readable sentence up front; the technical text is behind "Show Details"."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(T("العملية ما كملتش"))
    box.setText((doing + "\n\n" if doing else "") + explain(tb))
    box.setInformativeText(T("ملفاتك سليمة: أي ملف ما اتنقلش لسه في مكانه، واللي اتنقل متسجل وتقدر ترجّعه من «تراجع»."))
    box.setDetailedText(tb)
    box.exec()


def remember_split(split, key: str, default: list[int]) -> None:
    """Panels can be dragged wider / narrower, and the app remembers where you left them."""
    split.setChildrenCollapsible(False)
    split.setHandleWidth(12)
    split.setSizes(load_settings().get(key) or default)
    split.splitterMoved.connect(lambda *_: save_setting(key, split.sizes()))


def thumb_slider(grid: QListWidget, key: str, default: int, text_height: int = 44,
                 text: str = T("حجم الصور")) -> QWidget:
    """A "thumbnail size" slider bound to an icon-mode list; remembers its value."""
    def resize(size: int) -> None:
        grid.setIconSize(QSize(size, size))
        grid.setGridSize(QSize(size + 26, size + text_height))

    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(70, 256)
    slider.setFixedWidth(150)
    slider.setValue(int(load_settings().get(key, default)))
    slider.valueChanged.connect(resize)
    slider.sliderReleased.connect(lambda: save_setting(key, slider.value()))
    resize(slider.value())
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(label(text, wrap=False))
    lay.addWidget(slider)
    box.slider = slider
    return box


# ------------------------------------------------------------ photo panels
def open_file(path) -> None:
    """Open a file in whatever program Windows uses for it."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_with(path) -> None:
    """Windows' own "Open with" window for this file."""
    import subprocess

    subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", str(path)])


def show_in_folder(path) -> None:
    """Open the file's folder in Explorer with the file highlighted."""
    import subprocess

    subprocess.Popen(f'explorer /select,"{Path(path)}"')


def files_to_clipboard(paths, cut: bool = False) -> None:
    """Put the files themselves on the clipboard, as Explorer does: paste them
    in any folder. With *cut*, pasting moves them instead of copying."""
    from PySide6.QtCore import QMimeData, QUrl

    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    effect = (2 if cut else 5).to_bytes(4, "little")  # Windows: 2 = move, 5 = copy
    data.setData('application/x-qt-windows-mime;value="Preferred DropEffect"', effect)
    QApplication.clipboard().setMimeData(data)


def paths_to_clipboard(paths) -> None:
    """Put the files' full addresses on the clipboard as text, one per line."""
    QApplication.clipboard().setText("\n".join(str(Path(p)) for p in paths))


GAP = " " * 18  # keeps an entry's name and its shortcut apart on the longest row


def steady_footer(summary: QLabel, button: QPushButton, widest_text: str) -> None:
    """Text under a photo panel changes as photos are selected. Keep that from
    changing how wide the page wants to be, or the window grows sideways."""
    summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    summary.setMinimumWidth(0)
    button = getattr(button, "main", button)  # a split button keeps its words on its main half
    now = button.text()
    button.setText(widest_text)
    button.setMinimumWidth(button.sizeHint().width())
    button.setText(now)


def easy_deselect(grid: QListWidget) -> None:
    """Esc, or a click on the empty space between items, clears the selection."""
    from PySide6.QtCore import QEvent, QObject

    class _Watcher(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.MouseButtonPress and obj is grid.viewport():
                plain = not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
                if plain and event.button() == Qt.MouseButton.LeftButton and grid.itemAt(event.pos()) is None:
                    grid.clearSelection()
            elif event.type() == QEvent.Type.KeyPress and obj is grid and event.key() == Qt.Key.Key_Escape:
                grid.clearSelection()
                return True
            return False

    grid._deselect_watcher = _Watcher(grid)
    grid.viewport().installEventFilter(grid._deselect_watcher)
    grid.installEventFilter(grid._deselect_watcher)


def file_menu(parent: QWidget, paths: list, clicked, where: QPoint, allow_cut: bool = True, extra=None,
              select_all=None, deselect=None, delete=None) -> None:
    """The right-click menu of a photo. *paths* are the selected files,
    *clicked* the one under the mouse (None on empty space). *extra(menu)*
    may add a page's own entries on top and returns {action: function}.
    *delete(paths)* adds a delete entry."""
    menu = QMenu(parent)
    own = extra(menu) if extra else {}
    if own:
        menu.addSeparator()
    paths = [Path(p) for p in paths]
    n = f" ({len(paths)})" if len(paths) > 1 else ""
    acts = {}
    if clicked is not None:
        acts[menu.addAction(T("فتح"))] = lambda: open_file(clicked)
        acts[menu.addAction(T("فتح بـ…"))] = lambda: open_with(clicked)
        acts[menu.addAction(T("اعرضه في فولدره"))] = lambda: show_in_folder(clicked)
        menu.addSeparator()
    if paths:
        acts[menu.addAction(T("نسخ{0}{1}\tCtrl+C").format(n, GAP))] = lambda: files_to_clipboard(paths)
        if allow_cut:
            acts[menu.addAction(T("قص{0}{1}\tCtrl+X").format(n, GAP))] = lambda: files_to_clipboard(paths, cut=True)
        acts[menu.addAction(T("نسخ العنوان{0}{1}\tCtrl+Shift+C").format(n, GAP))] = lambda: paths_to_clipboard(paths)
        if delete:
            menu.addSeparator()
            acts[menu.addAction(T("حذف{0}{1}\tDel").format(n, GAP))] = lambda: delete(paths)
    if select_all:
        menu.addSeparator()
        acts[menu.addAction(T("تحديد الكل{0}\tCtrl+A").format(GAP))] = select_all
    if deselect and paths:
        acts[menu.addAction(T("إلغاء التحديد{0}\tEsc").format(GAP))] = deselect
    acts.update(own)
    if not acts:
        return
    chosen = menu.exec(where)
    if chosen in acts:
        acts[chosen]()


# How a photo panel deletes: delete_handler(panel, paths, after). The app sets it at start-up,
# so this module does not need to know about the bin.
delete_handler = None


class Toggle(QCheckBox):
    """A switch: for a setting that takes effect the moment it is changed. It is a check box in
    every way but its looks, so isChecked, setChecked and toggled work as usual. A tick on a
    photo or an outing stays a check box: that chooses an item, it does not switch something on."""

    TRACK_W, TRACK_H, GAP = 34, 20, 9

    def sizeHint(self) -> QSize:
        text = self.fontMetrics().size(Qt.TextFlag.TextShowMnemonic, self.text())
        return QSize(self.TRACK_W + self.GAP + text.width() + 2, max(self.TRACK_H, text.height()) + 6)

    minimumSizeHint = sizeHint

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)  # the words switch it too

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        on, live = self.isChecked(), self.isEnabled()
        left = self.width() - self.TRACK_W if rtl else 0
        track = QRectF(left, (self.height() - self.TRACK_H) / 2, self.TRACK_W, self.TRACK_H)
        painter.setPen(Qt.PenStyle.NoPen)
        fill = QColor(c["accent"] if on else c["line"])
        if not live:
            fill.setAlphaF(0.45)
        painter.setBrush(fill)
        painter.drawRoundedRect(track, self.TRACK_H / 2, self.TRACK_H / 2)
        knob = self.TRACK_H - 4
        at_far_end = on != rtl  # on: the knob sits at the end away from where the row starts
        x = track.right() - knob - 2 if at_far_end else track.left() + 2
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QRectF(x, track.top() + 2, knob, knob))
        if self.hasFocus() and self.focusPolicy() != Qt.FocusPolicy.NoFocus and self.property("keyed"):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(c["focus"]), 1.5))
            painter.drawRoundedRect(track.adjusted(-2, -2, 2, 2), self.TRACK_H / 2 + 2, self.TRACK_H / 2 + 2)
        painter.setPen(QColor(c["text"] if live else c["faint"]))
        words = self.rect().adjusted(0, 0, -(self.TRACK_W + self.GAP), 0) if rtl \
            else self.rect().adjusted(self.TRACK_W + self.GAP, 0, 0, 0)
        painter.drawText(words, Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft),
                         self.text())
        painter.end()

    def focusInEvent(self, event) -> None:
        # the ring is for someone moving by keyboard; a click does not need it
        self.setProperty("keyed", event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason))
        super().focusInEvent(event)


class Ring(QWidget):
    """A small round progress mark for beside a field: how far a job has got, as an arc.
    It takes the room of a progress bar's calls (setRange, setValue) and none of its height."""

    def __init__(self, side: int = 22):
        super().__init__()
        self.setFixedSize(side, side)
        self.low, self.high, self.at = 0, 1, 0

    def setRange(self, low: int, high: int) -> None:
        self.low, self.high = low, max(high, low + 1)
        self.update()

    def setValue(self, value: int) -> None:
        self.at = value
        share = self.share()
        self.setToolTip(f"{share:.0%}")
        self.update()

    def share(self) -> float:
        return min(1.0, max(0.0, (self.at - self.low) / (self.high - self.low)))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = 3
        box = QRectF(self.rect()).adjusted(width / 2 + 1, width / 2 + 1, -width / 2 - 1, -width / 2 - 1)
        painter.setPen(QPen(QColor(c["border"]), width))
        painter.drawEllipse(box)
        pen = QPen(QColor(c["accent"]), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(box, 90 * 16, -int(self.share() * 360 * 16))  # from the top, clockwise
        painter.end()


class HintList(QListWidget):
    """A list that says what will appear in it while it is still empty."""

    hint = ""
    _cell: QSize | None = None  # the size a grid cell was asked to be, before it is widened

    # A grid of pictures uses the whole width it has: the columns that fit share it evenly,
    # so a narrow panel shows one centred column and not a column beside an empty strip.
    def setGridSize(self, size: QSize) -> None:
        self._cell = QSize(size)
        self._spread()

    def _spread(self) -> None:
        if self._cell is None or not self._cell.isValid() or self.viewMode() != QListWidget.ViewMode.IconMode:
            if self._cell is not None:
                super().setGridSize(self._cell)
            return
        # the width Qt itself wraps the rows at: the widest the viewport can be, less the room
        # it always keeps for a scroll bar that comes and goes
        room = self.maximumViewportSize().width() - 1
        if self.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded:
            room -= self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, self.verticalScrollBar())
        columns = max(1, room // self._cell.width())
        cell = QSize(max(self._cell.width(), room // columns), self._cell.height())
        if cell != self.gridSize():
            super().setGridSize(cell)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._spread()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.hint and not self.count():
            painter = QPainter(self.viewport())
            painter.setPen(QColor(c["faint"]))
            painter.drawText(self.viewport().rect().adjusted(24, 24, -24, -24),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)
            painter.end()


# Where a photo's small picture comes from: thumb_source(path) -> QImage or None. The app sets it
# at start-up (thumbs.py), so this module does not need to know how thumbnails are kept.
thumb_source = None
KEEP_PICTURES = 900  # pictures a grid holds at once; the ones scrolled far away give their memory back


class ThumbLoader(QObject):
    """Reads thumbnails on one background thread, the most recently asked for first, since
    those are the ones on screen now. One loader serves every grid."""

    ready = Signal(str, QImage)  # the path, and its picture (a null one when there is none)

    def __init__(self):
        super().__init__()
        self._wanted: deque[str] = deque()
        self._wake = threading.Condition()
        threading.Thread(target=self._work, name="thumbnails", daemon=True).start()

    def ask(self, paths: list[str]) -> None:
        """Load these next; whatever was waiting and is not among them is dropped."""
        with self._wake:
            self._wanted = deque(paths)
            self._wake.notify()

    def _work(self) -> None:
        while True:
            with self._wake:
                while not self._wanted:
                    self._wake.wait()
                path = self._wanted.popleft()
            try:
                image = thumb_source(path) if thumb_source else None
            except Exception:
                image = None
            self.ready.emit(path, image if image is not None else QImage())


_loader = None


def thumb_loader() -> ThumbLoader:
    global _loader
    if _loader is None:
        _loader = ThumbLoader()
    return _loader


PHOTO_MIME = "application/x-sortify-photos"  # the paths of dragged photos, one to a line


def dragged_photos(mime) -> list[str]:
    """The photo paths a drag carries, or nothing when it is not one of ours."""
    if mime is None or not mime.hasFormat(PHOTO_MIME):
        return []
    return [line for line in bytes(mime.data(PHOTO_MIME)).decode("utf-8").splitlines() if line]


class SelectionCount(QLabel):
    """How many items of a list are selected, in its corner, while at least *least* are.
    Under the mouse it shows a cross, and a click clears the selection."""

    def __init__(self, view, least: int = 1):
        super().__init__(view)  # not its viewport: that one's children scroll away with the items
        self.view, self.least = view, least
        self.setObjectName("count")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(T("إلغاء التحديد"))
        self.count = 0
        self.hovered = False
        self.hide()
        view.itemSelectionChanged.connect(self.refresh)
        view.viewport().installEventFilter(self)

    def refresh(self):
        count = len(self.view.selectedItems())
        self.setVisible(count >= self.least)
        self.count = count
        if count >= self.least:
            self.write()

    def write(self):
        text = T("{0} محدد").format(self.count)
        self.setText(f"✕  {text}" if self.hovered else text)
        self.adjustSize()
        self.place()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.hovered = True
        self.write()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.hovered = False
        self.write()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.hovered = False  # it hides now, and no leave event comes for a hidden label
            self.view.clearSelection()
            event.accept()

    def place(self):
        area = self.view.viewport().geometry()
        self.move(area.left() + 12, area.bottom() - self.height() - 10)
        self.raise_()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self.place()
        return False


class PhotoGrid(HintList):
    """Every panel that shows photos as thumbnails behaves the same way:

    click, Ctrl+click, Shift+click, drag a box or Ctrl+A to select; double
    click or Enter to open; right-click for open / open with / show in
    folder / copy / cut / copy address / delete; Ctrl+C, Ctrl+X, Ctrl+Shift+C, Del.

    *path_of(item)* says which file an item stands for (default: the text
    kept in the item's user data). *extra(menu, item)* lets a page add its
    own menu entries; it returns {action: function}.
    """

    files_removed = Signal()  # photos shown here were deleted; the page drops them from its own lists

    def __init__(self, path_of=None, extra=None, allow_cut: bool = True, allow_delete: bool = True):
        super().__init__()
        self.path_of = path_of or (lambda item: item.data(Qt.ItemDataRole.UserRole))
        self.extra = extra
        self.allow_cut = allow_cut
        self.allow_delete = allow_delete
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setWordWrap(True)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.setSelectionRectVisible(True)  # drag on empty space to select a block
        # photos wrap to the next row and never run off sideways, also while a box is dragged past the edge
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setWrapping(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.count_tag = SelectionCount(self)
        self.can_drag = False
        # Pictures are loaded for the photos on screen, as in Explorer, and more as the grid scrolls.
        self._lazy: dict[str, QListWidgetItem] = {}  # path -> the item still showing its placeholder
        self._shown: OrderedDict[str, tuple] = OrderedDict()  # path -> (item, placeholder), oldest first
        self._failed: set[str] = set()  # files that gave no picture: not asked for again
        self._look = QTimer(self)
        self._look.setSingleShot(True)
        self._look.setInterval(40)
        self._look.timeout.connect(self.load_visible)
        self.verticalScrollBar().valueChanged.connect(lambda _v: self._look.start())
        self.verticalScrollBar().rangeChanged.connect(lambda _a, _b: self._look.start())
        thumb_loader().ready.connect(self._picture_ready)
        self.setLayoutMode(QListWidget.LayoutMode.Batched)  # thousands of photos are laid out in steps
        self.setBatchSize(400)
        # A box dragged past the top or the bottom pulls the grid along, as in Explorer.
        self._band: QPoint | None = None  # where the mouse is while a box is being dragged
        self._band_timer = QTimer(self)
        self._band_timer.setInterval(30)
        self._band_timer.timeout.connect(self._band_scroll)
        self.itemDoubleClicked.connect(self._open)
        easy_deselect(self)
        self.hint = T("الصور هتظهر هنا")

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self._band_run(False)
        self._band = None
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            # selected photos that can be dragged out are being carried, not boxed
            if not (self.can_drag and item is not None and item.isSelected()):
                self._band = pos

    def mouseMoveEvent(self, event) -> None:
        if self._band is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._band = event.position().toPoint()
            outside = not 0 <= self._band.y() <= self.viewport().height()
            if outside and not self._band_timer.isActive():
                self._band_run(True)
            elif not outside:
                self._band_run(False)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._band = None
        self._band_run(False)
        super().mouseReleaseEvent(event)

    def hideEvent(self, event) -> None:
        self._band = None
        self._band_run(False)
        super().hideEvent(event)

    def _band_run(self, on: bool) -> None:
        """Start or stop following the mouse past the edge. Qt's own scrolling near the edges is
        off meanwhile: it would answer every step of ours with one of its own."""
        if on == self._band_timer.isActive():
            return
        self.setAutoScroll(not on)
        if on:
            self._band_timer.start()
        else:
            self._band_timer.stop()

    def _band_scroll(self) -> None:
        """Scroll towards the mouse held past the edge, faster the farther out it is, and
        stretch the box to where the mouse now points."""
        if self._band is None:
            self._band_run(False)
            return
        y, height = self._band.y(), self.viewport().height()
        past = -y if y < 0 else y - height
        if past <= 0:
            self._band_run(False)
            return
        step = min(120, 10 + past // 2)
        bar = self.verticalScrollBar()
        before = bar.value()
        bar.setValue(before + (-step if y < 0 else step))
        if bar.value() == before:
            return  # at the end: nothing more to reach
        where = QPointF(self._band)
        move = QMouseEvent(QEvent.Type.MouseMove, where, QPointF(self.viewport().mapToGlobal(self._band)),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, QApplication.keyboardModifiers())
        QApplication.sendEvent(self.viewport(), move)

    def add_photo(self, item: QListWidgetItem, path) -> None:
        """Add *item*, whose picture is the thumbnail of the file at *path*. The item keeps the
        icon it has until its picture is needed and read."""
        self.addItem(item)
        self._lazy[str(path)] = item
        self._look.start()

    def clear(self) -> None:
        self._lazy.clear()
        self._shown.clear()
        super().clear()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._look.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._look.start()

    def _on_screen(self, ahead: int = 1) -> list[QListWidgetItem]:
        """The items in view and *ahead* screens below, found by probing the grid's cells."""
        area, cell = self.viewport().rect(), self.gridSize()
        if not cell.isValid() or cell.isEmpty():
            cell = QSize(self.iconSize().width() + 26, self.iconSize().height() + 44)
        found, seen = [], set()
        y = cell.height() // 2
        while y < area.height() * (1 + ahead):
            x = cell.width() // 2
            row_has = False
            while x < area.width():
                item = self.itemAt(QPoint(x, y)) if y < area.height() else self._item_below(x, y)
                if item is not None and id(item) not in seen:
                    seen.add(id(item))
                    found.append(item)
                    row_has = True
                x += cell.width()
            if not row_has and y >= area.height():
                break
            y += cell.height()
        return found

    def _item_below(self, x: int, y: int):
        index = self.indexAt(QPoint(x, y))  # indexAt also answers for points past the viewport's edge
        return self.item(index.row()) if index.isValid() else None

    def load_visible(self) -> None:
        if not self._lazy or not self.isVisible():
            return
        wanted = []
        for item in self._on_screen():
            path = self._lazy_path(item)
            if path and path not in self._failed:
                wanted.append(path)
        if wanted:
            thumb_loader().ask(wanted)

    def _lazy_path(self, item) -> str | None:
        """The path *item* is still waiting for a picture of, or None."""
        path = self._path(item)
        key = str(path) if path is not None else ""
        return key if key and self._lazy.get(key) is item else None

    def _picture_ready(self, path: str, image: QImage) -> None:
        item = self._lazy.get(path)
        if item is None:
            return  # another grid's photo, or one that left this grid meanwhile
        if image.isNull():
            self._failed.add(path)
            return
        del self._lazy[path]
        self._shown[path] = (item, item.icon())
        self._set_icon(item, QIcon(QPixmap.fromImage(image)))
        if len(self._shown) > KEEP_PICTURES:
            self._forget_far()

    def _forget_far(self) -> None:
        """Give back the pictures loaded longest ago that are not on screen now."""
        near = {id(item) for item in self._on_screen()}
        for path in list(self._shown):
            if len(self._shown) <= KEEP_PICTURES * 3 // 4:
                break
            item, placeholder = self._shown[path]
            if id(item) in near:
                continue
            del self._shown[path]
            self._set_icon(item, placeholder)
            self._lazy[path] = item

    def _set_icon(self, item, icon) -> None:
        """Change a picture without telling the page an item changed: nothing the user set did."""
        held = self.blockSignals(True)
        try:
            item.setIcon(icon)
        finally:
            self.blockSignals(held)

    def enable_drag(self) -> None:
        """Let the selected photos be dragged out of the grid, onto something that takes them."""
        self.can_drag = True
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragOnly)

    def startDrag(self, actions) -> None:
        paths = self.paths() if self.can_drag else []
        if not paths:
            return
        mime = QMimeData()
        mime.setData(PHOTO_MIME, "\n".join(str(p) for p in paths).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        shown = self.currentItem()
        if shown is not None and not shown.icon().isNull():
            drag.setPixmap(shown.icon().pixmap(72, 72))
        drag.exec(Qt.DropAction.MoveAction)

    def _path(self, item) -> Path | None:
        got = self.path_of(item) if item is not None else None
        return Path(got) if got else None

    def paths(self) -> list[Path]:
        """The selected files, in the order shown."""
        rows = sorted(self.selectedItems(), key=self.row)
        return [p for p in map(self._path, rows) if p is not None]

    def _open(self, item) -> None:
        path = self._path(item)
        if path is not None:
            open_file(path)

    def _menu(self, pos: QPoint) -> None:
        item = self.itemAt(pos)
        if item is not None and not item.isSelected():  # like Explorer: right-click picks the photo
            self.clearSelection()
            item.setSelected(True)
        extra = (lambda menu: self.extra(menu, item) or {}) if self.extra else None
        file_menu(self, self.paths(), self._path(item), self.viewport().mapToGlobal(pos),
                  self.allow_cut, extra, self.selectAll if self.count() else None, self.clearSelection,
                  self.delete if self.allow_delete and delete_handler else None)

    def delete(self, paths: list[Path]) -> None:
        delete_handler(self, paths, self.drop_missing)

    def drop_missing(self) -> None:
        """Take photos whose files are gone off the grid."""
        before = self.count()
        for i in range(before - 1, -1, -1):
            path = self._path(self.item(i))
            if path is not None and not path.exists():
                self.takeItem(i)
        if self.count() != before:
            self.files_removed.emit()

    def keyPressEvent(self, event) -> None:
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        paths = self.paths()
        if ctrl and event.key() == Qt.Key.Key_C and paths:
            paths_to_clipboard(paths) if shift else files_to_clipboard(paths)
        elif ctrl and event.key() == Qt.Key.Key_X and paths and self.allow_cut:
            files_to_clipboard(paths, cut=True)
        elif event.key() == Qt.Key.Key_Delete and paths and self.allow_delete and delete_handler:
            self.delete(paths)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentItem() is not None:
            self._open(self.currentItem())
        else:
            super().keyPressEvent(event)

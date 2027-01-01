"""Look and feel shared by every page: light / dark colours, stylesheet, building blocks."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRect, QSize, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QIcon, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
    QLayout, QLineEdit, QListWidget, QMessageBox, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
    QMenu,
    QSizePolicy,
    QAbstractItemView,
)

from app_paths import app_root

UI_DIR = app_root() / "ui"
SETTINGS = UI_DIR / "settings.json"

# Palette from the user: indigo, periwinkle, lavender, pink, ice. Light uses it as sent.
# Dark keeps the same hues and flips the light and dark roles.
THEMES = {
    "dark": dict(
        bg="#24255a", side="#1c1d45", surface="#34366f", raised="#45488a", pearl="#3a3c78", border="#6064ae",
        line="#9f92c7", text="#f6f7fb", muted="#ebc9e1", faint="#b7a8d4", accent="#c9b6e0", accent_hi="#ebc9e1",
        focus="#c9b6e0", ok="#c9b6e0", ok_hi="#ebc9e1", bad="#ff8d86", select="#45488a", hover="#45488a",
        handle="#6064ae", handle_hi="#ebc9e1", on_accent="#2b2c6c", card_line="#9f92c7", shadow="#12132e",
        grad_top="#1c1d45", grad_mid="#2b2c6c", grad_bottom="#6064ae",
    ),
    "light": dict(
        bg="#f6f7fb", side="#f8eef6", surface="#ffffff", raised="#f8eef6", pearl="#fbf7fc", border="#c9b8d8",
        line="#9f92c7", text="#2b2c6c", muted="#6064ae", faint="#8d86b4", accent="#2b2c6c", accent_hi="#6064ae",
        focus="#6064ae", ok="#2b2c6c", ok_hi="#6064ae", bad="#c4334a", select="#ebc9e1", hover="#f3e4f0",
        handle="#c9b8d8", handle_hi="#2b2c6c", on_accent="#ffffff", card_line="#6064ae", shadow="#2b2c6c",
        grad_top="#f6f7fb", grad_mid="#f3e4f0", grad_bottom="#ebc9e1",
    ),
}
c = dict(THEMES["dark"])  # the colours in use; updated by apply_theme
mode = "dark"

ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
ICON_SORT, ICON_CLEAN, ICON_PEOPLE = "\uE8B7", "\uE74D", "\uE716"
ICON_PHONE = "\uE8EA"
ICON_SEARCH = "\uE721"
ICON_SETTINGS = "\uE713"
ICON_FOLDER, ICON_FIND = "\uE838", "\uE721"
ICON_BACKUP = "\uE73E"  # a tick: "is it all there?"
ICON_SUN, ICON_MOON = "\uE706", "\uE708"
ICON_BACK = "\uE72B"
ICON_TRASH = "\uE74D"

_QSS = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", "Tahoma"; font-size: 10pt; color: @text; }
QMainWindow { background: @bg; }
QWidget#shell, QWidget#page, QStackedWidget, QWidget#plain, QWidget#topBar { background: transparent; }
QToolTip { background: @surface; color: @text; border: 1px solid @border; padding: 6px 8px; }

QFrame#sidebar { background: @side; border: none; }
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
QLabel#stepDone { color: @muted; }
QLabel#stepOff { color: @faint; }
QLabel#dotOn { background: @accent; color: @on_accent; border-radius: 12px; font-weight: 600; }
QLabel#dotDone { background: @text; color: @bg; border-radius: 12px; font-weight: 600; }
QLabel#dotOff { background: @raised; color: @muted; border-radius: 12px; }
QFrame#stepLine { background: @border; max-height: 1px; min-height: 1px; border: none; }

QListWidget#nav { background: transparent; border: none; outline: 0; }
QListWidget#nav::item { padding: 9px 12px; margin: 1px 0; border-radius: 8px; color: @text; border: none; }
QListWidget#nav::item:hover { background: @hover; }
QListWidget#nav::item:selected { background: @hover; color: @text; font-weight: 600; border: none; }

QFrame#card { background: @surface; border: 1px solid @border; border-radius: 18px; }
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton { background: transparent; }
QFrame#featureCard { background: @surface; border: 3px solid @card_line; border-radius: 22px; }
QFrame#featureCard[hot="true"] { border: 3px solid @accent_hi; background: @surface; }
QFrame#featureCard QLabel { background: transparent; }
QFrame#choiceCard { background: @surface; border: 3px solid @card_line; border-radius: 18px; }
QFrame#choiceCard[hot="true"] { border: 3px solid @accent_hi; background: @surface; }
QFrame#choiceCard QLabel { background: transparent; }
QLabel#choiceIcon { background: @raised; border-radius: 12px; }
QFrame#peoplePane { background: @surface; border: 1px solid @border; border-radius: 18px; }
QFrame#peoplePane QLabel, QFrame#peoplePane QRadioButton, QFrame#peoplePane QCheckBox { background: transparent; }
QFrame#peoplePane QListWidget { border: none; border-radius: 12px; background: transparent; }
QFrame#choiceSeg { background: @raised; border: 1px solid @border; border-radius: 11px; }
QFrame#choiceSeg QPushButton[seg="true"] { padding: 6px 10px; color: @text; }
QFrame#choiceSeg QPushButton[seg="true"]:checked { background: @accent; border-color: @accent; color: @on_accent; font-weight: 600; }
QFrame#recentCard { background: @surface; border: 1px solid @border; border-radius: 14px; }
QFrame#recentCard:hover { background: @raised; }
QFrame#recentCard QLabel { background: transparent; }
QGraphicsView#recentDeck { background: transparent; border: none; }
QToolButton#gearBtn, QToolButton#starBtn, QToolButton#backBtn, QToolButton#slideBtn { background: transparent; border: 1px solid transparent; border-radius: 11px; padding: 6px; }
QToolButton#gearBtn:hover, QToolButton#starBtn:hover, QToolButton#backBtn:hover, QToolButton#slideBtn:hover { background: @hover; }
QToolButton#slideBtn { background: @raised; border: 1px solid @border; border-radius: 16px; }
QToolButton#slideBtn:disabled { color: @faint; }
QWidget#topBar { background: transparent; }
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
QPushButton[kind="primary"], QPushButton[kind="go"] { background: @accent; border: 1px solid @accent; color: @on_accent; border-radius: 22px; padding: 12px 32px; min-height: 40px; font-size: 13pt; font-weight: 700; }
QPushButton[kind="primary"]:hover, QPushButton[kind="go"]:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton[kind="primary"]:pressed, QPushButton[kind="go"]:pressed { background: @accent; border-color: @accent; }
QPushButton[kind="primary"]:disabled, QPushButton[kind="go"]:disabled { background: @raised; border-color: @raised; color: @faint; }
QPushButton[kind="back"] { background: @surface; border: 1px solid @border; border-radius: 22px; padding: 12px 28px; min-height: 40px; color: @text; font-size: 13pt; font-weight: 700; }
QPushButton[kind="back"]:hover { background: @raised; border-color: @card_line; }
QPushButton[kind="back"]:pressed { background: @hover; }
QPushButton[kind="back"]:disabled { color: @faint; }
QPushButton#backBtn { background: @surface; border: 1px solid @border; border-radius: 14px; padding: 8px 16px 8px 12px; min-height: 28px; color: @text; font-size: 11pt; font-weight: 700; }
QPushButton#backBtn:hover { background: @raised; border-color: @card_line; }
QPushButton#backBtn:pressed { background: @hover; }
QPushButton#backBtn:disabled { color: @faint; }
QPushButton#stopBtn { background: @surface; border: 1px solid @border; border-radius: 12px; padding: 8px 28px; color: @text; font-weight: 600; min-height: 22px; }
QPushButton#stopBtn:hover { background: @raised; border-color: @card_line; }
QPushButton#stopBtn:pressed { background: @hover; }
QPushButton#pickBtn { background: @accent; border: 1px solid @accent; color: @on_accent; border-radius: 16px; padding: 14px 22px; min-height: 28px; font-size: 12pt; font-weight: 600; }
QPushButton#pickBtn:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton#pickBtn:pressed { background: @accent; border-color: @accent; }
QPushButton#nextBtn { background: @accent; border: 1px solid @accent; color: @on_accent; border-radius: 22px; padding: 12px 36px; min-height: 40px; font-size: 13pt; font-weight: 700; }
QPushButton#applyBtn { background: @accent; border: 1px solid @accent; color: @on_accent; border-radius: 22px; padding: 12px 26px; min-height: 44px; font-size: 14pt; font-weight: 700; }
QPushButton#applyBtn:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton#applyBtn:pressed { background: @accent; border-color: @accent; }
QPushButton#applyBtn:disabled { background: @raised; border-color: @raised; color: @faint; }
QPushButton#backStepBtn { background: @surface; border: 1px solid @border; border-radius: 22px; padding: 12px 22px; min-height: 44px; color: @text; font-size: 13pt; font-weight: 700; }
QPushButton#backStepBtn:hover { background: @hover; border-color: @accent; color: @text; }
QPushButton#backStepBtn:pressed { background: @raised; border-color: @accent; }
QPushButton#backStepBtn:disabled { color: @faint; }
QPushButton#nextBtn:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton#nextBtn:disabled { background: @raised; border-color: @raised; color: @faint; }
QPushButton[kind="quiet"] { background: transparent; border: 1px solid transparent; color: @accent; padding: 7px 8px; }
QPushButton[kind="quiet"]:hover { color: @accent_hi; text-decoration: underline; background: transparent; }
QPushButton[kind="quiet"]:disabled { color: @faint; }
QToolButton#fold { background: transparent; border: none; color: @muted; font-size: 9pt; font-weight: 600; padding: 2px; }
QToolButton#fold:hover { color: @text; }

QFrame#seg { background: @raised; border: none; border-radius: 11px; }
QPushButton[seg="true"] { background: transparent; border: 2px solid transparent; border-radius: 9px; padding: 5px 15px; color: @muted; }
QPushButton[seg="true"]:hover { color: @text; background: transparent; }
QPushButton[seg="true"]:checked { background: @surface; border-color: @focus; color: @text; font-weight: 600; }
QPushButton[seg="true"]:disabled { color: @faint; }
QPushButton[seg="true"]:checked:disabled { border-color: @border; color: @muted; }

QLineEdit, QSpinBox, QDoubleSpinBox { background: @surface; border: 1px solid @border; border-radius: 11px; padding: 7px 12px; min-height: 20px; selection-background-color: @accent; selection-color: @on_accent; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid @focus; padding: 6px 11px; }
QLineEdit#search { border-radius: 18px; padding: 8px 16px; }
QLineEdit#search:focus { padding: 7px 15px; }
QLineEdit#findBar { border-radius: 24px; padding: 12px 18px; font-size: 12pt; min-height: 28px; }
QLineEdit#findBar:focus { padding: 11px 17px; }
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
QSlider::sub-page:horizontal { background: @accent; border-radius: 1px; }

QTreeWidget, QListWidget, QScrollArea { background: @surface; border: 1px solid @border; border-radius: 18px; outline: 0; padding: 6px; }
QWidget#treePanel { background: @surface; border: 1px solid @border; border-radius: 18px; }
QWidget#treePanel QTreeWidget { background: transparent; border: none; border-radius: 0; padding: 4px 6px 6px 6px; }
QListWidget#nav { padding: 0; }
QScrollArea#bare { background: transparent; border: none; padding: 0; }
QScrollArea#bare > QWidget > QWidget { background: transparent; }
QTreeWidget::item { padding: 9px 4px; min-height: 26px; }
QWidget#treeHead { background: transparent; border: none; border-bottom: 1px solid @border; }
QWidget#treeHead QLabel { background: transparent; color: @muted; font-weight: 600; padding: 8px 6px; }
QPushButton#treePick { background: @raised; border: 1px solid @border; border-radius: 10px; padding: 5px 10px; min-height: 22px; font-size: 9.5pt; font-weight: 700; color: @text; }
QPushButton#treePick:hover { background: @hover; border-color: @card_line; }
QPushButton#treePick:disabled { color: @faint; }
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
QMenu::item:selected { background: @accent; color: @on_accent; }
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


def pictures_dir() -> Path:
    """The Windows Pictures folder. Created when it is missing."""
    raw = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    path = Path(raw) if raw else Path.home() / "Pictures"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_sort_dest() -> Path:
    """Where sorted photos go unless the user picks another folder.

    The saved settings path wins. Otherwise the folder is Pictures\\Sortify,
    and that folder is created if it is not there yet.
    """
    saved = str(load_settings().get("sort_dest") or "").strip().strip('"')
    path = Path(saved) if saved else pictures_dir() / "Sortify"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sort_dest_for(source: str = "") -> Path:
    """Default output folder, moved aside when it would land inside the photos folder."""
    dest = default_sort_dest()
    text = source.strip().strip('"')
    if not text:
        return dest
    src = Path(text)
    try:
        src_r, dest_r = src.resolve(), dest.resolve()
    except OSError:
        return dest
    if dest_r != src_r and src_r not in dest_r.parents:
        return dest
    alt = src_r.parent / "Sortify"
    try:
        alt_r = alt.resolve()
    except OSError:
        alt_r = alt
    if alt_r == src_r or src_r in alt_r.parents:
        alt = src_r.with_name(src_r.name + " - sorted")
    alt.mkdir(parents=True, exist_ok=True)
    return alt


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
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(c["on_accent"]))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["faint"]))
    app.setPalette(pal)

    qss = _QSS.replace("@check", _check_image()).replace("@grip", _grip_image())
    for key in sorted(c, key=len, reverse=True):
        qss = qss.replace("@" + key, c[key])
    app.setStyleSheet(qss)
    for widget in app.topLevelWidgets():
        widget.update()
    return mode


def _check_image() -> str:
    UI_DIR.mkdir(parents=True, exist_ok=True)
    path = UI_DIR / "check.png"
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = painter.pen()
    pen.setColor(QColor(c["on_accent"]))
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


class GradientCanvas(QWidget):
    """Window background: a soft wash through the current theme colours."""

    def __init__(self):
        super().__init__()
        self.setObjectName("shell")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event):
        painter = QPainter(self)
        wash = QLinearGradient(0, 0, self.width() * 0.18, self.height())
        wash.setColorAt(0.0, QColor(c["grad_top"]))
        wash.setColorAt(0.48, QColor(c["grad_mid"]))
        wash.setColorAt(1.0, QColor(c["grad_bottom"]))
        painter.fillRect(self.rect(), wash)
        painter.end()


# ------------------------------------------------------ building blocks

def kind(button: QPushButton, name: str) -> QPushButton:
    """primary = the main step, go = commits changes, back = step back, quiet = secondary."""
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


def memory_icon(size: int = 22, colour: str | None = None) -> QIcon:
    """A small photo frame: the app's saved faces."""
    side = size * 2
    pix = QPixmap(side, side)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ink = QColor(colour or c["text"])
    pen = QPen(ink, max(2.2, size * 0.12))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    frame = QRect(int(side * 0.14), int(side * 0.16), int(side * 0.72), int(side * 0.68))
    painter.drawRoundedRect(frame, side * 0.08, side * 0.08)
    painter.drawEllipse(QRect(int(side * 0.38), int(side * 0.28), int(side * 0.24), int(side * 0.24)))
    painter.drawArc(QRect(int(side * 0.28), int(side * 0.50), int(side * 0.44), int(side * 0.28)), 20 * 16, 140 * 16)
    painter.end()
    return QIcon(pix)


def import_phone_icon(size: int = 22, colour: str | None = None) -> QIcon:
    """A phone with an arrow coming out of it: import photos from the phone."""
    side = size * 2
    pix = QPixmap(side, side)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    ink = QColor(colour or c["text"])
    pen = QPen(ink, max(2.2, size * 0.12))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    phone = QRect(int(side * 0.10), int(side * 0.08), int(side * 0.46), int(side * 0.78))
    painter.drawRoundedRect(phone, side * 0.08, side * 0.08)
    painter.drawLine(int(side * 0.24), int(side * 0.18), int(side * 0.42), int(side * 0.18))
    # Arrow leaving the phone, pointing down-right: photos coming onto the computer.
    painter.drawLine(int(side * 0.50), int(side * 0.52), int(side * 0.86), int(side * 0.52))
    head = QPainterPath()
    head.moveTo(side * 0.72, side * 0.38)
    head.lineTo(side * 0.90, side * 0.52)
    head.lineTo(side * 0.72, side * 0.66)
    painter.drawPath(head)
    painter.end()
    return QIcon(pix)


def browse(edit: QLineEdit, slot, tip: str = "اختيار فولدر…") -> QLineEdit:
    """A folder icon inside the field opens the chooser: no separate button beside it."""
    act = edit.addAction(glyph_icon(ICON_FOLDER, 18, c["muted"]), QLineEdit.ActionPosition.TrailingPosition)
    act.setToolTip(tip)
    act.triggered.connect(lambda *_: slot())
    edit._browse = act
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
            b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
        self.set(value or options[0][0])
        self.group.buttonClicked.connect(lambda _b: self.changed.emit(self.value()))

    def value(self) -> str:
        return next(k for k, b in self.buttons.items() if b.isChecked())

    def set(self, key: str) -> None:
        self.buttons[key].setChecked(True)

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
        lay.addWidget(label(question, "ask", wrap=True))
        self.answers = QHBoxLayout()
        self.seg = Segmented(options, value)
        self.answers.addWidget(self.seg)
        self.answers.addStretch(1)
        lay.addLayout(self.answers)
        self.result = label("", "outcome")
        lay.addWidget(self.result)
        if extra is not None:
            lay.addWidget(extra)
        self.seg.changed.connect(lambda _v: (self.refresh(), self.changed.emit()))
        self.refresh()

    def value(self) -> str:
        return self.seg.value()

    def set_value(self, key: str) -> None:
        if key in self.seg.buttons:
            self.seg.set(key)
            self.refresh()

    def add_answer_widget(self, widget: QWidget) -> None:
        """Put a control on the same row as the answers."""
        self.answers.addWidget(widget)

    def refresh(self, note: str | None = None) -> None:
        self.result.setText("← " + (note or self.outcome[self.value()]))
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


class PercentRing(QWidget):
    """A round progress dial: the ring fills from 0 to 100, and an inner arc keeps turning."""

    def __init__(self):
        super().__init__()
        self._percent = 0
        self._angle = 0
        self._spinning = False
        self.setFixedSize(196, 196)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_percent(self, value: int) -> None:
        self._percent = max(0, min(100, int(value)))
        self.update()

    def percent(self) -> int:
        return self._percent

    def set_spinning(self, on: bool) -> None:
        self._spinning = on
        if on:
            self._timer.start(30)
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._angle = (self._angle + 8) % 360
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        box = QRect((self.width() - side) // 2 + 14, (self.height() - side) // 2 + 14, side - 28, side - 28)
        track = QPen(QColor(c["border"]), 10)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(box, 0, 360 * 16)
        fill = QPen(QColor(c["accent"]), 10)
        fill.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(fill)
        painter.drawArc(box, 90 * 16, -int(self._percent * 3.6 * 16))
        if self._spinning:
            inner = box.adjusted(22, 22, -22, -22)
            spin = QPen(QColor(c["accent_hi"]), 4)
            spin.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(spin)
            painter.drawArc(inner, -self._angle * 16, 80 * 16)
        painter.setPen(QColor(c["text"]))
        font = QFont(self.font())
        font.setPixelSize(28)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self._percent}%")
        painter.end()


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
            name.setObjectName("stepOn" if i == current else "stepDone" if i < current else "stepOff")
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


def folder_or_fail(error: FieldError, what: str = "الفولدر"):
    """The folder typed in the input, or None after marking the input red."""
    text = error.edit.text().strip().strip('"')
    if not text:
        error.fail(f"الخانة دي فاضية. اكتب مسار {what} أو دوس «اختيار…».")
        return None
    path = Path(text)
    try:
        if not path.exists():
            error.fail(f"مفيش فولدر بالمسار ده. اتأكد إنه مكتوب صح، وإن الهارد أو الفلاشة متوصلة.")
            return None
        if not path.is_dir():
            error.fail("ده ملف مش فولدر. اختار الفولدر اللي فيه الصور.")
            return None
        next(path.iterdir(), None)
    except PermissionError:
        error.fail("ويندوز مانع البرنامج يفتح الفولدر ده. جرّب فولدر تاني أو غيّر صلاحياته.")
        return None
    except OSError:
        error.fail("المسار ده مش صالح. اتأكد من كتابته.")
        return None
    error.clear()
    return path


def explain(tb: str) -> str:
    """Turn a traceback into one sentence a person can act on."""
    last = tb.strip().splitlines()[-1] if tb.strip() else ""
    if "Could not download" in tb:
        return ("تحميل موديل فهم الصور ما كملش لأن الاتصال بالنت بيقطع. اتأكد من النت واضغط تاني: "
                "التحميل هيكمّل من مكان ما وقف.")
    if "arrived damaged" in tb:
        return "ملف الموديل نزل تالف. اضغط تاني وهيتحمّل من جديد."
    if "PermissionError" in tb or "WinError 32" in tb or "WinError 5" in tb:
        return ("فيه ملف مفتوح في برنامج تاني أو ويندوز مانع الوصول له. "
                "اقفل أي برنامج فاتح الصور (عارض الصور، OneDrive، برنامج تاني بينسخ) وجرّب تاني.")
    if "WinError 112" in tb or "No space left" in tb:
        return "المساحة خلصت على الهارد اللي فيه فولدر الناتج. فضّي مساحة أو اختار «نقل» بدل «نسخ»."
    if "FileNotFoundError" in tb or "WinError 3" in tb or "WinError 2" in tb:
        return "فيه ملف أو فولدر اختفى أثناء الشغل (اتنقل أو اتمسح أو الهارد اتفصل). اعمل التحليل من جديد."
    if "MemoryError" in tb:
        return "الذاكرة مش مكفية. اقفل برامج تانية وجرّب تاني."
    if "onnx" in tb.lower() and ("NoSuchFile" in tb or "not exist" in tb.lower()):
        return "ملفات الموديلات (organizer/models) ناقصة. نزّل المشروع كامل من جديد."
    return "حصل خطأ غير متوقع: " + last


def show_failure(parent: QWidget, tb: str, doing: str = "") -> None:
    """One readable sentence up front; the technical text is behind "Show Details"."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("العملية ما كملتش")
    box.setText((doing + "\n\n" if doing else "") + explain(tb))
    box.setInformativeText("ملفاتك سليمة: أي ملف ما اتنقلش لسه في مكانه، واللي اتنقل متسجل وتقدر ترجّعه من «تراجع».")
    box.setDetailedText(tb)
    box.exec()


def remember_split(split, key: str, default: list[int]) -> None:
    """Panels can be dragged wider / narrower, and the app remembers where you left them."""
    split.setChildrenCollapsible(False)
    split.setHandleWidth(12)
    split.setSizes(load_settings().get(key) or default)
    split.splitterMoved.connect(lambda *_: save_setting(key, split.sizes()))


def thumb_slider(grid: QListWidget, key: str, default: int, text_height: int = 44,
                 text: str = "حجم الصور") -> QWidget:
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
PHOTO_MIME = "application/x-sortify-photos"


def steady_footer(summary: QLabel, button: QPushButton, widest_text: str) -> None:
    """Text under a photo panel changes as photos are selected. Keep that from
    changing how wide the page wants to be, or the window grows sideways."""
    summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    summary.setMinimumWidth(0)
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
              select_all=None, deselect=None, allow_delete: bool = True) -> None:
    """The right-click menu of a photo. *paths* are the selected files,
    *clicked* the one under the mouse (None on empty space). *extra(menu)*
    may add a page's own entries on top and returns {action: function}."""
    menu = QMenu(parent)
    # Left column is the English shortcut; right column is the Arabic label.
    menu.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    own = extra(menu) if extra else {}
    if own:
        menu.addSeparator()
    paths = [Path(p) for p in paths]
    n = f" ({len(paths)})" if len(paths) > 1 else ""
    acts = {}

    def add(text: str, shortcut: str = ""):
        return menu.addAction(f"{shortcut}\t{text}" if shortcut else f"\t{text}")

    if clicked is not None:
        acts[add("فتح")] = lambda: open_file(clicked)
        acts[add("فتح بـ…")] = lambda: open_with(clicked)
        acts[add("اعرضه في فولدره")] = lambda: show_in_folder(clicked)
        menu.addSeparator()
    if paths:
        acts[add(f"نسخ{n}", "Ctrl+C")] = lambda: files_to_clipboard(paths)
        if allow_cut:
            acts[add(f"قص{n}", "Ctrl+X")] = lambda: files_to_clipboard(paths, cut=True)
        acts[add(f"نسخ العنوان{n}", "Ctrl+Shift+C")] = lambda: paths_to_clipboard(paths)
        if allow_delete:
            menu.addSeparator()
            acts[add(f"حذف{n}", "Del")] = lambda: _delete_photos(parent, paths)
    if select_all:
        menu.addSeparator()
        acts[add("تحديد الكل", "Ctrl+A")] = select_all
    if deselect and paths:
        acts[add("إلغاء التحديد", "Esc")] = deselect
    acts.update(own)
    if not acts:
        return
    chosen = menu.exec(where)
    if chosen in acts:
        acts[chosen]()


def _delete_photos(parent, paths) -> None:
    from trash_page import ask_delete

    after = parent.drop_missing if hasattr(parent, "drop_missing") else None
    ask_delete(parent, paths, after)


class HintList(QListWidget):
    """A list that says what will appear in it while it is still empty."""

    hint = ""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.hint and not self.count():
            painter = QPainter(self.viewport())
            painter.setPen(QColor(c["faint"]))
            painter.drawText(self.viewport().rect().adjusted(24, 24, -24, -24),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)
            painter.end()


class _ThumbLoad(QThread):
    """Read thumbnail files off the window thread."""

    loaded = Signal(int, str, object)

    def __init__(self, generation: int, jobs: list, side: int):
        super().__init__()
        self.generation = generation
        self.jobs = jobs
        self.side = side

    def run(self):
        for path, source in self.jobs:
            if self.isInterruptionRequested():
                return
            image = QImage()
            if source:
                image = QImage(str(source))
            if image.isNull() and path:
                reader = QImageReader(str(path))
                reader.setAutoTransform(True)
                reader.setScaledSize(QSize(self.side, self.side))
                image = reader.read()
            elif not image.isNull():
                image = image.scaled(
                    self.side, self.side,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            self.loaded.emit(self.generation, str(path), image)


class PhotoGrid(HintList):
    """Every panel that shows photos as thumbnails behaves the same way:

    click, Ctrl+click, Shift+click, drag a box or Ctrl+A to select; double
    click or Enter to open; right-click for open / open with / show in
    folder / copy / cut / copy address / delete; Ctrl+C, Ctrl+X, Ctrl+Shift+C, Del.

    *path_of(item)* says which file an item stands for (default: the text
    kept in the item's user data). *extra(menu, item)* lets a page add its
    own menu entries; it returns {action: function}.
    """

    files_removed = Signal()

    def __init__(self, path_of=None, extra=None, allow_cut: bool = True, allow_delete: bool = True):
        super().__init__()
        self.path_of = path_of or (lambda item: item.data(Qt.ItemDataRole.UserRole))
        self.extra = extra
        self.allow_cut = allow_cut
        self.allow_delete = allow_delete
        self.drag_photos = False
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
        self.setAutoScroll(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemDoubleClicked.connect(self._open)
        easy_deselect(self)
        self.hint = "الصور هتظهر هنا"
        self._lazy = False
        self._thumb_source = None
        self._thumb_gen = 0
        self._thumb_job = None
        self._thumb_cache: dict[str, QIcon] = {}
        self._thumb_wait = QTimer(self)
        self._thumb_wait.setSingleShot(True)
        self._thumb_wait.timeout.connect(self._load_visible_thumbs)
        self.verticalScrollBar().valueChanged.connect(lambda _v: self._thumb_wait.start(30))
        self._banding = False
        self._band_pos = QPoint()
        self._band_scroll = QTimer(self)
        self._band_scroll.setInterval(16)
        self._band_scroll.timeout.connect(self._scroll_selection_band)

    def use_lazy_thumbs(self, source) -> None:
        """Load pictures as they scroll into view, instead of all at once."""
        self._lazy = True
        self._thumb_source = source

    def enable_photo_drag(self) -> None:
        """Selected photos can be dragged onto another folder."""
        self.drag_photos = True
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def startDrag(self, supportedActions) -> None:
        if not self.drag_photos:
            return
        paths = self.paths()
        if not paths:
            return
        mime = QMimeData()
        mime.setData(PHOTO_MIME, "\n".join(str(path) for path in paths).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        if self.currentItem() is not None and not self.currentItem().icon().isNull():
            drag.setPixmap(self.currentItem().icon().pixmap(72, 72))
        drag.exec(Qt.DropAction.MoveAction)

    def placeholder_icon(self) -> QIcon:
        side = max(self.iconSize().width(), 96)
        pix = QPixmap(side, side)
        pix.fill(QColor(c["raised"]))
        return QIcon(pix)

    def request_thumbs(self) -> None:
        if self._lazy:
            self._thumb_wait.start(0)

    def clear(self) -> None:
        self._thumb_gen += 1
        if self._thumb_job is not None and self._thumb_job.isRunning():
            self._thumb_job.requestInterruption()
        super().clear()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._lazy:
            self._thumb_wait.start(30)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._lazy:
            self._thumb_wait.start(0)

    def _visible_items(self) -> list:
        view = self.viewport().rect().adjusted(0, -self.viewport().height(), 0, self.viewport().height())
        found = []
        for i in range(self.count()):
            item = self.item(i)
            if item is not None and self.visualItemRect(item).intersects(view):
                found.append(item)
        return found

    def _load_visible_thumbs(self) -> None:
        if not self._lazy or self._thumb_source is None:
            return
        if self._thumb_job is not None and self._thumb_job.isRunning():
            self._thumb_wait.start(40)
            return
        jobs = []
        for item in self._visible_items():
            path = self._path(item)
            if path is None:
                continue
            key = str(path)
            cached = self._thumb_cache.get(key)
            if cached is not None:
                item.setIcon(cached)
                continue
            source = self._thumb_source(path)
            jobs.append((path, source))
        if not jobs:
            return
        side = max(self.iconSize().width(), 96)
        job = _ThumbLoad(self._thumb_gen, jobs[:1], side)
        self._thumb_job = job
        job.loaded.connect(self._thumb_arrived)
        job.finished.connect(self._thumb_batch_done)
        job.start()

    def _thumb_arrived(self, generation: int, path: str, image) -> None:
        if generation != self._thumb_gen:
            return
        if image is None or image.isNull():
            icon = self.placeholder_icon()
        else:
            icon = QIcon(QPixmap.fromImage(image))
        self._thumb_cache[path] = icon
        if len(self._thumb_cache) > 500:
            keep = {str(self._path(item)) for item in self._visible_items() if self._path(item)}
            for old in list(self._thumb_cache):
                if old not in keep and len(self._thumb_cache) > 400:
                    self._thumb_cache.pop(old, None)
        for i in range(self.count()):
            item = self.item(i)
            got = self._path(item)
            if got is not None and str(got) == path:
                item.setIcon(icon)

    def _thumb_batch_done(self) -> None:
        if self._lazy:
            self._thumb_wait.start(0)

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
        watched = self.paths()
        file_menu(self, watched, self._path(item), self.viewport().mapToGlobal(pos),
                  self.allow_cut, extra, self.selectAll if self.count() else None, self.clearSelection,
                  self.allow_delete)
        self.drop_missing(watched)

    def drop_missing(self, watched: list | None = None) -> None:
        """Take photos whose files were deleted off the grid."""
        gone = False
        for i in range(self.count() - 1, -1, -1):
            path = self._path(self.item(i))
            if path is not None and not path.exists():
                self.takeItem(i)
                gone = True
        if gone or (watched and any(not Path(p).exists() for p in watched)):
            self.files_removed.emit()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self._banding = False
        self._band_scroll.stop()
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        # A drag of photos already selected is not a rubber-band selection.
        if self.drag_photos and item is not None and item.isSelected():
            return
        self._banding = True
        self._band_pos = pos

    def mouseMoveEvent(self, event) -> None:
        if self._banding and event.buttons() & Qt.MouseButton.LeftButton:
            self._band_pos = event.position().toPoint()
            self._follow_band_edge()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._banding = False
        self._band_scroll.stop()
        super().mouseReleaseEvent(event)

    def _follow_band_edge(self) -> None:
        """Scroll while the selection drag is past the top or bottom, faster the farther it goes."""
        y = self._band_pos.y()
        height = self.viewport().height()
        if y < 0 or y > height:
            if not self._band_scroll.isActive():
                self._band_scroll.start()
        else:
            self._band_scroll.stop()

    def _scroll_selection_band(self) -> None:
        if not self._banding:
            self._band_scroll.stop()
            return
        y = self._band_pos.y()
        height = self.viewport().height()
        if y < 0:
            step = -self._band_step(-y)
        elif y > height:
            step = self._band_step(y - height)
        else:
            self._band_scroll.stop()
            return
        bar = self.verticalScrollBar()
        before = bar.value()
        bar.setValue(before + step)
        if bar.value() == before:
            return
        # Keep the rubber band tied to the mouse after the view moves.
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent

        held = QMouseEvent(
            QEvent.Type.MouseMove,
            self._band_pos,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(self.viewport(), held)

    @staticmethod
    def _band_step(distance: int) -> int:
        return max(3, min(72, 3 + distance // 3))

    def keyPressEvent(self, event) -> None:
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        paths = self.paths()
        if ctrl and event.key() == Qt.Key.Key_C and paths:
            paths_to_clipboard(paths) if shift else files_to_clipboard(paths)
        elif ctrl and event.key() == Qt.Key.Key_X and paths and self.allow_cut:
            files_to_clipboard(paths, cut=True)
        elif event.key() == Qt.Key.Key_Delete and paths and self.allow_delete:
            _delete_photos(self, paths)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentItem() is not None:
            self._open(self.currentItem())
        else:
            super().keyPressEvent(event)

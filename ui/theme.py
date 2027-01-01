"""Light and dark colours, the icons' font, and the one style sheet every page is drawn with."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

import lang
from ui import store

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


def apply_theme(app: QApplication, wanted: str | None = None) -> str:
    """wanted: "light", "dark" or None (last choice, else what Windows uses)."""
    global mode
    if wanted is None:
        wanted = store.load_settings().get("theme")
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
    store.UI_DIR.mkdir(parents=True, exist_ok=True)
    path = store.UI_DIR / "check.png"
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
    path = store.UI_DIR / f"grip_{mode}.png"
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

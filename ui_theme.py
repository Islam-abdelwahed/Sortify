"""Look and feel shared by every page: light / dark colours, stylesheet, building blocks."""
from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
    QLayout, QLineEdit, QListWidget, QMessageBox, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
)

UI_DIR = Path.home() / ".sortify" / "ui"
SETTINGS = UI_DIR / "settings.json"

THEMES = {
    "dark": dict(
        bg="#14161b", surface="#1c1f26", raised="#252933", border="#2f3441", line="#596075",
        text="#e7e9ee", muted="#969db0", faint="#5d6373", accent="#4f8cff", accent_hi="#6b9eff",
        ok="#35a56f", ok_hi="#41b97e", bad="#ff6b6b", select="#2b3a59", handle="#3a4050", handle_hi="#515a70",
    ),
    "light": dict(
        bg="#f2f4f8", surface="#ffffff", raised="#eceff5", border="#d6dbe6", line="#a4acbd",
        text="#1b2030", muted="#636c80", faint="#a7aebd", accent="#2f6fed", accent_hi="#4a83f5",
        ok="#1c9960", ok_hi="#24ad6e", bad="#d92d2d", select="#d9e6ff", handle="#c9cfdb", handle_hi="#aab2c3",
    ),
}
c = dict(THEMES["dark"])  # the colours in use; updated by apply_theme
mode = "dark"

ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
ICON_SORT, ICON_CLEAN, ICON_PEOPLE = "\uE8B7", "\uE74D", "\uE716"
ICON_PHONE = "\uE8EA"
ICON_SEARCH = "\uE721"
ICON_BACKUP = "\uE73E"  # a tick: "is it all there?"
ICON_SUN, ICON_MOON = "\uE706", "\uE708"

_QSS = """
* { font-family: "Segoe UI", "Tahoma"; font-size: 10pt; color: @text; }
QMainWindow, QWidget#shell, QWidget#page, QStackedWidget, QWidget#plain { background: @bg; }
QToolTip { background: @raised; color: @text; border: 1px solid @border; padding: 6px; }

QFrame#sidebar { background: @surface; border: none; }
QLabel#brand { font-size: 18pt; font-weight: 700; }
QLabel#muted, QLabel#status { color: @muted; }
QLabel#pageTitle { font-size: 16pt; font-weight: 600; }
QLabel#cardTitle { color: @muted; font-size: 9pt; font-weight: 600; }
QLabel#rowLabel { color: @muted; }
QLabel#plainText { color: @text; }
QLabel#ask { font-size: 11pt; font-weight: 600; }
QLabel#outcome { color: @accent; }
QLabel#big { font-size: 14pt; font-weight: 600; }
QLabel#face { background: @raised; border: 1px solid @border; border-radius: 8px; color: @muted; font-size: 16pt; }
QLabel#stepOn { color: @text; font-weight: 600; }
QLabel#stepOff { color: @faint; }
QLabel#dotOn { background: @accent; color: white; border-radius: 12px; font-weight: 700; }
QLabel#dotDone { background: @ok; color: white; border-radius: 12px; font-weight: 700; }
QLabel#dotOff { background: @raised; color: @muted; border-radius: 12px; }
QFrame#stepLine { background: @border; max-height: 2px; min-height: 2px; border: none; }

QListWidget#nav { background: transparent; border: none; outline: 0; }
QListWidget#nav::item { padding: 10px 12px; margin: 2px 0; border-radius: 8px; color: @muted; }
QListWidget#nav::item:hover { background: @raised; color: @text; }
QListWidget#nav::item:selected { background: @raised; color: @text; font-weight: 600; border-right: 3px solid @accent; }

QFrame#card { background: @surface; border: 1px solid @border; border-radius: 10px; }
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton { background: transparent; }
QFrame#sub { background: @raised; border: none; border-radius: 8px; }
QFrame#sub QLabel { background: transparent; color: @muted; }
QFrame#dupeGroup { border: none; border-bottom: 1px solid @border; border-radius: 0; background: transparent; }
QFrame#dupeGroup QLabel { border: none; background: transparent; }
QFrame#copy { border: 2px solid @border; border-radius: 10px; background: @raised; }
QFrame#copy[best="true"] { border-color: @ok; }
QFrame#copy QLabel, QFrame#copy QCheckBox { border: none; background: transparent; }
QLabel#bestTag { color: @ok; font-weight: 700; }

QPushButton { background: @raised; border: 1px solid @border; border-radius: 7px; padding: 7px 14px; }
QPushButton:hover { border-color: @accent; }
QPushButton:pressed { background: @border; }
QPushButton:disabled { color: @faint; background: @surface; border-color: @border; }
QPushButton[kind="primary"] { background: @accent; border-color: @accent; color: white; font-weight: 600; padding: 9px 22px; }
QPushButton[kind="primary"]:hover { background: @accent_hi; border-color: @accent_hi; }
QPushButton[kind="go"] { background: @ok; border-color: @ok; color: white; font-weight: 600; padding: 9px 22px; }
QPushButton[kind="go"]:hover { background: @ok_hi; border-color: @ok_hi; }
QPushButton[kind="primary"]:disabled, QPushButton[kind="go"]:disabled { background: @raised; border-color: @border; color: @faint; }
QPushButton[kind="quiet"] { background: transparent; border-color: transparent; color: @muted; }
QPushButton[kind="quiet"]:hover { color: @text; border-color: @border; }
QToolButton#fold { background: transparent; border: none; color: @muted; font-size: 9pt; font-weight: 600; padding: 2px; }
QToolButton#fold:hover { color: @text; }

QFrame#seg { background: @raised; border: 1px solid @border; border-radius: 9px; }
QPushButton[seg="true"] { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 7px 16px; color: @muted; }
QPushButton[seg="true"]:hover { color: @text; }
QPushButton[seg="true"]:checked { background: @accent; border-color: @accent; color: white; font-weight: 600; }
QPushButton[seg="true"]:disabled { color: @faint; }
QPushButton[seg="true"]:checked:disabled { background: @border; border-color: @border; color: @muted; }

QLineEdit, QSpinBox, QDoubleSpinBox { background: @bg; border: 1px solid @border; border-radius: 7px; padding: 6px 8px; selection-background-color: @accent; selection-color: white; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: @accent; }
QLineEdit[bad="true"], QLineEdit[bad="true"]:focus { border: 2px solid @bad; padding: 5px 7px; }
QLabel#warnBox { color: @bad; font-weight: 600; border: 2px solid @bad; border-radius: 8px; padding: 10px 12px; background: @surface; }
QLabel#fieldError { color: @bad; font-weight: 600; background: transparent; }
QFrame#sub QSpinBox, QFrame#sub QDoubleSpinBox { background: @surface; }

QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QTreeView::indicator, QListView::indicator { width: 16px; height: 16px; border: 1px solid @line; border-radius: 4px; background: @bg; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked { background: @accent; border-color: @accent; image: url(@check); }
QRadioButton::indicator { width: 14px; height: 14px; border: 1px solid @line; border-radius: 8px; background: @bg; }
QRadioButton::indicator:checked { border: 5px solid @accent; background: white; width: 6px; height: 6px; }

QProgressBar { background: @raised; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: @accent; border-radius: 3px; }
QSlider::groove:horizontal { height: 4px; background: @border; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: @accent; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }

QTreeWidget, QListWidget, QScrollArea { background: @surface; border: 1px solid @border; border-radius: 10px; outline: 0; }
QScrollArea#bare { background: transparent; border: none; }
QScrollArea#bare > QWidget > QWidget { background: transparent; }
QTreeWidget::item { padding: 4px 2px; }
QTreeWidget::item:selected, QListWidget::item:selected { background: @select; color: @text; }
QListWidget::item { border-radius: 6px; padding: 4px; }
QListWidget::item:hover, QTreeWidget::item:hover { background: @raised; }
QHeaderView::section { background: @surface; color: @muted; border: none; border-bottom: 1px solid @border; padding: 7px 6px; font-weight: 600; }
QScrollArea > QWidget > QWidget { background: @surface; }

QSplitter::handle { background: transparent; image: url(@grip); }
QSplitter::handle:horizontal { width: 12px; }
QSplitter::handle:hover { background: @raised; border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical { background: @handle; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @handle_hi; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
QScrollBar::handle:horizontal { background: @handle; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; border: none; width: 0; height: 0; }

QMenu { background: @surface; border: 1px solid @border; padding: 5px; }
QMenu::item { padding: 7px 22px; border-radius: 5px; }
QMenu::item:selected { background: @accent; color: white; }
QMenu::item:disabled { color: @faint; }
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
    painter.drawPolyline(QPoint(7, 17), QPoint(13, 23), QPoint(25, 9))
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
    """primary = the main step, go = commits changes, quiet = secondary."""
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
    lay.setContentsMargins(16, 12, 16, 14)
    lay.setSpacing(10)
    if title:
        label = QLabel(title)
        label.setObjectName("cardTitle")
        lay.addWidget(label)
    _fill(lay, content)
    return frame


def header(title: str, subtitle: str) -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(2, 0, 2, 4)
    lay.setSpacing(2)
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
    lay.setContentsMargins(22, 18, 22, 16)
    lay.setSpacing(12)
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

    changed = pyqtSignal(str)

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
        self.set(value or options[0][0])
        self.group.buttonClicked.connect(lambda _b: self.changed.emit(self.value()))

    def value(self) -> str:
        return next(k for k, b in self.buttons.items() if b.isChecked())

    def set(self, key: str) -> None:
        self.buttons[key].setChecked(True)

class Choice(QFrame):
    """A settings card: the question, the answers, and a line saying exactly
    what the chosen answer will do. *outcome* maps each answer to that line."""

    changed = pyqtSignal()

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

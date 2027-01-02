"""The shared controls and building blocks: buttons, cards, questions, steps, fields and their errors."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox, QButtonGroup, QFrame, QHBoxLayout, QLabel, QCheckBox, QLayout,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget, QMenu, QSizePolicy,
)

from lang import T
import lang
from ui import store
from ui.theme import ICON_FIND, ICON_FOLDER, c, glyph_icon


def kind(button: QPushButton, name: str) -> QPushButton:
    """primary = the main step, go = commits changes, outline = the step back, quiet = secondary."""
    button.setProperty("kind", name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def menu(parent: QWidget | None = None) -> QMenu:
    """Every menu of the program. It reads in the direction of the language, whatever the
    direction of the panel it opens on: a picture grid is laid out left to right in Arabic
    too, and a menu left to take that puts its words and its shortcuts on the wrong sides."""
    made = QMenu(parent)
    made.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight)
    return made


def ask_clash(parent: QWidget, count: int) -> str | None:
    """Photos about to land on a name already taken: the user picks, as Explorer asks, one answer
    for all of them. Returns "replace", "skip", "rename", or None when the user backs out.
    The words of the answers are organizer.apply's REPLACE, SKIP and RENAME."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight)
    box.setWindowTitle(T("أسماء متكررة"))
    box.setText(T("{0} صورة هتتحط باسم صورة موجودة قبلها في نفس الفولدر.").format(count))
    box.setInformativeText(T("استبدال: الصورة اللي هناك تتشال، وتقدر ترجّعها بعدين.\n"
                             "تخطي: الصورة دي تفضل في مكانها ومتتنقلش.\n"
                             "إعادة تسمية: الاتنين يفضلوا، والجديدة تاخد رقم جنب اسمها."))
    replace = box.addButton(T("استبدال"), QMessageBox.ButtonRole.AcceptRole)
    skip = box.addButton(T("تخطي"), QMessageBox.ButtonRole.AcceptRole)
    rename = box.addButton(T("إعادة تسمية"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(T("إلغاء"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(rename)  # the one that loses nothing
    box.exec()
    return {replace: "replace", skip: "skip", rename: "rename"}.get(box.clickedButton())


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
        self.menu = menu(self)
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
    split.setSizes(store.load_settings().get(key) or default)
    split.splitterMoved.connect(lambda *_: store.save_setting(key, split.sizes()))


def bottom_row(main: QWidget, *beside: QWidget, summary: QLabel | None = None, end=()) -> QHBoxLayout:
    """The row under a step or a result, the same on every page: the main button first, what
    goes with it beside it, a line of text in the room between, and sliders or a far link
    (an undo) at the other side."""
    row = QHBoxLayout()
    row.setObjectName("bottomRow")
    row.setSpacing(10)
    row.addWidget(main)
    for widget in beside:
        row.addWidget(widget)
    if summary is not None:
        row.addWidget(summary, 1)
    else:
        row.addStretch(1)
    for widget in end:
        row.addWidget(widget)
    return row


def cell_button(text: str, icon: QIcon | None = None) -> QPushButton:
    """A small button that fits a row of a table or a tree."""
    button = QPushButton(text)
    button.setObjectName("cell")
    if icon is not None:
        button.setIcon(icon)
    return button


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

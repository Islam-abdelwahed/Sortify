"""The picture grid used on every page, with its selection, right-click menu, drag and lazy thumbnails."""
from __future__ import annotations

import threading
from collections import OrderedDict, deque
from pathlib import Path

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QMimeData, QObject, QPoint, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QImage, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QListWidgetItem,
    QApplication, QHBoxLayout, QLabel, QListWidget, QSlider, QWidget, QStyle,
)

from lang import T
from ui import store
from ui.controls import label, menu as new_menu
from ui.theme import c


def thumb_slider(grid: QListWidget, key: str, default: int, text_height: int = 44,
                 text: str = T("حجم الصور")) -> QWidget:
    """A "thumbnail size" slider bound to an icon-mode list; remembers its value."""
    def resize(size: int) -> None:
        grid.setIconSize(QSize(size, size))
        grid.setGridSize(QSize(size + 26, size + text_height))

    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(70, 256)
    slider.setFixedWidth(150)
    slider.setValue(int(store.load_settings().get(key, default)))
    slider.valueChanged.connect(resize)
    slider.sliderReleased.connect(lambda: store.save_setting(key, slider.value()))
    resize(slider.value())
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(label(text, wrap=False))
    lay.addWidget(slider)
    box.slider = slider
    return box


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


def easy_deselect(grid: QListWidget) -> None:
    """Esc, or a click on the empty space between items, clears the selection. Part of
    selectable(): pages call that, not this."""
    from PySide6.QtCore import QEvent, QObject

    class _Watcher(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.MouseButtonPress and obj is grid.viewport():
                plain = not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
                if plain and event.button() == Qt.MouseButton.LeftButton and grid.itemAt(event.pos()) is None \
                        and not getattr(grid, "sticky", False):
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
    menu = new_menu(parent)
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


def set_delete_handler(handler) -> None:
    global delete_handler
    delete_handler = handler


def can_delete() -> bool:
    """Whether deleting is set up at all (the app sets it up at start)."""
    return delete_handler is not None


def delete_files(parent: QWidget, paths: list, after=None) -> None:
    """Delete *paths* the one way the program deletes: asked first when there are several, to the
    bin the settings name, then *after()*. A page that deletes from somewhere other than a
    picture grid (an outing of the result tree) comes through here too."""
    if delete_handler and paths:
        delete_handler(parent, list(paths), after)


class HintList(QListWidget):
    """A list that says what will appear in it while it is still empty."""

    hint = ""
    _cell: QSize | None = None  # the size a grid cell was asked to be, before it is widened
    _columns = 1  # how many cells fit in a row now
    sticky = False  # selectable(view, sticky=True) sets it: a click adds or takes one item

    def clear(self) -> None:
        """Empty the list. Qt takes the items out one at a time and says the selection changed
        for every selected one; with thousands selected that is the whole wait, so the selection
        is dropped first, quietly, and said to have changed once."""
        had = bool(self.selectionModel() and self.selectionModel().hasSelection())
        quiet = self.blockSignals(True)
        self.clearSelection()
        super().clear()
        self.blockSignals(quiet)
        if had:
            self.itemSelectionChanged.emit()
    _pressed_photo = False  # the mouse went down on an item, not on the space between

    def selectionCommand(self, index, event=None):
        """In a sticky grid a plain click or a dragged box works as with Ctrl held, and nothing
        else the mouse or the arrow keys do changes what is selected."""
        if self.sticky and event is not None:
            flag, kind = QItemSelectionModel.SelectionFlag, event.type()
            held = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            mouse = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                     QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseMove)
            if kind in mouse and not event.modifiers() & held:
                if kind == QEvent.Type.MouseMove:
                    # a box dragged from empty space adds what it covers; a press on a photo that
                    # slips a little is still that one click
                    return flag.ToggleCurrent if self._pressed_photo else flag.SelectCurrent
                if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and index.isValid():
                    return flag.Toggle
                return flag.NoUpdate
            if kind == QEvent.Type.KeyPress and not event.modifiers() & held and event.key() != Qt.Key.Key_Space:
                return flag.NoUpdate
        return super().selectionCommand(index, event)

    def mouseDoubleClickEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        if self.sticky and item is not None and event.button() == Qt.MouseButton.LeftButton \
                and item.flags() & Qt.ItemFlag.ItemIsSelectable:
            item.setSelected(not item.isSelected())  # opening a photo is not deciding: undo the first click
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.sticky:  # what is selected so far is kept whatever this press starts
            self.selectionModel().select(QItemSelection(), QItemSelectionModel.SelectionFlag.Select)
            self._pressed_photo = self.itemAt(event.position().toPoint()) is not None
        super().mousePressEvent(event)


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
        if columns != self._columns:
            self._columns = columns
            self._columns_changed()

    def _columns_changed(self) -> None:
        """The number of cells in a row changed (the panel or the pictures were resized)."""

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


def set_thumb_source(source) -> None:
    global thumb_source
    thumb_source = source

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


def selectable(view, sticky: bool = False, least: int = 1) -> SelectionCount:
    """Selecting works one way on every panel, a grid of pictures, a list or a tree: click,
    Ctrl+click, Shift+click, Ctrl+A, and in a grid a box dragged over the items; Esc or a
    click on empty space clears; a tag in the corner counts what is selected while at least
    *least* items are, and a click on it clears.

    *sticky* is for a panel whose selection is a decision the page acts on (which photos go,
    which faces to look for): there a click adds or takes one item and never drops the rest,
    a dragged box adds, and a double click, the arrow keys and a click on empty space leave
    the selection alone. It needs a HintList or a PhotoGrid. Returns the count tag."""
    view.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
    if isinstance(view, QListWidget) and view.viewMode() == QListWidget.ViewMode.IconMode:
        view.setSelectionRectVisible(True)  # drag on empty space to select a block
    view.sticky = sticky
    easy_deselect(view)
    return SelectionCount(view, least)


ROW_END = Qt.ItemDataRole.UserRole + 31  # set on the photo that ends a row of its own (a group)
FILLER = Qt.ItemDataRole.UserRole + 32  # set on the empty cells that complete such a row


class PhotoGrid(HintList):
    """Every panel that shows photos as thumbnails behaves the same way:

    click, Ctrl+click, Shift+click, drag a box or Ctrl+A to select; double
    click or Enter to open; right-click for open / open with / show in
    folder / copy / cut / copy address / delete; Ctrl+C, Ctrl+X, Ctrl+Shift+C, Del.

    *path_of(item)* says which file an item stands for (default: the text
    kept in the item's user data). *extra(menu, item)* lets a page add its
    own menu entries; it returns {action: function}.

    Photos that belong together can have rows of their own: call end_row() after the last
    photo of each group. The next photo then starts a new row, with a hairline between.

    Selecting is selectable()'s, as on every panel. With *sticky* the menu is about the photo
    under the mouse and Del is off, because the selection there is not "these files".
    """

    files_removed = Signal()  # photos shown here were deleted; the page drops them from its own lists
    _rows = False  # some photos end a row of their own

    def __init__(self, path_of=None, extra=None, allow_cut: bool = True, allow_delete: bool = True,
                 sticky: bool = False):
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
        # photos wrap to the next row and never run off sideways, also while a box is dragged past the edge
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setWrapping(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.count_tag = selectable(self, sticky)
        self.can_drag = False
        # Pictures are loaded for the photos on screen, as in Explorer, and more as the grid scrolls.
        self._lazy: dict[str, QListWidgetItem] = {}  # path -> the item still showing its placeholder
        self._pad = QTimer(self)  # the empty cells are put in once, after a batch of changes
        self._pad.setSingleShot(True)
        self._pad.setInterval(0)
        self._pad.timeout.connect(self.pad_rows)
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
        self._rows = False
        super().clear()

    # ------------------------------------------------------ rows of their own
    def end_row(self) -> None:
        """The photo added last ends its row: what is added next starts a new one."""
        if self.count():
            self.item(self.count() - 1).setData(ROW_END, True)
            self._rows = True
            self._pad.start()

    def pad_rows(self) -> None:
        """Fill each ended row with empty cells up to the grid's width, so the next photo
        lands at the start of a row. Done again whenever the number of columns changes."""
        if not self._rows:
            return
        self._pad.stop()
        self.setUpdatesEnabled(False)
        try:
            for i in range(self.count() - 1, -1, -1):
                if self.item(i).data(FILLER):
                    self.takeItem(i)
            at, i = 0, 0
            while i < self.count():
                at += 1
                if self.item(i).data(ROW_END) and i + 1 < self.count():
                    for _ in range(-at % self._columns):
                        i += 1
                        filler = QListWidgetItem("")
                        filler.setFlags(Qt.ItemFlag.NoItemFlags)  # not selectable, not clickable
                        filler.setData(FILLER, True)
                        self.insertItem(i, filler)
                    at = 0
                i += 1
        finally:
            self.setUpdatesEnabled(True)
        self._look.start()

    def _columns_changed(self) -> None:
        if self._rows:
            self._pad.start()

    def photo_count(self) -> int:
        """How many photos the grid shows, not counting the empty cells that complete a row."""
        return sum(1 for i in range(self.count()) if not self.item(i).data(FILLER))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._rows:
            return
        painter = QPainter(self.viewport())  # a hairline under each group
        painter.setPen(QColor(c["border"]))
        width, drawn = self.viewport().width(), set()
        tall = self.gridSize().height()
        for item in self._on_screen(0):
            if item.data(ROW_END) and tall > 0:
                y = self.visualItemRect(item).top() + tall - 8  # the foot of its cell, clear of the words
                if y not in drawn:
                    drawn.add(y)
                    painter.drawLine(12, y, width - 12, y)
        painter.end()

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
        if item is not None and item.data(FILLER):
            item = None
        if self.sticky:  # the menu is about the photo under the mouse; the selection is the page's
            paths = [self._path(item)] if self._path(item) else []
        else:
            if item is not None and not item.isSelected():  # like Explorer: right-click picks the photo
                self.clearSelection()
                item.setSelected(True)
            paths = self.paths()
        extra = (lambda menu: self.extra(menu, item) or {}) if self.extra else None
        file_menu(self, paths, self._path(item), self.viewport().mapToGlobal(pos),
                  self.allow_cut, extra, self.selectAll if self.count() else None, self.clearSelection,
                  self.delete if self.allow_delete and delete_handler else None)

    def delete(self, paths: list[Path]) -> None:
        delete_files(self, paths, self.drop_missing)

    def drop_missing(self) -> None:
        """Take photos whose files are gone off the grid."""
        before = self.count()
        for i in range(before - 1, -1, -1):
            path = self._path(self.item(i))
            if path is not None and not path.exists():
                if self.item(i).data(ROW_END) and i > 0 and not self.item(i - 1).data(ROW_END) \
                        and not self.item(i - 1).data(FILLER):
                    self.item(i - 1).setData(ROW_END, True)  # its group still ends here
                self.takeItem(i)
        if self.count() != before:
            self._pad.start()
            self.files_removed.emit()

    def keyPressEvent(self, event) -> None:
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        paths = self.paths()
        if ctrl and event.key() == Qt.Key.Key_C and paths:
            paths_to_clipboard(paths) if shift else files_to_clipboard(paths)
        elif ctrl and event.key() == Qt.Key.Key_X and paths and self.allow_cut:
            files_to_clipboard(paths, cut=True)
        elif event.key() == Qt.Key.Key_Delete and paths and self.allow_delete and can_delete() and not self.sticky:
            self.delete(paths)  # (in a sticky grid the selection is not "these files": delete from the menu)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentItem() is not None:
            self._open(self.currentItem())
        else:
            super().keyPressEvent(event)

"""The shape every page that works in steps shares: a title, the steps bar, one screen per
step, a screen of its own while it works, and a result that takes the whole page.

A page inherits StepsPage, builds one widget per step and hands them to set_pages(). What
is the same on every such page lives here, so a change to it is made once:

  * the title and the steps bar hide on the last step (the result) and the steps bar hides
    while the page works;
  * work runs off the interface's thread with run_task(); while it runs the loading screen
    is shown with its progress bar and a stop link, and the page's own controls are off;
  * a failure brings the page back to where it was and says what went wrong.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QProgressBar, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from lang import T
import ui
from ui.task import Task


class StepsPage(QWidget):
    busy_changed = Signal(bool)

    HINTS: tuple = ()  # a line shown under each step, "" for a step that has none

    def __init__(self, title: str, about: str, steps: list[str], loading_hint: str = "",
                 status_below: bool = True):
        super().__init__()
        self.task: Task | None = None
        self.step = 0
        self.pages: list[QWidget] = []
        self.came_from: QWidget | None = None

        outer = ui.page_layout(self)
        self.head = ui.header(title, about)
        outer.addWidget(self.head)
        self.steps = ui.Steps(steps)
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")  # what the page has to say about the step in view
        if status_below:  # otherwise the page puts it where its result wants it
            outer.addWidget(self.status)

        # the screen shown while the page works
        self.load_text = ui.label("", "big")
        self.load_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.load_hint = ui.label(loading_hint)
        self.load_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.load_hint.setVisible(bool(loading_hint))
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(460)
        self.b_cancel = ui.kind(QPushButton(T("إيقاف")), "quiet")
        self.b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        self.loading = QWidget()
        self.loading.setObjectName("plain")
        lay = QVBoxLayout(self.loading)
        lay.addStretch(2)
        lay.addWidget(self.load_text)
        lay.addSpacing(10)
        lay.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(6)
        lay.addWidget(self.load_hint)
        lay.addWidget(self.b_cancel, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(3)

    @staticmethod
    def new_step() -> tuple[QWidget, QVBoxLayout]:
        """The empty body of one step and its layout, with the margins every step has."""
        body = QWidget()
        body.setObjectName("plain")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)
        return body, lay

    @staticmethod
    def new_scroll() -> tuple[QScrollArea, QVBoxLayout]:
        """A part of a step that scrolls on a short screen (its questions), and the layout to
        fill. The bottom row goes under it, in the step itself, so it always stays in view."""
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)  # room beside the scroll bar
        lay.setSpacing(10)
        scroll = QScrollArea()
        scroll.setObjectName("bare")
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return scroll, lay

    def set_pages(self, *pages: QWidget) -> None:
        """One widget per step, in order. The loading screen goes in before the last one."""
        self.pages = list(pages)
        for page in pages[:-1]:
            self.flow.addWidget(page)
        self.flow.addWidget(self.loading)
        self.flow.addWidget(pages[-1])

    # ---------------------------------------------------------------- steps
    @property
    def last(self) -> int:
        """The number of the result step."""
        return len(self.pages) - 1

    def go(self, step: int) -> None:
        self.step = step
        self.flow.setCurrentWidget(self.pages[step])
        self.steps.set(step)
        for above in (self.head, self.steps):  # the result has the whole page
            above.setVisible(step != self.last)
        hint = self.HINTS[step] if step < len(self.HINTS) else ""
        if hint:
            self.status.setText(hint)
        elif not self.HINTS or self.status.text() in self.HINTS:
            self.status.setText("")  # what was written belonged to the step left behind

    # ----------------------------------------------------------------- work
    def working(self) -> bool:
        return self.task is not None and self.task.isRunning()

    def run_task(self, fn, on_done) -> None:
        """Run fn(progress, cancelled) off the interface's thread, then on_done(its result)."""
        self.task = Task(fn)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(lambda result: (self.set_busy(False), on_done(result)))
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def set_busy(self, busy: bool) -> None:
        self.lock(busy)
        self.b_cancel.setVisible(busy)
        # while it works there is one thing to watch: the progress; a result never shows the steps
        self.steps.setVisible(not busy and self.step != self.last)
        if busy and self.works_on_its_own_screen():
            self.came_from = self.flow.currentWidget()
            self.bar.setRange(0, 0)  # moving, until the first count arrives
            self.flow.setCurrentWidget(self.loading)
            self.status.setText("")
        elif not busy and self.flow.currentWidget() is self.loading:
            self.flow.setCurrentWidget(self.came_from or self.pages[self.step])
        if not busy:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)
            self.load_text.setText("")  # the next job starts with its own words
        self.busy_changed.emit(busy)

    def lock(self, busy: bool) -> None:
        """Turn the page's own controls off while it works, and back on after."""

    def works_on_its_own_screen(self) -> bool:
        """False when the step in view shows its own progress and keeps the page."""
        return True

    def progress_text(self, text: str) -> str:
        """What the worker called its stage, in words for the user."""
        return text

    def on_progress(self, text: str, done: int, total: int) -> None:
        self.bar.setRange(0, max(total, 1) if total or done else 0)
        self.bar.setValue(done)
        text = self.progress_text(text)
        self.load_text.setText(f"{text}  {done} / {total}" if total else text)

    def on_failed(self, tb: str) -> None:
        self.set_busy(False)
        self.status.setText(T("العملية ما كملتش. ") + ui.explain(tb))
        ui.show_failure(self, tb)

    def stop(self) -> None:
        """The window is closing: end the work in hand."""
        if self.working():
            self.task.cancel()
            self.task.wait(5000)

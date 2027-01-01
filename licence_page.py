"""The subscription page: what this copy may do now, and where a licence key goes in."""
from __future__ import annotations

from lang import T

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

import licence
import ui_theme as ui

PRIVACY = (T("للتفعيل، البرنامج بيبعت لسيرفر التفعيل المفتاح ورقم بيمثّل الجهاز ده بس. "
           "ولا صورة ولا اسم ملف ولا فولدر بيطلع من جهازك."))


class LicencePage(QWidget):
    def __init__(self, task_class, changed):
        """*changed()* is called whenever what the program may do has changed."""
        super().__init__()
        self.Task, self.changed = task_class, changed
        self.task = None
        lay = ui.page_layout(self)
        lay.addWidget(ui.header(T("الاشتراك"), T("النسخة اللي شغّالة دلوقتي، وتفعيل مفتاح اشتريته.")))

        self.asked = ui.label("", "status")  # why the user was sent here, when a locked page was opened
        lay.addWidget(self.asked)

        self.headline = QLabel()
        self.headline.setObjectName("big")
        self.about = ui.label("")
        self.paid_list = ui.label("")
        lay.addWidget(ui.card(self.headline, self.about, self.paid_list))

        self.key = QLineEdit()
        self.key.setPlaceholderText(T("مفتاح التفعيل"))
        self.key.setLayoutDirection(Qt.LayoutDirection.LeftToRight)  # keys are Latin letters
        self.key.setClearButtonEnabled(True)
        self.key.returnPressed.connect(self.activate)
        self.key.textChanged.connect(self.show_state)
        self.b_activate = ui.kind(QPushButton(T("فعّل")), "primary")
        self.b_activate.clicked.connect(self.activate)
        self.b_buy = ui.kind(QPushButton(T("اشترِ مفتاح")), "quiet")
        self.b_buy.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(licence.BUY_URL)))
        self.b_release = ui.kind(QPushButton(T("شيل التفعيل من الجهاز ده")), "quiet")
        self.b_release.setToolTip(T("المفتاح بيفضل بتاعك، وتقدر تفعّله على جهاز تاني."))
        self.b_release.clicked.connect(self.release)
        self.saved_key = ui.label("")
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self.key, 1)
        row.addWidget(self.b_activate)
        links = QHBoxLayout()
        links.addWidget(self.saved_key)
        links.addWidget(self.b_buy)
        links.addWidget(self.b_release)
        links.addStretch(1)
        self.note = ui.label("", "status")
        box = QVBoxLayout()
        box.setSpacing(10)
        box.addLayout(row)
        box.addLayout(links)
        box.addWidget(self.note)
        self.key_card = ui.card(box, title=T("مفتاح التفعيل"))
        lay.addWidget(self.key_card)
        lay.addWidget(ui.label(PRIVACY))
        lay.addStretch(1)
        self.show_state()

    def ask_for(self, feature: str):
        """Say which locked feature brought the user here."""
        self.asked.setText(T("«{0}» من مميزات النسخة الكاملة.").format(licence.FEATURES[feature]) if feature else "")
        self.show_state()

    def showEvent(self, event):
        super().showEvent(event)
        self.show_state()
        if licence.due():
            self.run(licence.check, quiet=True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.asked.setText("")
        self.note.setText("")

    def show_state(self, *_):
        found = licence.state()
        headline, about = licence.describe(found)
        self.headline.setText(headline)
        self.about.setText(about)
        locked = licence.enabled() and found.plan not in (licence.YEARLY, licence.LIFETIME)
        self.paid_list.setText(T("مميزات النسخة الكاملة: ") + T("، ").join(licence.FEATURES.values()) + ".")
        self.paid_list.setVisible(locked)
        self.asked.setVisible(bool(self.asked.text()) and not found.full)
        busy = self.task is not None
        paid = found.plan in (licence.YEARLY, licence.LIFETIME)
        self.key_card.setVisible(licence.enabled())
        self.key.setVisible(not paid)
        self.key.setEnabled(not busy)
        self.b_activate.setVisible(not paid)
        self.b_activate.setEnabled(not busy and bool(self.key.text().strip()))
        self.b_buy.setVisible(not paid and bool(licence.BUY_URL))
        self.saved_key.setVisible(paid)
        self.saved_key.setText(T("المفتاح: ") + _masked(found.key))
        self.b_release.setVisible(paid)
        self.b_release.setEnabled(not busy)
        self.note.setVisible(bool(self.note.text()))

    def activate(self):
        key = self.key.text().strip()
        if key and self.task is None:
            self.run(lambda: licence.activate(key), doing=T("بيفعّل المفتاح…"), done=T("المفتاح اتفعّل. كل المميزات مفتوحة."),
                     after=self.key.clear)

    def release(self):
        if self.task is None:
            self.run(licence.release, doing=T("بيشيل التفعيل…"), done=T("التفعيل اتشال من الجهاز ده. المفتاح لسه بتاعك."))

    def run(self, work, doing: str = "", done: str = "", quiet: bool = False, after=None):
        """Talk to the server off the window thread. *quiet*: a failure is not worth a message."""
        if self.task is not None:
            return

        def job(progress, cancelled):
            try:
                work()
            except licence.LicenceError as problem:
                return str(problem)
            return ""

        def finished(problem):
            self.task = None
            if problem:
                self.note.setText("" if quiet else problem)
            else:
                self.note.setText(done)
                if after:
                    after()
            self.show_state()
            self.changed()

        self.task = self.Task(job)
        self.task.done.connect(finished)
        self.task.failed.connect(lambda tb: finished("" if quiet else ui.explain(tb)))
        self.note.setText(doing)
        self.show_state()
        self.task.start()

    def stop(self):
        if self.task is not None:
            self.task.wait(licence.TIMEOUT * 1000 + 2000)


def _masked(key: str) -> str:
    return key if len(key) <= 8 else key[:4] + "…" + key[-4:]

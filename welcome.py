"""The welcome window: which version is running, how long the trial lasts, and how to subscribe.

It opens once the first time the program runs, and once more when the trial has ended.
While there is no licence server (licence.enabled() is False) nothing is locked and there
is no trial, so it does not open at all.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

import licence
import ui_theme as ui
from lang import T

FIRST, ENDED = "welcomed", "welcomed_end"  # settings: each of the two openings happens once
_shown = False  # in a preview nothing is saved: the window opens once every run


def mark(which: str) -> None:
    """Remember that this opening has happened."""
    global _shown
    _shown = True
    if not licence.DEMO:
        ui.save_setting(which, True)


def due() -> str | None:
    """Which opening is owed now: FIRST, ENDED or None."""
    if not licence.enabled():
        return None
    if licence.DEMO:
        return None if _shown else (ENDED if licence.DEMO == "ended" else FIRST)  # a preview: once a run
    seen = ui.load_settings()
    if not seen.get(FIRST):
        return FIRST
    found = licence.state()
    if found.known and not found.full and not found.stale and not seen.get(ENDED):
        return ENDED
    return None


class Welcome(QDialog):
    """*subscribe()* is called when the user asks to subscribe."""

    def __init__(self, parent, subscribe, ended: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Sortify")
        self.setModal(True)
        self.setFixedWidth(520)
        found = licence.state()
        paid = found.plan in (licence.YEARLY, licence.LIFETIME)
        ended = ended or (found.known and not found.full)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 22)
        lay.setSpacing(14)
        headline, about = licence.describe(found)
        if not ended:
            title = T("أهلًا بيك في Sortify")
        elif found.key or found.ended == licence.YEARLY:
            title = headline  # a subscription that ended, or a key that stopped working
        else:
            title = T("التجربة خلصت")
        title = QLabel(title)
        title.setObjectName("pageTitle")
        lay.addWidget(title)
        lay.addWidget(ui.label(
            T("البرنامج لسه شغّال بالنسخة المجانية، وصورك وكل اللي رتّبته زي ما هو.") if ended else
            T("بيرتّب صورك ويفرزها على جهازك. ولا صورة بتطلع منه.")))

        if not ended and not paid:
            about = T("أول {0} أيام كل المميزات مفتوحة من غير مفتاح ومن غير بيانات دفع.").format(licence.TRIAL_DAYS)
            if not found.known:  # the server has not answered yet: the trial starts when it does
                headline = T("تجربة كاملة: {0} أيام").format(licence.TRIAL_DAYS)
                about += " " + T("بتبدأ أول ما البرنامج يتصل بالنت مرة.")
        if not ended:  # once it has ended, the title and the two lists below say it all
            plan = QLabel(headline)
            plan.setObjectName("big")
            lay.addWidget(ui.card(plan, ui.label(about)))

        if not paid:
            lay.addWidget(self.group(T("شغّال دايمًا، من غير اشتراك"), FREE))
            lay.addWidget(self.group(
                T("محتاج النسخة الكاملة") if ended else T("بعد التجربة محتاج النسخة الكاملة"),
                list(licence.FEATURES.values())))
            lay.addWidget(ui.label(
                T("النسخة الكاملة اشتراك سنوي أو شراء مرة واحدة. المفتاح بيشتغل على {0} أجهزة.").format(licence.DEVICES)))

        self.b_main = ui.kind(QPushButton(), "primary")
        self.b_other = ui.kind(QPushButton(), "quiet")
        if paid:
            self.b_main.setText(T("ابدأ"))
            self.b_main.clicked.connect(self.accept)
            self.b_other.hide()
        elif ended:  # subscribing is the point of this opening
            self.b_main.setText(T("اشترك"))
            self.b_main.clicked.connect(self.want)
            self.b_other.setText(T("كمّل بالنسخة المجانية"))
            self.b_other.clicked.connect(self.accept)
        else:
            self.b_main.setText(T("ابدأ التجربة"))
            self.b_main.clicked.connect(self.accept)
            self.b_other.setText(T("اشترك دلوقتي"))
            self.b_other.clicked.connect(self.want)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(self.b_main)
        row.addWidget(self.b_other)
        row.addStretch(1)
        lay.addSpacing(4)
        lay.addLayout(row)
        self.b_main.setDefault(True)
        self.subscribe = subscribe
        self.setFixedHeight(lay.totalHeightForWidth(self.width()))  # wrapped lines get their full height

    @staticmethod
    def group(title: str, rows: list[str]) -> QLabel:
        text = QLabel(f"<b>{title}</b><br>" + "<br>".join(f"•&nbsp; {row}" for row in rows))
        text.setObjectName("plainText")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        return text

    def want(self):
        self.accept()
        self.subscribe()


FREE = [T("ترتيب وتقسيم بالسنين والخروجات وعدد الأشخاص"), T("جرد وتنضيف المكرر والمهزوز"), T("استيراد من التليفون")]

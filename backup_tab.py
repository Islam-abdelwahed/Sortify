"""Backup check page: is everything here also over there, before you delete it?"""
from __future__ import annotations

from lang import T

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QProgressBar, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import backup

MAX_LISTED = 2000


def mb(n: int) -> str:
    if n >= 1e9:
        return T("{0:.2f} جيجا").format(n / 1e9)
    return T("{0:.1f} ميجا").format(n / 1e6) if n >= 1e5 else T("{0} كيلو").format(max(1, round(n / 1e3)))


class BackupTab(QWidget):
    PAGE_OF_STEP = (0, 2)  # pages: 0 = what to compare, 1 = loading, 2 = result

    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        self.report: backup.Report | None = None
        self.compared: tuple[str, Path | None, Path] | None = None

        outer = ui.page_layout(self)
        self.head = ui.header(
            T("فحص النسخة الاحتياطية"),
            T("قبل ما تمسح صور من مكان، اتأكد إن كل ملف فيها موجود في النسخة. الفحص ما بيغيّرش أي حاجة."))
        outer.addWidget(self.head)
        self.steps = ui.Steps([T("أقارن إيه"), T("النتيجة")])
        outer.addWidget(self.steps)
        self.flow = QStackedWidget()
        outer.addWidget(self.flow, 1)
        self.status = ui.label("", "status")
        outer.addWidget(self.status)

        # step 1
        self.q_what = ui.Choice(
            T("الأصل اللي ناوي تمسحه فين"),
            [("folder", T("فولدر على الكمبيوتر")), ("phone", T("التليفون المتوصل بالكابل"))],
            {"folder": T("كل ملف في الفولدر ده (وكل اللي تحته) هيتدوّر عليه في النسخة بمحتواه نفسه، "
                       "فلو اسمه اتغيّر أو اتنقل لفولدر تاني في النسخة هيتلاقى برضه."),
             "phone": T("كل صورة وفيديو على التليفون هيتدوّر عليه في النسخة بالاسم والحجم (مقارنة المحتوى على الكابل "
                      "بتاخد ساعات). قراءة قايمة التليفون أول مرة بتاخد وقت: حوالي دقيقة لكل 500 ملف.")})
        self.q_what.changed.connect(self.what_changed)
        self.source = QLineEdit()
        self.source.setPlaceholderText(T("الفولدر اللي ناوي تمسحه أو تفضّيه"))
        self.source_err = ui.FieldError(self.source)
        ui.browse(self.source, lambda: self.pick(self.source))
        self.source_row = QWidget()
        row1 = QHBoxLayout(self.source_row)
        row1.setContentsMargins(0, 0, 0, 0)
        row1.addWidget(ui.row_label(T("الأصل")))
        row1.addWidget(self.source, 1)
        row1.addWidget(self.source._browse)
        self.backup = QLineEdit()
        self.backup.setPlaceholderText(T("الفولدر اللي فيه النسخة (هارد خارجي مثلًا)"))
        self.backup_err = ui.FieldError(self.backup)
        ui.browse(self.backup, lambda: self.pick(self.backup))
        row2 = QHBoxLayout()
        row2.addWidget(ui.row_label(T("النسخة")))
        row2.addWidget(self.backup, 1)
        row2.addWidget(self.backup._browse)
        self.b_go = ui.kind(QPushButton(T("قارن")), "primary")
        self.b_go.clicked.connect(self.start)
        nav1 = QHBoxLayout()
        nav1.addWidget(self.b_go)
        nav1.addStretch(1)
        step1 = QWidget()
        step1.setObjectName("plain")
        lay1 = QVBoxLayout(step1)
        lay1.setContentsMargins(0, 6, 0, 0)
        lay1.setSpacing(12)
        lay1.addWidget(self.q_what)
        lay1.addWidget(ui.card(self.source_row, self.source_err, row2, self.backup_err))
        lay1.addLayout(nav1)
        lay1.addStretch(1)
        self.flow.addWidget(step1)

        # loading
        self.load_text = ui.label("", "big")
        self.load_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(460)
        b_cancel = ui.kind(QPushButton(T("إيقاف")), "quiet")
        b_cancel.clicked.connect(lambda: self.task and self.task.cancel())
        loading = QWidget()
        loading.setObjectName("plain")
        lay_l = QVBoxLayout(loading)
        lay_l.addStretch(2)
        lay_l.addWidget(self.load_text)
        lay_l.addSpacing(10)
        lay_l.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        lay_l.addWidget(b_cancel, 0, Qt.AlignmentFlag.AlignHCenter)
        lay_l.addStretch(3)
        self.flow.addWidget(loading)

        # result
        self.verdict = ui.label("", "big")
        self.detail = ui.label("", "plainText")
        self.caution = ui.label("", "warnBox")
        self.missing_title = ui.label("", "ask")
        self.missing_list = QListWidget()
        self.missing_list.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.b_copy = ui.kind(QPushButton(T("انسخ الناقص للنسخة")), "go")
        self.b_copy.clicked.connect(self.copy_missing)
        b_open = QPushButton(T("افتح فولدر النسخة"))
        b_open.clicked.connect(lambda: self.compared and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.compared[2]))))
        b_again = ui.kind(QPushButton(T("مقارنة تانية")), "quiet")
        b_again.clicked.connect(lambda: self.go(0))
        nav3 = QHBoxLayout()
        nav3.addWidget(self.b_copy)
        nav3.addWidget(b_open)
        nav3.addWidget(b_again)
        nav3.addStretch(1)
        step3 = QWidget()
        step3.setObjectName("plain")
        lay3 = QVBoxLayout(step3)
        lay3.setContentsMargins(0, 6, 0, 0)
        lay3.setSpacing(10)
        lay3.addWidget(ui.card(self.verdict, self.detail, self.caution))
        lay3.addWidget(self.missing_title)
        lay3.addWidget(self.missing_list, 1)
        lay3.addLayout(nav3)
        self.flow.addWidget(step3)

        self.what_changed()
        self.go(0)

    # ------------------------------------------------------------ plumbing
    def go(self, step: int):
        self.step = step
        self.flow.setCurrentIndex(self.PAGE_OF_STEP[step])
        self.steps.set(step)
        for above in (self.head, self.steps):  # the result has the whole page
            above.setVisible(step != len(self.PAGE_OF_STEP) - 1)
        self.status.setText("")

    def pick(self, edit: QLineEdit):
        folder = QFileDialog.getExistingDirectory(self, T("اختيار فولدر"), edit.text())
        if folder:
            edit.setText(str(Path(folder)))

    def what_changed(self):
        self.source_row.setVisible(self.q_what.value() == "folder")
        self.source_err.clear()

    def run_task(self, fn, on_done):
        self.task = self.Task(fn)
        self.task.progress.connect(self.on_progress)
        self.task.done.connect(lambda r: (self.set_busy(False), on_done(r)))
        self.task.failed.connect(self.on_failed)
        self.set_busy(True)
        self.task.start()

    def set_busy(self, busy: bool):
        self.b_go.setEnabled(not busy)
        # while it works there is one thing to watch: the progress; a result never shows the steps
        self.steps.setVisible(not busy and getattr(self, "step", 0) != len(self.PAGE_OF_STEP) - 1)
        if busy:
            self.came_from = self.flow.currentIndex()
            self.bar.setRange(0, 0)
            self.flow.setCurrentIndex(1)
        elif self.flow.currentIndex() == 1:
            self.flow.setCurrentIndex(self.came_from)

    def on_progress(self, text: str, done: int, total: int):
        self.bar.setRange(0, total)
        self.bar.setValue(done)
        self.load_text.setText(f"{text}  {done} / {total}" if total else text)

    def on_failed(self, tb: str):
        self.set_busy(False)
        self.go(0)
        if "PhoneError" in tb:
            self.status.setText("⚠  " + tb.strip().splitlines()[-1].split("PhoneError:", 1)[-1].strip())
            return
        self.status.setText(T("المقارنة ما كملتش. ") + ui.explain(tb))
        ui.show_failure(self, tb)

    # ------------------------------------------------------------- compare
    def start(self):
        from_phone = self.q_what.value() == "phone"
        source = None
        if not from_phone:
            source = ui.folder_or_fail(self.source_err, T("الأصل"))
        dest = ui.folder_or_fail(self.backup_err, T("النسخة"))
        if (not from_phone and source is None) or dest is None:
            return
        if source is not None:
            a, b = source.resolve(), dest.resolve()
            if a == b:
                self.backup_err.fail(T("ده نفس فولدر الأصل. النسخة لازم تكون في مكان تاني."))
                return
            if a in b.parents:
                self.backup_err.fail(T("النسخة جوه فولدر الأصل، فلو مسحت الأصل هتتمسح معاه. اختار مكان بره."))
                return
            if b in a.parents:
                self.source_err.fail(T("الأصل جوه فولدر النسخة نفسه، فكل ملفاته هتتلاقى فيها. اختار فولدرين منفصلين."))
                return
        self.load_text.setText(T("بجهّز المقارنة…"))

        def work(progress, cancelled):
            if from_phone:
                return backup.compare_phone(dest, progress, cancelled)
            return backup.compare_folders(source, dest, progress, cancelled)

        def finished(report):
            self.compared = ("phone" if from_phone else "folder", source, dest)
            self.show_report(report)

        self.run_task(work, finished)

    def show_report(self, rep: backup.Report):
        self.report = rep
        self.go(1)
        from_phone = self.compared[0] == "phone"
        what = T("على التليفون") if from_phone else T("في الأصل")
        self.missing_list.clear()
        if rep.stopped:
            self.verdict.setText(T("المقارنة اتوقفت قبل ما تخلص"))
            self.detail.setText(T("النتيجة ناقصة، فما تعتمدش عليها. شغّل المقارنة تاني وسيبها تكمل."))
        elif rep.total == 0:
            self.verdict.setText(T("مفيش ملفات ") + what)
            self.detail.setText(T("مفيش حاجة تتقارن."))
        elif not rep.missing and not rep.unreadable:
            self.verdict.setText(T("✓  كل الـ {0} ملف {1} موجودين في النسخة").format(rep.total, what))
            self.detail.setText((T("{0} منهم في النسخة باسم أو فولدر مختلف، بس المحتوى هو هو. ").format(rep.renamed) if rep.renamed else "")
                                + T("تقدر تمسح الأصل وانت مطمّن إن النسخة فيها كل حاجة."))
        else:
            self.verdict.setText(T("⚠  {0} ملف {1} مش في النسخة ({2})").format(len(rep.missing), what, mb(rep.missing_bytes)))
            self.detail.setText(T("من {0} ملف: {1} موجودين في النسخة، و{2} ناقصين").format(rep.total, rep.found, len(rep.missing))
                                + (T("، و{0} ما اتقروش").format(len(rep.unreadable)) if rep.unreadable else "")
                                + T(". ما تمسحش الأصل قبل ما الناقص يتنسخ."))
        notes = []
        if from_phone and not rep.stopped and rep.total:
            notes.append(T("مقارنة التليفون بالاسم والحجم مش بالمحتوى: كافية عمليًا، بس مش دليل قاطع زي مقارنة فولدرين."))
        if rep.unreadable:
            notes.append(T("{0} ملف ما قدرتش أقراه، فمش عارف هو في النسخة ولا لأ.").format(len(rep.unreadable)))
        self.caution.setText("\n".join(notes))
        self.caution.setVisible(bool(notes))
        rows = rep.missing[:MAX_LISTED]
        for name, size in rows:
            self.missing_list.addItem(f"{name}    ({mb(size)})")
        for name in rep.unreadable[:200]:
            self.missing_list.addItem(T("{0}    (ما اتقراش)").format(name))
        more = T(" (معروض أول {0})").format(MAX_LISTED) if len(rep.missing) > MAX_LISTED else ""
        self.missing_title.setText(T("الملفات الناقصة من النسخة{0}:").format(more) if rep.missing or rep.unreadable else "")
        self.missing_list.setVisible(bool(rep.missing or rep.unreadable))
        self.b_copy.setVisible(bool(rep.missing) and not from_phone and not rep.stopped)
        if from_phone and rep.missing and not rep.stopped:
            self.status.setText(T("عشان تنسخ الناقص من التليفون: افتح صفحة «استيراد من التليفون» واستورد على نفس فولدر النسخة؛ "
                                "الموجود هيتخطّى والناقص بس هيتنسخ."))

    def copy_missing(self):
        if not self.report or not self.compared or self.compared[1] is None:
            return
        _kind, source, dest = self.compared
        missing = list(self.report.missing)

        def work(progress, cancelled):
            copied, failed = backup.copy_missing(source, dest, missing, progress, cancelled)
            return copied, failed, backup.compare_folders(source, dest, progress, cancelled)

        def finished(result):
            copied, failed, report = result
            self.show_report(report)
            self.status.setText(T("اتنسخ {0} ملف للنسخة، واتعادت المقارنة للتأكيد.").format(copied)
                                + (T(" {0} ما اتنسخوش.").format(len(failed)) if failed else ""))

        self.run_task(work, finished)

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

"""The settings page: look, the picture-understanding model, saved data, named people."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

import ui_theme as ui
from organizer import clean, faces, people, vision

# what the program keeps on disk to avoid redoing work: (title, what it is for, paths)
STORES = [
    ("الصور المصغّرة", "نسخ صغيرة من الصور بتتعرض في البرنامج.", [faces.THUMB_DIR]),
    ("نتايج قراءة الوشوش", "عدد الأشخاص وبصمة الوش في كل صورة.", [faces.CACHE_FILE]),
    ("نتايج الجرد", "وضوح كل صورة وبصمتها للمقارنة.", [clean.CACHE_FILE]),
    ("بيانات البحث والطبيعة", "اللي الموديل فهمه من كل صورة.", [vision.VEC_FILE, vision.IDS_FILE]),
]
UI_KEYS_KEPT = ("theme", "import_dest", "delete_to")  # "reset the layout" leaves these alone


def size_of(path: Path) -> tuple[int, int]:
    """(bytes, files) of a file or a whole folder; (0, 0) if it is not there."""
    try:
        if path.is_file():
            return path.stat().st_size, 1
        total = count = 0
        for p in path.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
                count += 1
        return total, count
    except OSError:
        return 0, 0


def mb(n: int) -> str:
    return f"{n / 1048576:.0f} ميجا" if n >= 1048576 else (f"{n / 1024:.0f} كيلو" if n else "فاضي")


class SettingsTab(QWidget):
    theme_wanted = Signal(str)  # "light" | "dark"

    def __init__(self, task_class):
        super().__init__()
        self.Task = task_class
        self.task = None
        outer = ui.page_layout(self)
        outer.addWidget(ui.header("الإعدادات", "شكل البرنامج، والحاجات اللي بيحفظها على جهازك. صورك نفسها مش بتتلمس من هنا."))

        body = QWidget()
        body.setObjectName("plain")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)

        # ---- look
        self.q_theme = ui.Choice(
            "شكل البرنامج", [("light", "فاتح"), ("dark", "غامق")],
            {"light": "خلفية فاتحة، أريح في النور.", "dark": "خلفية غامقة، أريح بالليل."}, value=ui.mode)
        self.q_theme.changed.connect(lambda: self.theme_wanted.emit(self.q_theme.value()))
        lay.addWidget(self.q_theme)
        self.q_delete = ui.Choice(
            "الصور اللي بتحذفها", [("recycle", "سلة ويندوز"), ("app", "سلة البرنامج")],
            {"recycle": "الصورة بتروح لسلة محذوفات ويندوز على طول، وترجّعها من هناك زي أي ملف.",
             "app": "الصورة بتستنى في صفحة «المحذوفات» جوه البرنامج لحد ما ترجّعها أو تبعتها لسلة ويندوز. "
                    "بتفضل على نفس الهارد في فولدر «_sortify_trash» جنب مكانها، فالمساحة مش بتفضى غير لما تبعتها."},
            value="app" if ui.load_settings().get("delete_to") == "app" else "recycle")
        self.q_delete.changed.connect(lambda: ui.save_setting("delete_to", self.q_delete.value()))
        lay.addWidget(self.q_delete)
        self.body_lay = lay

        # ---- the model
        self.model_text = ui.label("", "status")
        self.b_get = ui.kind(QPushButton(""), "primary")
        self.b_get.clicked.connect(self.get_model)
        self.b_drop = ui.kind(QPushButton("امسح الموديل من الجهاز"), "quiet")
        self.b_drop.clicked.connect(self.drop_model)
        self.b_stop = ui.kind(QPushButton("إيقاف"), "quiet")
        self.b_stop.clicked.connect(lambda: self.task and self.task.cancel())
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        row = QHBoxLayout()
        for w in (self.b_get, self.b_drop, self.b_stop):
            row.addWidget(w)
        row.addStretch(1)
        lay.addWidget(ui.card(
            ui.label("ده اللي بيخلّي البرنامج يفهم محتوى الصورة: بيفصل صور الطبيعة والمباني في الترتيب، وبيشغّل «بحث بالكلام». "
                     "بيتحمّل مرة واحدة من النت وبعدها بيشتغل من غير نت، وصورك ما بتطلعش من جهازك."),
            self.model_text, row, self.bar, title="موديل فهم الصور"))

        # ---- saved data
        self.store_rows = []
        rows = []
        for title, what, paths in STORES:
            line = QHBoxLayout()
            name = QLabel(title)
            name.setMinimumWidth(150)
            size = ui.label("…", "status", wrap=False)
            size.setMinimumWidth(170)
            b = ui.kind(QPushButton("امسح"), "quiet")
            b.clicked.connect(lambda _=False, t=title, p=paths: self.clear_store(t, p))
            line.addWidget(name)
            line.addWidget(size)
            line.addWidget(ui.label(what), 1)
            line.addWidget(b)
            rows.append(line)
            self.store_rows.append((paths, size, b))
        self.b_clear_all = ui.kind(QPushButton("امسح الأربعة"), "quiet")
        self.b_clear_all.clicked.connect(
            lambda: self.clear_store("كل البيانات المحفوظة", [p for _t, _w, ps in STORES for p in ps]))
        self.b_open = ui.kind(QPushButton("افتح فولدر البيانات"), "quiet")
        self.b_open.clicked.connect(lambda: ui.open_file(faces.CACHE_DIR))
        tail = QHBoxLayout()
        tail.addWidget(self.b_clear_all)
        tail.addWidget(self.b_open)
        tail.addStretch(1)
        lay.addWidget(ui.card(
            ui.label("البرنامج بيحفظ نتايج التحليل عشان ما يعيدهاش كل مرة. مسحها ما بيمسحش أي صورة من صورك: "
                     "بس التحليل الجاي هياخد وقت زي أول مرة. الأسماء اللي سمّيتها ووشّك المحدد مش بيتمسحوا من هنا."),
            *rows, tail, title="البيانات المحفوظة"))

        # ---- named people
        self.names_box = QVBoxLayout()
        self.names_box.setSpacing(6)
        lay.addWidget(ui.card(
            ui.label("الأشخاص اللي سمّيتهم في «بحث بالأشخاص». مسح الاسم بيخلّي الشخص يرجع من غير اسم، وصوره زي ما هي."),
            self.names_box, title="الأشخاص المتسمّيين"))

        # ---- layout
        self.b_reset = QPushButton("رجّع الأحجام للأصل")
        self.b_reset.clicked.connect(self.reset_layout)
        self.reset_note = ui.label("", "status")
        line = QHBoxLayout()
        line.addWidget(self.b_reset)
        line.addWidget(self.reset_note, 1)
        lay.addWidget(ui.card(
            ui.label("حجم النافذة، عرض اللوحات، وحجم الصور المصغّرة في كل صفحة بيتحفظوا زي ما سيبتهم."),
            line, title="ترتيب الشاشة"))
        lay.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("bare")
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)
        self.set_busy(False)

    def add_section(self, index: int, card: QWidget) -> None:
        """Put a card built elsewhere (the owner's face) among the sections."""
        self.body_lay.insertWidget(index, card)

    # -------------------------------------------------------------- refresh
    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        """Read the state of everything again (cheap except the thumbnails folder)."""
        self.q_theme.seg.set(ui.mode)
        self.q_theme.refresh()
        self.show_model()
        self.show_names()
        for paths, label, button in self.store_rows:
            total = count = 0
            for p in paths:
                size, n = size_of(p)
                total, count = total + size, count + n
            folder = any(p.is_dir() for p in paths)
            label.setText(mb(total) + (f" ({count} صورة)" if folder and count else ""))
            button.setEnabled(total > 0 and not self.busy)

    def show_model(self):
        have_img, have_txt = vision.ready("images"), vision.ready("text")
        left = vision.missing_bytes()
        img = "متحمّل ✓" if have_img else "مش متحمّل"
        txt = "متحمّل ✓" if have_txt else "مش متحمّل"
        self.model_text.setText(f"جزء الصور (للترتيب والبحث): {img}.   جزء الكلام (للبحث بس): {txt}.")
        self.b_get.setText(f"حمّل الناقص ({mb(left)})")
        self.b_get.setVisible(bool(left))
        self.b_get.setEnabled(not self.busy)
        self.b_drop.setEnabled((have_img or have_txt or vision.MODEL_DIR.exists()) and not self.busy)

    def show_names(self):
        while self.names_box.count():
            item = self.names_box.takeAt(0)
            if item.layout():
                while item.layout().count():
                    w = item.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
            elif item.widget():
                item.widget().deleteLater()
        names = sorted({n for n, _v in people.load_names()})
        if not names:
            self.names_box.addWidget(ui.label("لسه ما سمّيتش حد."))
        for name in names:
            line = QHBoxLayout()
            b = ui.kind(QPushButton("امسح الاسم"), "quiet")
            b.clicked.connect(lambda _=False, n=name: self.forget_name(n))
            line.addWidget(QLabel(name), 1)
            line.addWidget(b)
            self.names_box.addLayout(line)

    # -------------------------------------------------------------- actions
    def set_busy(self, busy: bool):
        self.busy = busy
        self.b_stop.setVisible(busy)
        self.bar.setVisible(busy)
        if not busy:
            self.bar.setRange(0, 1)
            self.bar.setValue(0)
        self.b_clear_all.setEnabled(not busy)
        self.refresh()

    def get_model(self):
        def work(progress, cancelled):
            return vision.download(progress=lambda d, n: progress("", d >> 20, n >> 20), cancelled=cancelled)

        def finished(ok):
            self.set_busy(False)
            if not ok:
                self.model_text.setText(self.model_text.text() + "  اتوقف؛ اللي نزل محفوظ وهيكمّل من مكانه.")

        def failed(tb):
            self.set_busy(False)
            ui.show_failure(self, tb)

        def moved(_text, done, total):
            self.bar.setRange(0, max(total, 1))
            self.bar.setValue(done)
            self.model_text.setText(f"بيتحمّل…  {done} / {total} ميجا")

        self.task = self.Task(work)
        self.task.progress.connect(moved)
        self.task.done.connect(finished)
        self.task.failed.connect(failed)
        self.set_busy(True)
        self.task.start()

    def drop_model(self):
        size, _n = size_of(vision.MODEL_DIR)
        ok = QMessageBox.question(
            self, "مسح الموديل",
            f"هيتمسح موديل فهم الصور من الجهاز ({mb(size)}).\n\nفصل الطبيعة والبحث بالكلام هيقفوا لحد ما تحمّله تاني من النت. "
            "صورك ونتايج التحليل المحفوظة مش هتتأثر. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        vision.unload()
        shutil.rmtree(vision.MODEL_DIR, ignore_errors=True)
        self.refresh()

    def clear_store(self, title: str, paths: list[Path]):
        total = sum(size_of(p)[0] for p in paths)
        ok = QMessageBox.question(
            self, "مسح بيانات محفوظة",
            f"هيتمسح: {title} ({mb(total)}).\n\nصورك نفسها مش هتتلمس. التحليل الجاي للفولدرات هياخد وقت زي أول مرة. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        for p in paths:
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        self.refresh()

    def forget_name(self, name: str):
        ok = QMessageBox.question(self, "مسح اسم", f"هيتمسح الاسم «{name}». صور الشخص زي ما هي، بس هيرجع من غير اسم. نكمل؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        people.forget_name(name)
        self.show_names()

    def reset_layout(self):
        data = {k: v for k, v in ui.load_settings().items() if k in UI_KEYS_KEPT}
        ui.UI_DIR.mkdir(parents=True, exist_ok=True)
        ui.SETTINGS.write_text(json.dumps(data), "utf-8")
        self.was_reset = True
        self.reset_note.setText("اتعمل. هتشوف الأحجام الأصلية أول ما تقفل البرنامج وتفتحه.")

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

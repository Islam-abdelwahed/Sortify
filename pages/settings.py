"""The settings page: look, the picture-understanding model, saved data."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from lang import T
import lang
import ui
from ui.task import Task
from organizer import clean, faces, memory, people, scan, vision

# what the program keeps on disk to avoid redoing work: (title, what it is for, paths)
AGAIN = T("التحليل الجاي للفولدرات هياخد وقت زي أول مرة.")
# (name, what it is, what clearing it costs, its files)
STORES = [
    (T("الصور المصغّرة"), T("نسخ صغيرة من الصور بتتعرض في البرنامج."), AGAIN, [faces.THUMB_DIR]),
    (T("نتايج قراءة الوشوش"), T("عدد الأشخاص وبصمة الوش في كل صورة."), AGAIN, [faces.CACHE_FILE]),
    (T("تواريخ الصور"), T("تاريخ ومكان التصوير اللي اتقرا من كل ملف."), AGAIN, [scan.DATE_CACHE]),
    (T("نتايج الجرد"), T("وضوح كل صورة وبصمتها للمقارنة."), AGAIN, [clean.CACHE_FILE]),
    (T("بيانات البحث والطبيعة"), T("اللي الموديل فهمه من كل صورة."), AGAIN, [vision.VEC_FILE, vision.IDS_FILE]),
    (T("الأشخاص المحفوظين"), T("صورة وش كل شخص قابله البرنامج، وبصمته، والاسم اللي كتبته له."),
     T("الأسامي اللي كتبتها للناس هتتنسى وهتسمّيهم من الأول."), [memory.MEMORY_FILE, memory.MEMORY_DIR, people.NAMES_FILE]),
]
UI_KEYS_KEPT = ("theme", "lang", "welcomed", "welcomed_end", "import_dest", "delete_to", "delete_folder", "sort_answers", "last_sort_dest")  # "reset the layout" leaves these alone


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
    return T("{0:.0f} ميجا").format(n / 1048576) if n >= 1048576 else (T("{0:.0f} كيلو").format(n / 1024) if n else T("فاضي"))


class SettingsPage(QWidget):
    theme_wanted = Signal(str)  # "light" | "dark"

    def __init__(self):
        super().__init__()
        self.task = None
        outer = ui.page_layout(self)
        outer.addWidget(ui.header(T("الإعدادات"), T("شكل البرنامج، والحاجات اللي بيحفظها على جهازك. صورك نفسها مش بتتلمس من هنا.")))

        body = QWidget()
        body.setObjectName("plain")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)

        # ---- look
        waits = T("هتتغيّر أول ما تقفل البرنامج وتفتحه تاني.")
        self.q_lang = ui.Choice(
            T("اللغة"), list(lang.LANGS.items()),
            {code: T("لغة كل صفحات البرنامج.") if code == lang.current else waits for code in lang.LANGS},
            value=lang.current)
        self.q_lang.changed.connect(lambda: ui.store.save_setting("lang", self.q_lang.value()))
        lay.addWidget(self.q_lang)
        self.q_theme = ui.Choice(
            T("شكل البرنامج"), [("light", T("فاتح")), ("dark", T("غامق"))],
            {"light": T("خلفية فاتحة، أريح في النور."), "dark": T("خلفية غامقة، أريح بالليل.")}, value=ui.theme.mode)
        self.q_theme.changed.connect(lambda: self.theme_wanted.emit(self.q_theme.value()))
        lay.addWidget(self.q_theme)
        # Where deleted photos go: the Recycle Bin, or a folder, and then which folder.
        self.bin_folder = QLineEdit(str(ui.store.load_settings().get("delete_folder") or ""))
        self.bin_folder.setPlaceholderText(T("فاضي = فولدر «_sortify_trash» جنب كل صورة"))
        ui.browse(self.bin_folder, self.pick_bin_folder)
        self.bin_folder.editingFinished.connect(self.save_bin_folder)
        self.bin_err = ui.FieldError(self.bin_folder)
        bin_row = QHBoxLayout()
        bin_row.setSpacing(10)
        bin_row.addWidget(ui.row_label(T("مكان الفولدر")))
        bin_row.addWidget(self.bin_folder, 1)
        bin_row.addWidget(self.bin_folder._browse)
        bin_box = QWidget()
        bin_lay = QVBoxLayout(bin_box)
        bin_lay.setContentsMargins(0, 4, 0, 0)
        bin_lay.setSpacing(4)
        bin_lay.addLayout(bin_row)
        bin_lay.addWidget(self.bin_err)
        self.q_delete = ui.Choice(
            T("الصور اللي بتحذفها"), [("recycle", T("سلة ويندوز")), ("app", T("فولدر"))],
            {"recycle": T("الصورة بتروح لسلة محذوفات ويندوز على طول، وترجّعها من هناك زي أي ملف."),
             "app": T("الصورة بتتنقل للفولدر اللي تحت وتفضل ظاهرة في صفحة «المحذوفات» لحد ما ترجّعها أو تبعتها لسلة ويندوز. "
                    "المساحة مش بتفضى غير لما تبعتها. اختار فولدر بره فولدرات الصور اللي بترتّبها.")},
            value="app" if ui.store.load_settings().get("delete_to") == "app" else "recycle",
            extra=bin_box, extra_for=("app",))
        self.q_delete.changed.connect(lambda: ui.store.save_setting("delete_to", self.q_delete.value()))
        lay.addWidget(self.q_delete)
        self.body_lay = lay

        # ---- the model
        self.model_text = ui.label("", "status")
        self.b_get = ui.kind(QPushButton(""), "primary")
        self.b_get.clicked.connect(self.get_model)
        self.b_drop = ui.kind(QPushButton(T("امسح الموديل من الجهاز")), "quiet")
        self.b_drop.clicked.connect(self.drop_model)
        self.b_stop = ui.kind(QPushButton(T("إيقاف")), "quiet")
        self.b_stop.clicked.connect(lambda: self.task and self.task.cancel())
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        row = QHBoxLayout()
        for w in (self.b_get, self.b_drop, self.b_stop):
            row.addWidget(w)
        row.addStretch(1)
        lay.addWidget(ui.card(
            ui.label(T("ده اللي بيخلّي البرنامج يفهم محتوى الصورة: بيفصل صور الطبيعة والمباني في الترتيب، وبيشغّل «بحث بالكلام». "
                     "بيتحمّل مرة واحدة من النت وبعدها بيشتغل من غير نت، وصورك ما بتطلعش من جهازك.")),
            self.model_text, row, self.bar, title=T("موديل فهم الصور")))

        # ---- saved data
        self.store_rows = []
        rows = []
        for title, what, loss, paths in STORES:
            line = QHBoxLayout()
            name = QLabel(title)
            name.setMinimumWidth(150)
            size = ui.label("…", "status", wrap=False)
            size.setMinimumWidth(170)
            b = ui.kind(QPushButton(T("امسح")), "quiet")
            b.clicked.connect(lambda _=False, t=title, p=paths, x=loss: self.clear_store(t, p, x))
            line.addWidget(name)
            line.addWidget(size)
            line.addWidget(ui.label(what), 1)
            line.addWidget(b)
            rows.append(line)
            self.store_rows.append((paths, size, b))
        self.b_clear_all = ui.kind(QPushButton(T("امسح الكل")), "quiet")
        self.b_clear_all.clicked.connect(lambda: self.clear_store(
            T("كل البيانات المحفوظة"), [p for *_, ps in STORES for p in ps],
            " ".join(dict.fromkeys(loss for _t, _w, loss, _p in STORES))))
        self.b_open = ui.kind(QPushButton(T("افتح فولدر البيانات")), "quiet")
        self.b_open.clicked.connect(lambda: ui.open_file(faces.CACHE_DIR))
        tail = QHBoxLayout()
        tail.addWidget(self.b_clear_all)
        tail.addWidget(self.b_open)
        tail.addStretch(1)
        lay.addWidget(ui.card(
            ui.label(T("البرنامج بيحفظ نتايج التحليل عشان ما يعيدهاش كل مرة. مسحها ما بيمسحش أي صورة من صورك: "
                     "بس التحليل الجاي هياخد وقت زي أول مرة. «امسح الكل» بيمسح كل الصفوف دي، والأشخاص المحفوظين معاهم. "
                     "تقدر تنسى شخص واحد من صفحة «الأشخاص»، ووشّك المحدد بيتمسح من الكارت اللي فوق.")),
            *rows, tail, title=T("البيانات المحفوظة")))

        # ---- layout
        self.b_reset = QPushButton(T("رجّع الأحجام للأصل"))
        self.b_reset.clicked.connect(self.reset_layout)
        self.reset_note = ui.label("", "status")
        line = QHBoxLayout()
        line.addWidget(self.b_reset)
        line.addWidget(self.reset_note, 1)
        lay.addWidget(ui.card(
            ui.label(T("حجم النافذة، عرض اللوحات، وحجم الصور المصغّرة في كل صفحة بيتحفظوا زي ما سيبتهم.")),
            line, title=T("ترتيب الشاشة")))
        lay.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("bare")
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)
        self.set_busy(False)

    def pick_bin_folder(self):
        folder = QFileDialog.getExistingDirectory(self, T("اختيار فولدر"), self.bin_folder.text())
        if folder:
            self.bin_folder.setText(str(Path(folder)))
            self.save_bin_folder()

    def save_bin_folder(self):
        """Keep the folder typed for deleted photos, unless it cannot be one; an empty box is the
        folder beside each photo."""
        text = self.bin_folder.text().strip().strip('"')
        self.bin_err.clear()
        if text:
            place = Path(text)
            if not place.is_absolute():
                return self.bin_err.fail(T("اكتب المسار كامل، زي D:\\Deleted photos."))
            if place.is_file():
                return self.bin_err.fail(T("ده ملف مش فولدر. اكتب مسار فولدر (لو مش موجود البرنامج هيعمله)."))
            if not Path(place.anchor).exists():
                return self.bin_err.fail(T("الهارد {0} مش متوصل. اختار مكان تاني.").format(place.anchor))
        ui.store.save_setting("delete_folder", text)

    def add_section(self, index: int, card: QWidget) -> None:
        """Put a card built elsewhere (the owner's face) among the sections."""
        self.body_lay.insertWidget(index, card)

    # -------------------------------------------------------------- refresh
    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        """Read the state of everything again (cheap except the thumbnails folder)."""
        self.q_theme.seg.set(ui.theme.mode)
        self.q_theme.refresh()
        self.show_model()
        for paths, label, button in self.store_rows:
            total = count = 0
            for p in paths:
                size, n = size_of(p)
                total, count = total + size, count + n
            folder = any(p.is_dir() for p in paths)
            label.setText(mb(total) + (T(" ({0} صورة)").format(count) if folder and count else ""))
            button.setEnabled(total > 0 and not self.busy)

    def show_model(self):
        have_img, have_txt = vision.ready("images"), vision.ready("text")
        left = vision.missing_bytes()
        img = T("متحمّل ✓") if have_img else T("مش متحمّل")
        txt = T("متحمّل ✓") if have_txt else T("مش متحمّل")
        self.model_text.setText(T("جزء الصور (للترتيب والبحث): {0}.   جزء الكلام (للبحث بس): {1}.").format(img, txt))
        self.b_get.setText(T("حمّل الناقص ({0})").format(mb(left)))
        self.b_get.setVisible(bool(left))
        self.b_get.setEnabled(not self.busy)
        self.b_drop.setEnabled((have_img or have_txt or vision.MODEL_DIR.exists()) and not self.busy)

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
                self.model_text.setText(self.model_text.text() + T("  اتوقف؛ اللي نزل محفوظ وهيكمّل من مكانه."))

        def failed(tb):
            self.set_busy(False)
            ui.show_failure(self, tb)

        def moved(_text, done, total):
            self.bar.setRange(0, max(total, 1))
            self.bar.setValue(done)
            self.model_text.setText(T("بيتحمّل…  {0} / {1} ميجا").format(done, total))

        self.task = Task(work)
        self.task.progress.connect(moved)
        self.task.done.connect(finished)
        self.task.failed.connect(failed)
        self.set_busy(True)
        self.task.start()

    def drop_model(self):
        size, _n = size_of(vision.MODEL_DIR)
        ok = QMessageBox.question(
            self, T("مسح الموديل"),
            T("هيتمسح موديل فهم الصور من الجهاز ({0}).\n\nفصل الطبيعة والبحث بالكلام هيقفوا لحد ما تحمّله تاني من النت. صورك ونتايج التحليل المحفوظة مش هتتأثر. نكمل؟").format(mb(size)))
        if ok != QMessageBox.StandardButton.Yes:
            return
        vision.unload()
        shutil.rmtree(vision.MODEL_DIR, ignore_errors=True)
        self.refresh()

    def clear_store(self, title: str, paths: list[Path], loss: str = AGAIN):
        total = sum(size_of(p)[0] for p in paths)
        ok = QMessageBox.question(
            self, T("مسح بيانات محفوظة"),
            T("هيتمسح: {0} ({1}).\n\nصورك نفسها مش هتتلمس. {2} نكمل؟").format(title, mb(total), loss))
        if ok != QMessageBox.StandardButton.Yes:
            return
        for p in paths:
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        self.refresh()

    def reset_layout(self):
        data = {k: v for k, v in ui.store.load_settings().items() if k in UI_KEYS_KEPT}
        ui.store.UI_DIR.mkdir(parents=True, exist_ok=True)
        ui.store.SETTINGS.write_text(json.dumps(data), "utf-8")
        self.was_reset = True
        self.reset_note.setText(T("اتعمل. هتشوف الأحجام الأصلية أول ما تقفل البرنامج وتفتحه."))

    def stop(self):
        if self.task and self.task.isRunning():
            self.task.cancel()
            self.task.wait(5000)

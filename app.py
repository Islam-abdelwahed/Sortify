"""Sortify - photo library organizer: the window, its pages and the way between them."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from lang import T
import lang
import app_log
import licence
import thumbs
import ui
from ui.task import Task
from pages import welcome
from pages.backup import BackupPage
from pages.clean import CleanPage
from pages.find import FindPage
from pages.home import PAID_PAGES, HomePage, TopBar
from pages.people import PeoplePage
from pages.phone_import import ImportPage
from pages.settings import SettingsPage
from pages.sort import SortPage
from pages.steps_page import StepsPage
from pages.subscription import SubscriptionPage
from pages.trash import TrashPage, ask_delete
from organizer import faces

apply_theme = ui.apply_theme


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(T("Sortify — منظّم الصور"))
        self.resize(1320, 840)
        self.licence_job = None
        self.sort_page = SortPage()
        self.sort_page.busy_changed.connect(lambda busy: self.top.setEnabled(not busy))
        self.sort_page.me_changed.connect(self.update_me_bar)
        self.clean_page = CleanPage()
        self.find_page = FindPage()
        self.import_page = ImportPage()
        self.import_page.sort_requested.connect(self.sort_folder)
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.backup_page = BackupPage()
        self.settings_page = SettingsPage()
        self.settings_page.theme_wanted.connect(self.set_theme)
        ui.set_delete_handler(ask_delete)
        thumbs.install()
        self.home = HomePage()
        self.home.open_page.connect(self.open_fresh)
        self.home.open_recent.connect(self.open_recent)
        self.top = TopBar()
        self.top.open_page.connect(self.open)
        self.top.back.connect(self.back)
        self.trail: list[str] = []  # the pages passed through since the home page, for the back button
        self.shown = "home"
        self.page_of = {"home": self.home, "sort": self.sort_page, "clean": self.clean_page, "find": self.find_page,
                        "import": self.import_page, "backup": self.backup_page, "people": PeoplePage(),
                        "trash": TrashPage(), "settings": self.settings_page,
                        "licence": SubscriptionPage(self.licence_changed)}
        for page in self.page_of.values():
            self.pages.addWidget(page)

        # ---- who the owner is: a card of the settings page
        self.me_face = QLabel()
        self.me_face.setObjectName("face")
        self.me_face.setFixedSize(60, 60)
        self.me_face.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.me_text = QLabel()
        self.me_text.setObjectName("muted")
        self.me_text.setWordWrap(True)
        b_me = QPushButton(T("حدّد وشّي من صور…"))
        b_me.setToolTip(T("اختار من 3 إلى 5 صور ليك لوحدك ووشّك واضح فيها.\n"
                        "لو الصورة فيها أكتر من شخص، البرنامج بياخد أقرب وش للكاميرا."))
        b_me.clicked.connect(self.pick_me)
        self.b_me_clear = ui.kind(QPushButton(T("رجّع للتخمين التلقائي")), "quiet")
        self.b_me_clear.clicked.connect(self.clear_me)
        me_top = QHBoxLayout()
        me_top.setSpacing(14)
        me_top.addWidget(self.me_face)
        me_top.addWidget(self.me_text, 1)
        me_top.addWidget(b_me)
        me_top.addWidget(self.b_me_clear)
        self.settings_page.add_section(1, ui.card(
            ui.label(T("البرنامج بيستعمل وشّك عشان يفصل صورك لوحدك عن صور باقي الناس في الترتيب.")),
            me_top, title=T("صاحب الصور")))
        self.refresh_icons()

        shell = QWidget()
        shell.setObjectName("shell")
        shell_lay = QVBoxLayout(shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)
        shell_lay.addWidget(self.top)
        shell_lay.addWidget(self.pages, 1)
        self.setCentralWidget(shell)
        self.update_me_bar()

        ui.tidy_spins(self)
        if licence.due():
            QTimer.singleShot(0, self.check_licence)
        QTimer.singleShot(0, self.greet)
        saved = ui.store.load_settings().get("window")
        if saved:
            self.resize(*saved)
        self.fit_to_screen()

    def fit_to_screen(self):
        """Never open bigger than the screen, or partly off it (small or zoomed displays)."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        room = screen.availableGeometry()
        frame_w, frame_h = 16, 40  # the window's own border and title bar
        w = min(self.width(), room.width() - frame_w)
        h = min(self.height(), room.height() - frame_h)
        least = self.minimumSizeHint()  # the window will not go below this, so place it knowing that
        self.resize(max(w, least.width()), max(h, least.height()))
        self.move(room.x() + max((room.width() - frame_w - self.width()) // 2, 0),
                  room.y() + max((room.height() - frame_h - self.height()) // 2, 0))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible() and not self.isMaximized():
            if not getattr(self.settings_page, "was_reset", False):  # "reset the layout" must not be undone here
                ui.store.save_setting("window", [self.width(), self.height()])

    def sort_folder(self, folder: str):
        """Jump to the sorting page with *folder* already filled in (used after an import)."""
        self.sort_page.take_folder(folder)
        self.open("sort")
        self.sort_page.to_settings()

    def toggle_theme(self):
        self.set_theme("light" if ui.theme.mode == "dark" else "dark")

    def set_theme(self, new: str):
        if new == ui.theme.mode:
            return
        ui.store.save_setting("theme", new)
        ui.apply_theme(QApplication.instance(), new)
        self.refresh_icons()

    def refresh_icons(self):
        self.top.refresh_icons()
        self.home.refresh_icons()

    def open(self, key: str):
        """Show a page by its key in self.page_of. A page of the full version, while that is
        locked, opens the subscription page instead, which says why."""
        feature = PAID_PAGES.get(key)
        if feature and not licence.allows(feature):
            key = "licence"
            self.page_of[key].ask_for(feature)
        if key == "home":
            if self.shown != "home" and not self.leave_for_home():
                return
            self.trail.clear()
        elif key != self.shown:
            self.trail.append(self.shown)
            del self.trail[:-20]
        self.show_page(key)

    def show_page(self, key: str):
        self.shown = key
        self.pages.setCurrentWidget(self.page_of[key])
        self.top.show_for(key)

    def stepped(self, key: str):
        """The page with steps behind *key* (a StepsPage), or None."""
        page = self.page_of.get(key)
        return page if isinstance(page, StepsPage) else None

    def open_fresh(self, key: str):
        """Open a page from the home page: it starts from its beginning, unless it is in the
        middle of a job, which is left to run. A page with steps goes to its first one; the
        search page lets go of the folder it had read."""
        page = self.stepped(key)
        if page is not None and not page.working():
            page.go(0)
        if key == "find" and not self.find_page.working():
            self.find_page.reset()
        self.trail.clear()  # the tiles are on the home page: the way back starts there
        self.shown = "home"
        self.open(key)

    def leave_for_home(self) -> bool:
        """Going home closes the result a page on the way there is showing: say so first, and
        let the user stay. True when the way home is clear. A page in the middle of a job is
        left alone and goes on working; a sort is not asked about, since the home page offers
        to carry it on."""
        on_the_way = set(self.trail) | {self.shown}
        find, clean = self.find_page, self.clean_page
        close_find = "find" in on_the_way and find.holds_result() and not find.working()
        close_clean = "clean" in on_the_way and getattr(clean, "step", 0) == 2 and not clean.working()
        if not (close_find or close_clean):
            return True
        ok = QMessageBox.question(
            self, T("خروج من الصفحة"),
            T("النتيجة المعروضة هتتقفل، واللي حددته فيها هيروح.\n\n"
              "تحليل الصور نفسه محفوظ على الجهاز، فنفس الفولدر هيتقرا أسرع المرة الجاية.\n\nتخرج؟"))
        if ok != QMessageBox.StandardButton.Yes:
            return False
        if close_find:
            find.reset()
        if close_clean:
            clean.go(0)
        return True

    def back(self):
        """The top bar's back button: one step back in a page that has steps, and from its
        first step (or a page with none) to the page the user came from."""
        page = self.stepped(self.shown)
        if page is not None and page.step > 0 and not page.working():
            page.go(page.step - 1)
            return
        target = self.trail[-1] if self.trail else "home"
        if target == "home" and not self.leave_for_home():
            return
        self.show_page(self.trail.pop() if self.trail else "home")
        if self.shown == "home":
            self.trail.clear()

    def licence_changed(self):
        """What the program may do has changed: the locks follow, and so does the plan."""
        self.home.refresh()
        self.sort_page.settings_changed()
        self.greet()

    def greet(self):
        """Open the welcome window when one is owed: on the first run, and when the trial ends."""
        which = welcome.due()
        if which is None or getattr(self, "welcome_box", None) is not None:
            return
        welcome.mark(which)
        if which == welcome.FIRST and not licence.state().full and licence.state().known:
            welcome.mark(welcome.ENDED)  # a first run after the trial: one window says both
        self.welcome_box = welcome.Welcome(self, self.subscribe, ended=which == welcome.ENDED)
        self.welcome_box.finished.connect(lambda _: setattr(self, "welcome_box", None))
        self.welcome_box.open()  # not exec: the window behind keeps working

    def subscribe(self):
        """The shop's page when there is one, and the page where a bought key is typed."""
        if licence.BUY_URL:
            QDesktopServices.openUrl(QUrl(licence.BUY_URL))
        self.open("licence")

    def check_licence(self):
        """Ask the licence server in the background. No answer changes nothing."""
        def work(progress, cancelled):
            try:
                licence.check()
            except licence.LicenceError:
                pass

        self.licence_job = Task(work)
        self.licence_job.done.connect(lambda _: self.licence_changed())
        self.licence_job.start()

    def open_recent(self, row: dict):
        """Back to the result of a sort analysed before, with what was decided about it."""
        self.sort_page.take_folder(row["folder"], row.get("dest", ""))
        self.open("sort")
        self.sort_page.to_result()

    # ----------------------------------------------------------------- me
    def update_me_bar(self):
        refs = faces.load_me_refs()
        self.b_me_clear.setEnabled(bool(refs))
        pic = QPixmap(str(faces.ME_PICTURE)) if refs and faces.ME_PICTURE.exists() else QPixmap()
        if pic.isNull():
            self.me_face.clear()
            self.me_face.setText(T("؟"))
        else:
            self.me_face.setPixmap(pic.scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        if refs:
            self.me_text.setText(T("محدد من {0} صورة اخترتها.").format(len(refs)))
        else:
            self.me_text.setText(T("مش محدد. البرنامج هيخمّن إنه أكتر وش بيظهر لوحده."))

    def pick_me(self):
        start = self.sort_page.src.text().strip() or str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(
            self, T("اختار من 3 إلى 5 صور ليك ووشّك واضح فيها"), start,
            "Photos (*.jpg *.jpeg *.png *.heic *.heif *.webp *.bmp)")
        if not files:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = faces.set_me_from_photos([Path(f) for f in files])
        finally:
            QApplication.restoreOverrideCursor()
        lines = []
        if result["used"]:
            lines.append(T("تمام: وشّك اتحدد من {0} صورة. الصورة الصغيرة فوق هي الوش اللي اتاخد — اتأكد إنه إنت.").format(result['used']))
        else:
            lines.append(T("ما اتحددش وش. التحديد القديم (لو فيه) زي ما هو."))
        if result["no_face"]:
            lines.append(T("مفيش وش واضح في: ") + T("، ").join(p.name for p in result["no_face"]))
        if result["odd"]:
            lines.append(T("الوش في دول شكله شخص تاني فاتسابوا: ") + T("، ").join(p.name for p in result["odd"]))
        QMessageBox.information(self, T("صاحب الصور"), "\n\n".join(lines))
        self.update_me_bar()
        self.sort_page.replan()

    def clear_me(self):
        faces.clear_me()
        self.update_me_bar()
        self.sort_page.replan()

    def closeEvent(self, event):
        self.clean_page.stop()
        self.page_of["licence"].stop()
        if self.licence_job is not None:
            self.licence_job.wait(licence.TIMEOUT * 1000 + 2000)
        self.find_page.stop()
        self.import_page.stop()
        self.backup_page.stop()
        self.settings_page.stop()
        self.sort_page.stop()
        app_log.write("Sortify closed")
        event.accept()


if __name__ == "__main__":
    app_log.install()
    app = QApplication(sys.argv)
    apply_theme(app)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

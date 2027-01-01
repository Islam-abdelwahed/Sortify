"""Made-up files only: the saved-data card lists the remembered people too, and Delete all leaves nothing behind."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
from organizer import faces, people, memory, scan, clean, vision
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "thumbs"; faces.CACHE_FILE = tmp / "faces.json"; scan.DATE_CACHE = tmp / "dates.json"; clean.CACHE_FILE = tmp / "clean.json"
vision.VEC_FILE = tmp / "vec.npy"; vision.IDS_FILE = tmp / "ids.json"
memory.MEMORY_FILE = tmp / "memory.json"; memory.MEMORY_DIR = tmp / "memory"; people.NAMES_FILE = tmp / "people.json"
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
from pages import settings
from pages.settings import SettingsPage
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
def fill():
    for d in (faces.THUMB_DIR, memory.MEMORY_DIR):
        d.mkdir(exist_ok=True); [(d / f"{n}.jpg").write_bytes(b"x" * 3000) for n in range(3)]
    for f in (faces.CACHE_FILE, scan.DATE_CACHE, clean.CACHE_FILE, vision.VEC_FILE, vision.IDS_FILE, memory.MEMORY_FILE, people.NAMES_FILE):
        f.write_bytes(b"[]" * 2000)
    (tmp / "me.json").write_text("[]"); (tmp / "ui").mkdir(exist_ok=True)
left = lambda: sorted(p.name for p in tmp.iterdir())
asked = []; QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), QMessageBox.StandardButton.Yes)[1])
fill(); st = SettingsPage(); st.resize(1000, 800); st.show(); app.processEvents()
names = [t for t, *_ in settings.STORES]
check("the card has a row for the remembered people", lang.T("الأشخاص المحفوظين") in names and len(st.store_rows) == len(names) == 6)
paths, size, button = st.store_rows[names.index(lang.T("الأشخاص المحفوظين"))]
check("that row is the three places people are kept", set(paths) == {memory.MEMORY_FILE, memory.MEMORY_DIR, people.NAMES_FILE})
check("it shows a size and can be deleted", button.isEnabled() and size.text() not in ("", "…"), size.text())
button.click(); app.processEvents()
check("deleting that row: names, prints and face pictures gone, the rest kept", not memory.MEMORY_FILE.exists() and not memory.MEMORY_DIR.exists() and not people.NAMES_FILE.exists() and faces.CACHE_FILE.exists() and faces.THUMB_DIR.exists(), left())
check("the question says the names will be forgotten, not that analysis is slower", lang.T("الأسامي اللي كتبتها للناس هتتنسى وهتسمّيهم من الأول.") in asked[-1] and settings.AGAIN not in asked[-1])
check("the row is empty now and its link is off", not button.isEnabled())
fill(); st.refresh(); check("the link at the foot says all, not a number", st.b_clear_all.text() == lang.T("امسح الكل"))
st.b_clear_all.click(); app.processEvents()
check("delete all: only the user's own settings and chosen face are left", left() == ["me.json", "ui"], left())
check("its question names both costs", settings.AGAIN in asked[-1] and lang.T("الأسامي اللي كتبتها للناس هتتنسى وهتسمّيهم من الأول.") in asked[-1])
check("every row reads empty", all(not b.isEnabled() for _p, _s, b in st.store_rows))
st.close(); sys.exit(1 if wrong else 0)

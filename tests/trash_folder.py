"""Drawn pictures only: deleted photos go to a folder the user chose in the settings, and come back from it."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
app_log.write = lambda m: None
from organizer import faces, trash
faces.CACHE_DIR = tmp / "cache"; faces.THUMB_DIR = tmp / "th"; trash.INDEX = tmp / "t.json"
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
from pages import trash as trash_page
from pages.settings import SettingsPage
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
def spin(until, limit=20):
    t = time.time()
    while time.time() - t < limit and not until(): app.processEvents(); time.sleep(0.01)
    app.processEvents()
asked = []
QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), QMessageBox.StandardButton.Yes)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: asked.append("WARNING " + str(a[2])))
a, b, chosen = tmp / "A", tmp / "B" / "deep", tmp / "My bin"
for d in (a, b): d.mkdir(parents=True)
for d in (a, b):
    for n in range(3): Image.new("RGB", (64, 48), (40 * n, 90, 200)).save(d / f"IMG_{n}.jpg")

# ---- the settings question
st = SettingsPage(); st.resize(900, 700); st.show(); app.processEvents()
check("Recycle Bin chosen: no folder box", not st.bin_folder.isVisible())
st.q_delete.seg.buttons["app"].click(); app.processEvents()
check("folder chosen: the box and its button show, saved", st.bin_folder.isVisible() and st.bin_folder._browse.isVisible() and SET.get("delete_to") == "app")
check("the two answers", [b.text() for b in st.q_delete.seg.buttons.values()] == [lang.T("سلة ويندوز"), lang.T("فولدر")])
st.bin_folder.setText(str(a / "IMG_0.jpg")); st.bin_folder.editingFinished.emit(); app.processEvents()
check("a file typed: refused with a reason, not saved", st.bin_err.isVisible() and not SET.get("delete_folder"))
st.bin_folder.setText("relative/folder"); st.bin_folder.editingFinished.emit(); app.processEvents()
check("a path that is not whole: refused", st.bin_err.isVisible() and not SET.get("delete_folder"))
from PySide6.QtWidgets import QFileDialog
QFileDialog.getExistingDirectory = staticmethod(lambda *x, **k: str(chosen))
st.bin_folder._browse.click(); app.processEvents()
check("picked with the button: saved, no error", SET.get("delete_folder") == str(chosen) and not st.bin_err.isVisible(), SET.get("delete_folder", "")[-8:])
st2 = SettingsPage(); check("reopened: the folder is back in the box", st2.bin_folder.text() == str(chosen)); st2.close()

# ---- deleting goes there
done = []
trash_page.ask_delete(st, [a / "IMG_0.jpg", b / "IMG_0.jpg", a / "IMG_1.jpg"], after=lambda: done.append(1)); spin(lambda: done)
check("asked once, naming the folder", len(asked) == 1 and str(chosen) in asked[0])
check("the three are in the chosen folder, not beside the photos", len(list(chosen.glob("*.jpg"))) == 3 and not (a / trash.FOLDER).exists() and not (b / trash.FOLDER).exists())
check("two of the same name did not overwrite each other", len({p.name for p in chosen.glob("*.jpg")}) == 3, sorted(p.name for p in chosen.glob("*.jpg")))
check("gone from their folders", not (a / "IMG_0.jpg").exists() and not (b / "IMG_0.jpg").exists() and (a / "IMG_2.jpg").exists())
rows = trash.held(); check("the Deleted page lists them with where they came from", len(rows) == 3 and {Path(r["files"][0]["from"]).parent for r in rows} == {a, b})
page = trash_page.TrashPage(); page.resize(900, 600); page.show(); app.processEvents(); check("shown on the Deleted page", page.grid.count() == 3)
page.grid.selectAll(); page.restore(); app.processEvents()
check("put back: each in its own folder", (a / "IMG_0.jpg").exists() and (b / "IMG_0.jpg").exists() and (a / "IMG_1.jpg").exists() and not trash.held())
check("the chosen folder is the user's: kept when emptied", chosen.is_dir() and not list(chosen.iterdir()))

# ---- an empty box is the folder beside each photo, as before
st.bin_folder.setText(""); st.bin_folder.editingFinished.emit(); app.processEvents(); done.clear()
trash_page.ask_delete(st, [a / "IMG_2.jpg"], after=lambda: done.append(1)); spin(lambda: done)
check("empty box: beside the photo", SET.get("delete_folder") == "" and (a / trash.FOLDER / "IMG_2.jpg").exists() and not list(chosen.iterdir()))
trash.restore(trash.held()); check("put back, and that folder tidied away", (a / "IMG_2.jpg").exists() and not (a / trash.FOLDER).exists())

# ---- a folder that cannot be made says so and loses nothing
SET["delete_folder"] = str(a / "IMG_1.jpg" / "inside"); done.clear(); asked.clear()
trash_page.ask_delete(st, [b / "IMG_1.jpg"], after=lambda: done.append(1)); spin(lambda: done)
check("a folder that cannot be made: the photo stays, the user is told", (b / "IMG_1.jpg").exists() and any(x.startswith("WARNING") for x in asked))
st.close(); page.close(); sys.exit(1 if wrong else 0)

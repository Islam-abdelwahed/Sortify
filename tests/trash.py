import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui
SET = {"delete_to": "app"}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
from organizer import faces, people, trash
from organizer.scan import scan
faces.load_me_refs = lambda: []; people.load_names = lambda: []
tmp = Path(tempfile.mkdtemp()); trash.INDEX = tmp / "trash.json"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QPixmap, QColor, QPainter, QKeyEvent
app = QApplication([]); ui.apply_theme(app, "light")
import app as A; from pages import trash as trash_page
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent)); import waitplan; waitplan.install(A, app)
ui.show_failure = lambda parent, tb, doing="": print("FAILURE:", tb[-1200:], flush=True)
trash_page.confirm = lambda parent, n, to: (print("  asked about", n, "->", to), True)[1]
import faulthandler; faulthandler.dump_traceback_later(150, exit=True)
d = tmp / "shots"; d.mkdir()
for i in range(8):
    pm = QPixmap(320, 240); pm.fill(QColor(30 + 25 * i, 200 - 20 * i, 90)); p = QPainter(pm); p.fillRect(40 + 9 * i, 40, 80, 80, QColor(250, 250, 0)); p.end(); pm.save(str(d / f"IMG_{1000 + i}.jpg"))
(d / "IMG_1000.AAE").write_text("sidecar"); (d / "IMG_1001.txt").write_text("not the same shot? same stem -> travels")

# ---- the module alone
print("shot files:", [[f.name for f in s] for s in __import__("organizer.scan", fromlist=["x"]).shot_files([d / "IMG_1000.jpg", d / "IMG_1002.jpg", d / "IMG_1000.jpg"])])
err = trash.delete([d / "IMG_1000.jpg"], trash.TO_APP)
rows = trash.held()
print("app bin: errors", err, "| rows", len(rows), "| files in row", len(rows[0]["files"]), "| gone from folder:", not (d / "IMG_1000.jpg").exists() and not (d / "IMG_1000.AAE").exists(),
      "| scan skips the bin:", len(scan(d)), "shots | bin folder:", sorted(p.name for p in (d / trash.FOLDER).iterdir()))
(d / "IMG_1000.jpg").write_bytes(b"someone put a new file here")
err = trash.restore(rows)
print("restore: errors", err, "| back under a free name:", (d / "IMG_1000 (2).jpg").exists(), "| sidecar back:", (d / "IMG_1000.AAE").exists(), "| bin folder removed:", not (d / trash.FOLDER).exists(), "| rows left:", len(trash.held()))
(d / "IMG_1000.jpg").unlink()

# ---- through the window
w = A.MainWindow(); w.resize(1280, 800); w.show(); app.processEvents()
def wait_task():
    w.sort_page.task.wait(120000)
    for _ in range(20): app.processEvents()
def wait_delete():
    for j in list(trash_page._jobs): j.wait(60000)
    for _ in range(20): app.processEvents()
def press(widget, key):
    app.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
print("pages:", w.pages.count())
w.open("sort"); w.sort_page.src.setText(str(d)); w.sort_page.to_settings(); w.sort_page.b_analyze.click(); wait_task()
print("plan:", len(w.sort_page.items), "shots | thumbs:", w.sort_page.thumbs.count())
if not w.sort_page.thumbs.count():
    w.sort_page.tree.setCurrentItem(w.sort_page.tree.topLevelItem(0)); app.processEvents()
    it = w.sort_page.tree.topLevelItem(0)
    while it.childCount(): it = it.child(0)
    w.sort_page.tree.setCurrentItem(it); app.processEvents(); print("thumbs after picking a folder:", w.sort_page.thumbs.count())
w.sort_page.thumbs.item(0).setSelected(True); first = w.sort_page.thumbs.paths()[0]
press(w.sort_page.thumbs, Qt.Key.Key_Delete); wait_delete()
print("Del on one photo: file gone:", not first.exists(), "| plan:", len(w.sort_page.items), "| in bin:", len(trash.held()))
w.sort_page.thumbs.clearSelection(); w.sort_page.thumbs.item(0).setSelected(True); w.sort_page.thumbs.item(1).setSelected(True); two = w.sort_page.thumbs.paths()
w.sort_page.thumbs.delete(two); wait_delete()
print("delete two: gone:", all(not p.exists() for p in two), "| plan:", len(w.sort_page.items), "| in bin:", len(trash.held()))
page = w.page_of["trash"]; w.open("trash"); app.processEvents()
print("bin page:", type(page).__name__, "| shown:", page.grid.count(), "| summary:", page.summary.text(), "| restore enabled:", page.b_restore.isEnabled())
page.grid.item(0).setSelected(True); app.processEvents(); name = page.chosen()[0]["name"]
print("  picked one: restore enabled:", page.b_restore.isEnabled(), "| delete not offered inside the bin:", not page.grid.allow_delete)
page.b_restore.click(); app.processEvents()
print("  restored:", (d / name).exists(), "| shown now:", page.grid.count())
# ---- the real Recycle Bin, with one drawn picture and the two left in the bin
left = page.grid.count(); page.b_empty.click(); app.processEvents()
print("send all on to Windows:", left, "->", page.grid.count(), "| bin folder removed:", not (d / trash.FOLDER).exists(), "| buttons hidden when empty:", not page.b_restore.isVisible() and not page.b_empty.isVisible())
SET["delete_to"] = "recycle"
victim = d / name; err = trash.delete([victim], trash_page.target())
print("straight to the Recycle Bin: errors", err, "| gone:", not victim.exists())
page.refresh(); print("hint when Windows bin is the target:", page.grid.hint[:48])
# ---- settings
st = w.settings_page; st.q_delete.seg.buttons["app"].click(); print("settings choice saved:", SET["delete_to"])
w.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

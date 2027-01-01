import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui
tmp = Path(tempfile.mkdtemp()); SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.show(); w.open("clean"); app.processEvents(); c = w.clean_page
print("no sort yet: link hidden:", c.b_sorted.isHidden())
(tmp / "out").mkdir(); SET["last_sort_dest"] = str(tmp / "out"); w.open("home"); w.open("clean"); app.processEvents()
print("after a sort: link shown:", not c.b_sorted.isHidden(), "| tip is the folder:", c.b_sorted.toolTip() == str(tmp / "out"))
c.b_sorted.click(); app.processEvents(); print("clicked: folder filled:", c.folder.text() == str(tmp / "out"), "| link hidden now:", c.b_sorted.isHidden())
c.folder.setText("X:/other"); app.processEvents(); print("another folder typed: link back:", not c.b_sorted.isHidden())
shutil.rmtree(tmp / "out"); w.open("home"); w.open("clean"); app.processEvents(); print("output folder deleted: link hidden:", c.b_sorted.isHidden())
w.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

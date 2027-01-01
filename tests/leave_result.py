"""Drawn pictures only: leaving a page that shows a result asks first, then the page starts afresh."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
logged = []; app_log.write = lambda m: logged.append(m)
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"; memory.remember = lambda persons: None
from PySide6.QtWidgets import QApplication, QMessageBox
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
asked = []; answer = [QMessageBox.StandardButton.No]
QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), answer[0])[1])
d = tmp / "My trip"; d.mkdir()
for i in range(6): Image.new("RGB", (200, 150), (40 * i, 90, 120)).save(d / f"IMG_{i:04}.jpg")
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents(); f = w.find_page
tile = lambda k: (w.home.tiles[k].clicked.emit(), app.processEvents())
def read():
    f.open_folder(str(d)); t = time.time()
    while time.time() - t < 60:
        app.processEvents(); time.sleep(0.02)
        if f.task is not None and not f.task.isRunning() and not f.b_stop.isVisible(): break
    for _ in range(5): app.processEvents()
n = lambda: len(asked)
tile("find"); w.top.b_back.click(); app.processEvents(); print("nothing read: back leaves without asking:", w.shown == "home" and n() == 0)
tile("find"); read(); print("folder read:", f.holds_result(), "| timings logged, no folder or file name in them:", len(logged) == 1 and "My trip" not in logged[0] and "IMG_" not in logged[0], "|", logged[0][:60])
w.top.b_back.click(); app.processEvents(); print("back from the result: the folder step, no question:", n() == 0 and w.shown == "find" and f.step == 0)
w.top.b_back.click(); app.processEvents(); print("back again, towards home: asks:", n() == 1, "| answered No: stays, result kept:", w.shown == "find" and f.holds_result() and f.folder.text() != ""); f.go(1)
w.top.b_home.click(); app.processEvents(); print("home link: asks too:", n() == 2, "| still here:", w.shown == "find")
w.top.icons["settings"][0].click(); app.processEvents(); print("to settings: no question:", n() == 2 and w.shown == "settings"); w.top.b_back.click(); app.processEvents(); print("   back from settings: result as left, no question:", w.shown == "find" and f.holds_result() and n() == 2)
w.top.icons["trash"][0].click(); app.processEvents(); w.top.b_home.click(); app.processEvents(); print("home from another page with the search behind it: asks:", n() == 3, "| No: stays on", w.shown)
answer[0] = QMessageBox.StandardButton.Yes
w.top.b_home.click(); app.processEvents(); print("answered Yes: home:", w.shown == "home", "| page let go of it:", not f.holds_result() and f.folder.text() == "" and f.faces_list.count() == 0 and f.photos.count() == 0)
tile("find"); print("opened again from home: starts afresh: title and folder row shown:", f.head.isVisible() and f.folder_row.isVisible(), "| opening message:", f.note.text() == f.opening, "| no question:", n() == 4)
t = time.time(); read(); print("same folder read again: %.1f s (from what is kept on disk)" % (time.time() - t), "| result back:", f.holds_result())
# a job running: leave without a question, the job goes on and the page is not reset
class Running:
    def isRunning(self): return True
f.task = Running(); w.top.b_home.click(); app.processEvents(); print("job running: leaves without asking:", w.shown == "home" and n() == 4, "| not reset:", f.holds_result()); tile("find"); print("   opened from home while running: not reset:", f.holds_result()); f.task = None
# the cleaning page on its result
answer[0] = QMessageBox.StandardButton.No; w.top.b_home.click(); app.processEvents(); answer[0] = QMessageBox.StandardButton.Yes; w.top.b_home.click(); app.processEvents(); n0 = n()
tile("clean"); c = w.clean_page; c.go(1); w.top.b_home.click(); app.processEvents(); print("clean on the questions step: home without asking:", w.shown == "home" and n() == n0)
tile("clean"); c.go(2); w.top.b_back.click(); app.processEvents(); print("clean on the result: back is a step back, no question:", c.step == 1 and n() == n0)
c.go(2); answer[0] = QMessageBox.StandardButton.No; w.top.b_home.click(); app.processEvents(); print("   home from the result: asks:", n() == n0 + 1, "| No: stays on the result:", w.shown == "clean" and c.step == 2)
answer[0] = QMessageBox.StandardButton.Yes; w.top.b_home.click(); app.processEvents(); print("   Yes: home, page at its first step:", w.shown == "home" and c.step == 0)
tile("sort"); w.sort_page.go(2); w.top.b_home.click(); app.processEvents(); print("sort on its result: home without asking (it can be carried on from home):", w.shown == "home" and n() == n0 + 2)
w.close(); print("closed")

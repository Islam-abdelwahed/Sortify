"""Drawn pictures only: the search page in steps - folder, reading, result."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui_theme as ui, app_log
ui.save_setting = lambda k, v: None; ui.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"; memory.remember = lambda persons: None
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
asked = []; answer = [QMessageBox.StandardButton.No]
QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), answer[0])[1])
d = tmp / "My trip"; d.mkdir()
for i in range(6): Image.new("RGB", (200, 150), (40 * i, 90, 120)).save(d / f"IMG_{i:04}.jpg")
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents(); f = w.find_page
tile = lambda k: (w.home.tiles[k].clicked.emit(), app.processEvents())
def wait():
    t = time.time()
    while time.time() - t < 60:
        app.processEvents(); time.sleep(0.02)
        if f.task is not None and not f.task.isRunning() and not f.b_cancel.isVisible(): break
    for _ in range(5): app.processEvents()
tile("find")
print("folder step: title and steps shown:", f.head.isVisible() and f.steps.isVisible(), "| no panels:", not f.faces_list.isVisible() and not f.photos.isVisible() and not f.query.isVisible(), "| one main button:", f.b_read.isVisible(), "| the opening words:", f.note.text() == f.opening)
w.grab().save(str(out / f"{lang.current}_1folder.png"))
f.b_read.click(); app.processEvents(); print("no folder typed: stays, says why:", f.step == 0 and f.flow.currentIndex() == 0 and f.folder_err.isVisible())
f.folder.setText(str(d)); f.b_read.click(); app.processEvents()
print("reading: its own screen:", f.flow.currentIndex() == 1, "| steps hidden:", not f.steps.isVisible(), "| no panels:", not f.photos.isVisible(), "| button off:", not f.b_read.isEnabled())
f.on_progress("reading", 3, 10); app.processEvents(); print("   progress written there:", "3 / 10" in f.load_text.text() and f.load_bar.value() == 3); w.grab().save(str(out / f"{lang.current}_2reading.png"))
wait(); print("result: panels and search shown:", f.step == 1 and f.photos.isVisible() and f.faces_list.isVisible() and f.query.isVisible(), "| title, steps and folder row gone:", not f.head.isVisible() and not f.steps.isVisible() and not f.folder.isVisible(), "| link named after the folder:", f.b_folder.isVisible() and f.b_folder.text() == "My trip", "| ring hidden:", not f.bar.isVisible())
w.grab().save(str(out / f"{lang.current}_3result.png"))
w.top.b_back.click(); app.processEvents(); print("back: the folder step, no question:", w.shown == "find" and f.step == 0 and not asked, "| result still held:", f.holds_result())
t = time.time(); f.b_read.click(); app.processEvents(); print("same folder again: straight to the result, nothing read:", f.step == 1 and not (f.task and f.task.isRunning()) and time.time() - t < 0.5)
f.b_folder.click(); app.processEvents(); print("folder link: back to the folder step:", f.step == 0)
f.folder.setText(str(d) + "x"); print("folder changed: result let go:", not f.holds_result(), "| said on this step:", f.note.text() != f.opening)
f.folder.setText(str(d)); f.folder.returnPressed.emit(); app.processEvents(); print("Enter in the field reads too:", f.flow.currentIndex() == 1); wait(); print("   and lands on the result:", f.step == 1)
w.top.b_home.click(); app.processEvents(); print("home from the result: asks, No stays:", len(asked) == 1 and w.shown == "find" and f.step == 1)
answer[0] = QMessageBox.StandardButton.Yes; w.top.b_home.click(); app.processEvents(); tile("find"); print("Yes, then opened from home: folder step, empty:", f.step == 0 and f.folder.text() == "" and not f.holds_result() and f.note.text() == f.opening)
# stop in the middle of a read
f.folder.setText(str(d)); f.read_for = None; f.b_read.click(); app.processEvents(); f.task.cancel(); wait(); print("stopped while reading: back on the folder step:", f.step == 0 and f.flow.currentIndex() == 0 and f.steps.isVisible(), "|", "result" if f.holds_result() else "no result")
# a failure while reading
f.reset(); f.folder.setText(str(d)); orig = faces.detect_many; faces.detect_many = lambda *a, **k: 1 / 0
shown = []; ui.show_failure = lambda parent, tb: shown.append(tb)
f.b_read.click(); wait(); faces.detect_many = orig; print("failed while reading: back on the folder step with the reason:", f.step == 0 and f.flow.currentIndex() == 0 and bool(shown) and f.note.text() != f.opening)
w.close(); print("closed")

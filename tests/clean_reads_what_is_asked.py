"""Drawn pictures only: the stock-take opens only the files its questions need, and more when a question starts to."""
import sys, os, tempfile, time, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan, clean
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.CACHE_FILE = tmp / "faces.json"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"; clean.CACHE_FILE = tmp / "q.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
opened = {"photos": 0, "videos": 0, "lengths": 0}
real_measure, real_length = clean.measure, clean.video_duration
def measure(path, is_video):
    opened["videos" if is_video else "photos"] += 1; return real_measure(path, is_video)
def length(path):
    opened["lengths"] += 1; return real_length(path)
clean.measure, clean.video_duration = measure, length
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PIL import Image
import numpy as np
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
d = tmp / "Dump"; d.mkdir(); N = 8
for i in range(N):
    small = np.random.default_rng(i).integers(0, 255, (48, 64, 3), dtype=np.uint8)
    Image.fromarray(small).resize((640, 480), Image.NEAREST).save(d / f"IMG_{i:04}.jpg", quality=92)
shutil.copy2(d / "IMG_0000.jpg", d / "IMG_0000 (copy).jpg")
for i in range(2): (d / f"VID_{i}.mp4").write_bytes(b"not really a video " * (50 + i))
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents(); c = w.clean_page
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
def answer(q, key):
    if q.value() != key: q.seg.buttons[key].click(); app.processEvents()
def result():
    c.b_analyze.click(); t = time.time()
    while time.time() - t < 90:
        app.processEvents(); time.sleep(0.01)
        if c.step == 2 and not (c.task and c.task.isRunning()): break
    for _ in range(5): app.processEvents()
    return c.step == 2
w.open_fresh("clean"); c.folder.setText(str(d)); c.go(1); app.processEvents()
answer(c.q_dupes, "exact")
for q in (c.q_bursts, c.q_blur, c.q_short, c.q_dark, c.q_misc): answer(q, "off")
check("only identical copies asked for: no file needs opening", c.needs() == (False, False, False), c.needs())
check("the result opens", result())
check("no photo and no video was opened, no video length read", opened == {"photos": 0, "videos": 0, "lengths": 0}, opened)
check("the identical copy is found all the same", len(c.report.dupes) == 1 and len(c.report.dupes[0].shots) == 2)
check("its words do not show a made-up size of 0×0", "0×0" not in c.flat.item(0).text(), c.flat.item(0).text().replace("\n", " / "))
c.go(1); app.processEvents(); check("same answers again: nothing opened", result() and opened["photos"] == 0)
c.go(1); app.processEvents(); answer(c.q_blur, "mid")
check("blurry turned on: the photos are opened, the videos are not", result() and opened == {"photos": N + 1, "videos": 0, "lengths": 0}, opened)
c.go(1); app.processEvents(); answer(c.q_dark, "on"); check("dark turned on too: the photos are not opened a second time", result() and opened["photos"] == N + 1, opened)
c.go(1); app.processEvents(); answer(c.q_short, "on"); check("short videos turned on: only their lengths are read", result() and opened["lengths"] == 2 and opened["videos"] == 0, opened)
c.go(1); app.processEvents(); answer(c.q_misc, "on"); check("broken files turned on: now the videos are opened", result() and opened["videos"] == 2 and opened["photos"] == N + 1, opened)
check("and the two that do not open are reported", sum(1 for s, why in c.report.misc if s.path.suffix == ".mp4") == 2)
w.close(); sys.exit(1 if wrong else 0)

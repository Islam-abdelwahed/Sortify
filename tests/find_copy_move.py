"""Drawn pictures only: the copy button with an arrow that turns it into move."""
import sys, os, tempfile, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"; memory.remember = lambda persons: None
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
asked = []; answer = [QMessageBox.StandardButton.No]
QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), answer[0])[1])
clash = []; ui.ask_clash = lambda parent, n: (clash.append(n), "rename")[1]  # names already there: answer "rename"
dest = tmp / "out"; dest.mkdir(); QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(dest))
d = tmp / "My trip"; d.mkdir()
for i in range(6): Image.new("RGB", (200, 150), (40 * i, 90, 120)).save(d / f"IMG_{i:04}.jpg")
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents(); f = w.find_page
def wait():
    t = time.time()
    while time.time() - t < 60:
        app.processEvents(); time.sleep(0.02)
        if not f.busy and f.task is not None and not f.task.isRunning(): break
    for _ in range(8): app.processEvents(); time.sleep(0.02)
w.open_fresh("find"); f.folder.setText(str(d)); f.b_read.click(); wait()
b = f.b_copy; tl = lambda v: v.mapTo(f, v.rect().topLeft())
after = tl(b.arrow).x() + b.arrow.width() <= tl(b.main).x() + 2 if lang.RTL else tl(b.arrow).x() >= tl(b.main).x() + b.main.width() - 2
print(lang.current, "arrow always shown:", b.arrow.isVisible(), "| at the button's side, same height:", after and b.arrow.height() == b.main.height(), "| starts as copy:", b.value() == "copy", repr(b.text()))
print("menu: two choices, copy ticked:", len(b.acts) == 2 and b.acts["copy"].isChecked() and not b.acts["move"].isChecked())
# results: fake a result list of the drawn files (no faces in drawn pictures)
files = sorted(d.glob("*.jpg")); f.results = files[:]; f.b_copy.setEnabled(True)
w.grab().save(str(out / f"{lang.current}_copy.png"))
b.main.click(); wait(); print("copy: 6 copied, originals stay:", len(list(dest.glob("*.jpg"))) == 6 and len(list(d.glob("*.jpg"))) == 6, "| no question asked:", not asked)
b.acts["move"].trigger(); app.processEvents(); print("arrow menu -> move: button now says move:", b.value() == "move", repr(b.text()), "| ticks follow:", b.acts["move"].isChecked() and not b.acts["copy"].isChecked())
w.grab().save(str(out / f"{lang.current}_move.png"))
f.results = files[:3]; f.b_copy.setEnabled(True); b.main.click(); wait(); print("move: asks first, No moves nothing:", len(asked) == 1 and len(list(d.glob("*.jpg"))) == 6)
answer[0] = QMessageBox.StandardButton.Yes; f.results = files[:3]; b.main.click(); wait()
print("move, Yes: 3 left the folder:", len(list(d.glob("*.jpg"))) == 3, "| asked about the 3 names already there:", clash == [3], "| rename: none lost, they got a name of their own:", len(list(dest.glob("*.jpg"))) == 9, "| folder read again, on the result:", f.step == 1 and f.holds_result() and not f.busy, "| says what moved:", "3" in f.status.text(), "| stays on move:", b.value() == "move")
b.acts["copy"].trigger(); app.processEvents(); print("back to copy:", b.value() == "copy", repr(b.text()))
b.setEnabled(False); print("switched off: both halves off:", not b.main.isEnabled() and not b.arrow.isEnabled())
w.close(); print("closed")

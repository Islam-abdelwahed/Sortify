import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import ui
tmp = Path(tempfile.mkdtemp())
ui.store.save_setting = lambda *a, **k: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"
faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QColor, QPainter
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
d = tmp / "shots"; d.mkdir()
def draw(name, i, when=None):
    im = Image.new("RGB", (320, 240), (30 + 9 * i % 200, 200 - 7 * i % 200, 90))
    ex = im.getexif()
    if when: ex[0x0132] = when.strftime("%Y:%m:%d %H:%M:%S"); ex.get_ifd(0x8769)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S")
    im.save(d / name, exif=ex)
t0 = datetime(2024, 5, 1, 18, 0)
for i in range(30): draw(f"IMG_{2000 + i}.jpg", i, t0 + timedelta(minutes=3 * i))      # one long outing
for i in range(30): draw(f"IMG_{3000 + i}.jpg", i, datetime(2024, 7, 9, 12) + timedelta(minutes=4 * i))  # another
for i in range(5): draw(f"IMG-20240102-WA{i:04d}.jpg", i)                                  # date in the name only

def shape(assets): return [(a.primary.path.name, a.taken, a.primary.date_source, a.primary.source, len(a.members)) for a in assets]
reads = []
real = S.read_date; S.read_date = lambda mf: (reads.append(mf.path.name), real(mf))[1]
a1 = S.scan(d); n1 = len(reads); reads.clear()
a2 = S.scan(d); n2 = len(reads); reads.clear()
print("first scan opened", n1, "files | second opened", n2, "| same answer:", shape(a1) == shape(a2), "| sources:", sorted({a.primary.date_source for a in a2}))
draw("IMG_4000.jpg", 3, datetime(2025, 1, 1, 9)); draw("IMG_2000.jpg", 5, datetime(2023, 3, 3, 3))  # one new, one replaced
a3 = S.scan(d); print("after adding one and replacing one: opened", sorted(reads), "| shots:", len(a3), "| replaced date:", next(a.taken for a in a3 if a.primary.path.name == "IMG_2000.jpg")); reads.clear()
(tmp / "dates.json").write_text("not json"); a4 = S.scan(d); print("broken cache file: still scans:", len(a4), "| opened", len(reads)); reads.clear()

import app as A
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent)); import waitplan; waitplan.install(A, app)
ui.show_failure = lambda parent, tb, doing="": print("FAILURE:", tb[-1200:], flush=True)
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
def run(dest):
    w = A.MainWindow(); w.show(); app.processEvents()
    w.open("sort"); w.sort_page.src.setText(str(d)); w.sort_page.dst.setText(str(dest)); w.sort_page.to_settings(); w.sort_page.b_analyze.click()
    w.sort_page.task.wait(160000)
    for _ in range(20): app.processEvents()
    return w
out = tmp / "out"
w = run(out); keys = [e.key for e in w.sort_page.events]
print("window 1: events", len(w.sort_page.events), [e.folder for e in w.sort_page.events], "| recent list:", [(Path(r["folder"]).name, r["shots"]) for r in recent.load()])
w.sort_page.rejected.add(keys[0]); w.sort_page.event_names[keys[1]] = "Wedding"; w.sort_page.replan(); w.sort_page.places[w.sort_page.items[-1].folder] = str(tmp); w.sort_page.remember_sort()
print("  decided: rejected 1, named 1, moved 1 | saved:", {k: recent.load()[0][k] for k in ("rejected", "names")}, "| places saved:", len(recent.load()[0]["places"]))
w.close()
w = run(out)
print("window 2 (program reopened): rejected back:", w.sort_page.rejected == {keys[0]}, "| name back:", w.sort_page.event_names == {keys[1]: "Wedding"}, "| place back:", len(w.sort_page.places) == 1,
      "| folders:", [(e.folder, e.accepted) for e in w.sort_page.events])
w.close()
w = run(tmp / "other out"); print("same folder, other output: starts clean:", not w.sort_page.rejected and not w.sort_page.event_names, "| recent list:", len(recent.load())); w.close()
recent.forget(str(d), str(tmp / "other out")); print("forget:", len(recent.load()), "| shown (folder exists):", len(recent.shown()))
for i in range(20): recent.remember(f"X:/gone{i}", "", 1, [], {}, {})
print("kept at most:", len(recent.load()), "| shown hides missing folders:", len(recent.shown()))
shutil.rmtree(tmp, ignore_errors=True); print("closed")

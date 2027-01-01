"""Drawn pictures only: judging a stock-take again (an answer changed, photos moved away) reads no file and
compares no photos again, a click asks the list once, and a list with thousands selected empties at once."""
import sys, os, tempfile, time, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
app_log.write = lambda m: None
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory, scan, clean
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "th"; faces.CACHE_FILE = tmp / "faces.json"; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; scan.DATE_CACHE = tmp / "d.json"
memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication, QMessageBox, QListWidgetItem
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PIL import Image
import numpy as np
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
hashed = []
real_sha = clean._file_sha1
def sha(path): hashed.append(path); return real_sha(path)
clean._file_sha1 = sha
compared = []
real_count = np.bitwise_count
d = tmp / "Dump"; d.mkdir(); rng = np.random.default_rng(2)
for g in range(12):  # twelve pictures, each with two exact copies
    f = d / f"IMG_{g:03}.jpg"; Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)).resize((640, 480), Image.NEAREST).save(f, quality=92)
    shutil.copyfile(f, d / f"IMG_{g:03} (1).jpg"); shutil.copyfile(f, d / f"IMG_{g:03} (2).jpg")
for g in range(6):  # six more, each with a slightly different take (alike, not identical)
    small = rng.integers(0, 255, (24, 32, 3), dtype=np.uint8); im = Image.fromarray(small).resize((640, 480), Image.NEAREST)
    im.save(d / f"PIC_{g:03}.jpg", quality=92); im.save(d / f"PIC_{g:03}_again.jpg", quality=60)

# ---------------------------------------------------------------- the logic
shots = clean.inspect(d, recursive=False)
opts = clean.Options(); opts.want_dupes = True; opts.dupe_distance = max(opts.dupe_distance, 12)
def groups(rep): return sorted(tuple(sorted(s.path.name for s in g.shots)) + (g.best.path.name,) for g in rep.dupes)
plain = clean.judge(shots, opts)
check("copies and look-alikes were found", len(plain.dupes) == 18, len(plain.dupes))
n_first = len(hashed)
check("the first judging read the files that could be copies", n_first >= 36, n_first)
memo = clean.Memo()
first = clean.judge(shots, opts, None, memo)
check("judging again read no file", len(hashed) == n_first and groups(first) == groups(plain))
class Counting:  # np.bitwise_count as the look-alike comparison uses it
    def __call__(self, *a, **k): compared.append(1); return real_count(*a, **k)
clean.np.bitwise_count = Counting()
again = clean.judge(shots, opts, None, memo)
check("with what was kept: no photo compared again, same groups", not compared and groups(again) == groups(plain), len(compared))
fewer = [s for s in shots if not s.path.name.endswith("(2).jpg") and s.path.name != "PIC_000_again.jpg"]
kept = clean.judge(fewer, opts, None, memo); from_nothing = clean.judge(fewer, opts)
used = len(compared)
check("photos moved away: the kept pairs give what judging from nothing gives", groups(kept) == groups(from_nothing) and len(kept.dupes) == 17, len(kept.dupes))
compared.clear(); more = clean.judge(shots + [], opts, None, clean.Memo())
check("a fresh memo compares", len(compared) > 0)
compared.clear(); memo2 = clean.Memo(); clean.judge(fewer, opts, None, memo2); n = len(compared); clean.judge(shots, opts, None, memo2)
check("more shots than were compared: compared again, not trusted", len(compared) > n)
clean.np.bitwise_count = real_count

# ---------------------------------------------------------------- the page
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
from pages.clean import SHOT
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
w = A.MainWindow(); w.resize(1180, 720); w.show(); app.processEvents(); c = w.clean_page
w.open_fresh("clean"); c.folder.setText(str(d)); c.to_settings(); app.processEvents()
if c.q_dupes.value() != "near": c.q_dupes.seg.buttons["near"].click(); app.processEvents()
hashed.clear(); c.b_analyze.click(); t = time.time()
while time.time() - t < 90:
    app.processEvents(); time.sleep(0.01)
    if c.step == 2 and not (c.task and c.task.isRunning()): break
for _ in range(5): app.processEvents()
check("the page: result is up with its groups", c.report is not None and len(c.report.dupes) >= 12, c.report and len(c.report.dupes))
n_page = len(hashed); c.rejudge(); app.processEvents()
check("the page: judging again reads no file", len(hashed) == n_page, (n_page, len(hashed)))
going_before = len(c.going())
item = next(c.flat.item(i) for i in range(c.flat.count()) if c.flat.item(i).isSelected())
c.flat.scrollToItem(item); app.processEvents()
QTest.mouseClick(c.flat.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c.flat.visualItemRect(item).center()); app.processEvents()
check("the page: a click on a photo that was going keeps it", len(c.going()) == going_before - 1 and c.choice[(c.current_key(), item.data(SHOT))] is False)
c.b_move.set("rescue") if hasattr(c.b_move, "set") else None; c.mode_changed(); app.processEvents()
check("the page: the other mode moves the same photos", len(c.going()) == going_before - 1, (len(c.going()), going_before))
moved = len(c.going()); shots_before = len(c.shots); hashed.clear()
c.b_move.main.click(); t = time.time()
while time.time() - t < 60:
    app.processEvents(); time.sleep(0.01)
    if not (c.task and c.task.isRunning()) and len(c.shots) < shots_before: break
for _ in range(5): app.processEvents()
check("the page: the section's photos moved away and left the stock-take", len(c.shots) == shots_before - moved and moved > 0, (shots_before, moved, len(c.shots)))
check("the page: after the move no file was read to judge again", not hashed, len(hashed))

# ---------------------------------------------------------------- the shared list
g = ui.PhotoGrid(path_of=lambda it: it.data(Qt.ItemDataRole.UserRole)); tag = ui.selectable(g); g.resize(600, 400); g.show()
for i in range(3000): g.addItem(QListWidgetItem(f"p{i}"))
g.selectAll(); app.processEvents()
said = []; g.itemSelectionChanged.connect(lambda: said.append(1))
t = time.perf_counter(); g.clear(); took = time.perf_counter() - t; app.processEvents()
check("a list with 3000 selected empties and says so once", g.count() == 0 and len(said) == 1 and not tag.isVisible(), (len(said), f"{took:.2f}s"))
said.clear(); g.clear(); check("an empty list that is cleared says nothing", not said)
w.close(); shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if wrong else 0)

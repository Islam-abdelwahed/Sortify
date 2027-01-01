"""Made-up shots and drawn pictures only: numbered runs, planning in the background, the log."""
import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import numpy as np
import ui
tmp = Path(tempfile.mkdtemp())
SET = {"delete_to": "app"}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash, smart
from organizer.plan import Options, find_events, build_plan
from organizer.scan import Asset, MediaFile
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []; people.load_names = lambda: []
import app_log

# ---------------------------------------------------------------- numbered runs
rng = np.random.default_rng(5)
def unit(v): return (v / np.linalg.norm(v)).astype(np.float32)
P = [unit(rng.normal(size=128)) for _ in range(4)]
def face(i): return [0.3, 0.95, unit(P[i] + 0.03 * rng.normal(size=128)).tolist()]
assets, fd = [], {}
def add(name, who, source="file", when=datetime(2026, 1, 1)):
    p = Path("X:/fake") / name; mf = MediaFile(p, "image", when, source); assets.append(Asset(p.stem, mf, [mf])); fd[p] = [face(w) for w in who]
for i in range(8): add(f"10000249{40 + i}.jpg", [0, 1] if i % 2 else [0])          # run A: people 0/1, numbers together
for i in range(8): add(f"10000290{10 + 3 * i}.jpg", [2])                             # run B: person 2, far from A
for i in range(7): add(f"10000249{50 + 2 * i}.jpg", [])                              # near A's numbers, nobody in them
for i in range(7): add(f"1000077{100 + 90 * i}.jpg", [0])                            # person 0 again, numbers far apart
for i in range(4): add(f"10000600{10 + i}.jpg", [3])                                 # too few
for i in range(8): add(f"Snapchat-5500{10 + i}.jpg", [3])                            # an app's ids, not a counter
smart._look = lambda path, cache: None  # no picture to compare: only numbers and faces can join
opts = Options(smart_events=True)
ev = find_events(assets, opts, fd)
print("outings:", [(e.folder, sorted(int(a.primary.path.stem[-2:]) for a in e.assets)) for e in ev])
inside = {a.primary.path.name for e in ev for a in e.assets}
print("nobody-in-them left out:", not any(n.startswith("10000249") and int(n[8:10]) >= 50 and n in inside and not fd[Path("X:/fake") / n] for n in inside),
      "| far numbers left out:", not any(n.startswith("1000077") for n in inside), "| too few left out:", not any(n.startswith("10000600") for n in inside),
      "| Snapchat ids left out:", not any(n.startswith("Snap") for n in inside))
items = build_plan(assets, fd, opts, None, ev); print("plan folders:", sorted({it.folder for it in items if "Events" in it.folder}))
ev_off = find_events(assets, Options(smart_events=False), fd); print("smart off: outings", len(ev_off))
big, bfd = [], {}
for i in range(6000):
    p = Path("X:/big") / f"{2000000 + i * (1 if i % 7 else 90)}.jpg"; mf = MediaFile(p, "image", datetime(2026, 1, 1), "file"); big.append(Asset(p.stem, mf, [mf])); bfd[p] = [face(i % 4)]
t = time.perf_counter(); pe = smart._people_ids(bfd); t1 = time.perf_counter() - t
t = time.perf_counter(); out = smart._gather_numbered_runs(big, opts, bfd, pe, []); print(f"6000 undated shots: numbered runs in {time.perf_counter() - t:.2f}s, {len(out)} outings (people ids {t1:.1f}s)")

# ---------------------------------------------------------------- the window
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
import pages.sort as SP
fails = []
ui.show_failure = lambda parent, tb, doing="": fails.append(tb)
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
app_log.install()
d = tmp / "shots"; d.mkdir()
for g, start in enumerate((datetime(2024, 5, 1, 18), datetime(2024, 7, 9, 12))):
    for i in range(30):
        im = Image.new("RGB", (320, 240), (30 + 7 * i, 200 - 5 * i, 60 + 90 * g)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = (start + timedelta(minutes=3 * i)).strftime("%Y:%m:%d %H:%M:%S"); im.save(d / f"IMG_{2000 + 100 * g + i}.jpg", exif=ex)
w = A.MainWindow(); w.resize(1280, 800); w.show(); app.processEvents()
def settle(limit=150):
    t = time.time()
    while time.time() - t < limit:
        app.processEvents()
        if not (w.sort_page.task and w.sort_page.task.isRunning()) and w.sort_page.plan_job is None and w.sort_page.flow.currentIndex() != 2:
            for _ in range(5): app.processEvents()
            return
        time.sleep(0.005)
    raise SystemExit("did not settle")
w.open("sort"); w.sort_page.src.setText(str(d)); w.sort_page.dst.setText(str(tmp / "out")); w.sort_page.to_settings(); w.sort_page.b_analyze.click()
app.processEvents(); print("while analysing: loading screen:", w.sort_page.flow.currentIndex() == 2, "| bar locked:", not w.top.isEnabled())
settle(); print("analysed: result step:", w.sort_page.flow.currentIndex() == 3, "| items:", len(w.sort_page.items), "| outings:", [e.folder for e in w.sort_page.events], "| apply enabled:", w.sort_page.b_apply.isEnabled(), "| bar unlocked:", w.top.isEnabled())
# the plan is built off the window thread
slow = SP.build_plan
def slow_plan(*a, **k): time.sleep(0.6); return slow(*a, **k)
SP.build_plan = slow_plan
node = w.sort_page.tree.findItems(w.sort_page.events[1].folder, Qt.MatchFlag.MatchRecursive)[0]; w.sort_page.tree.setCurrentItem(node); app.processEvents(); n_thumbs = w.sort_page.thumbs.count()
t = time.perf_counter(); w.sort_page.event_min.setValue(w.sort_page.event_min.value() + 1); dt = time.perf_counter() - t
ticks = 0
while w.sort_page.plan_job is not None: app.processEvents(); ticks += 1; time.sleep(0.01)
print(f"changing a setting returned in {dt * 1000:.0f} ms | window kept running ({ticks} ticks) while the plan was built | apply was off meanwhile then on:", w.sort_page.b_apply.isEnabled())
print("folder still open after the rebuild:", w.sort_page.tree.currentItem() is not None and w.sort_page.tree.currentItem().text(0) == w.sort_page.events[1].folder, "| thumbs:", w.sort_page.thumbs.count() == n_thumbs)
builds = []
def counting(*a, **k): builds.append(1); time.sleep(0.3); return slow(*a, **k)
SP.build_plan = counting
for _ in range(6): w.sort_page.event_span.setValue(w.sort_page.event_span.value() + 1); app.processEvents()
settle(); print("6 quick changes -> plans built:", len(builds), "(the first, then one for the last state) | span used:", w.sort_page.event_span.value())
SP.build_plan = slow
# a decision made while a plan is in the works is not lost
key = w.sort_page.events[0].key; node = next(n for n in w.sort_page.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive) if n.data(0, SP.EVENT_KEY) == key)
node.setCheckState(0, Qt.CheckState.Unchecked); settle()
print("outing turned down:", [(e.folder, e.accepted) for e in w.sort_page.events], "| still on it:", w.sort_page.tree.currentItem() is not None and w.sort_page.tree.currentItem().data(0, SP.EVENT_KEY) == key)
# delete keeps the folder open
node = w.sort_page.tree.findItems(w.sort_page.events[1].folder, Qt.MatchFlag.MatchRecursive)[0]; w.sort_page.tree.setCurrentItem(node); app.processEvents()
from pages import trash as trash_page
w.sort_page.thumbs.item(0).setSelected(True); w.sort_page.thumbs.delete(w.sort_page.thumbs.paths())
for j in list(trash_page._jobs): j.wait(30000)
settle(); print("deleted one: items:", len(w.sort_page.items), "| folder still open:", w.sort_page.tree.currentItem() is not None and "2024-07-09" in w.sort_page.tree.currentItem().text(0), "| thumbs:", w.sort_page.thumbs.count())
# a plan that fails is reported and does not leave the page stuck
def broken(*a, **k): raise RuntimeError("made-up failure")
SP.build_plan = broken; w.sort_page.go(1); w.sort_page.b_analyze.click(); settle()
print("failed plan: reported:", len(fails) == 1, "| not stuck on loading:", w.sort_page.flow.currentIndex() != 2, "| bar unlocked:", w.top.isEnabled(), "| job cleared:", w.sort_page.plan_job is None)
SP.build_plan = slow; w.sort_page.b_analyze.click(); settle(); print("works again after:", w.sort_page.flow.currentIndex() == 3, len(w.sort_page.items))
# a long plan says how far it is on the loading screen, and the stop button ends it
real_find = SP.find_events
def long_find(assets, opts, found, memo=None, watch=None):
    for n in range(400): time.sleep(0.01); watch("outings", n, 400)
    return real_find(assets, opts, found, memo)
SP.find_events = long_find; w.sort_page.go(1); w.sort_page.b_analyze.click()
t0 = time.time()
while time.time() - t0 < 60 and not (w.sort_page.plan_job is not None and "/ 400" in w.sort_page.load_text.text()): app.processEvents(); time.sleep(0.005)
shows = w.sort_page.flow.currentIndex() == 2 and "/ 400" in w.sort_page.load_text.text() and w.sort_page.b_cancel.isVisible() and w.sort_page.bar.maximum() == 400
w.sort_page.b_cancel.click(); settle()
stopped = w.sort_page.plan_job is None and w.sort_page.flow.currentIndex() == 1 and w.top.isEnabled() and time.time() - t0 < 3.5
print("long plan: progress and a stop button on the loading screen:", shows, "| stopped: back on the questions, unlocked, before it would have ended:", stopped)
SP.find_events = real_find; w.sort_page.b_analyze.click(); settle(); again = w.sort_page.flow.currentIndex() == 3 and len(w.sort_page.items) > 0
print("and the result comes up the next time:", again)
if not (shows and stopped and again): raise SystemExit("stopping a long plan failed")
w.close()
log = (tmp / "log.txt").read_text("utf-8").splitlines()
print("log lines:", len(log), "| has:", [k for k in ("Sortify started", "Analysed 60 shots", "Plan: ", "Task failed", "made-up failure", "Sortify closed") if any(k in l for l in log)])
print("first line:", log[0])
shutil.rmtree(tmp, ignore_errors=True); print("closed")

"""Drawn pictures only: a made-up 5-day holiday the time rules cut into 5 outings."""
import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import ui_theme as ui
tmp = Path(tempfile.mkdtemp()); SET = {}
ui.save_setting = lambda k, v: SET.__setitem__(k, v); ui.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
import sort_page as SP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import waitplan; waitplan.install(A, app)
import faulthandler; faulthandler.dump_traceback_later(200, exit=True)
d = tmp / "shots"; d.mkdir()
days = [datetime(2024, 7, 10 + i, 11) for i in range(5)] + [datetime(2024, 9, 1, 18)]
for g, start in enumerate(days):
    for i in range(16):
        im = Image.new("RGB", (160, 120), (20 + 9 * i, 40 * g, 90)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = (start + timedelta(minutes=4 * i)).strftime("%Y:%m:%d %H:%M:%S"); im.save(d / f"IMG_{3000 + 100 * g + i}.jpg", exif=ex)
def settle(w):
    t = time.time()
    while time.time() - t < 150:
        app.processEvents()
        if not (w.sort.task and w.sort.task.isRunning()) and w.sort.plan_job is None and w.sort.flow.currentIndex() != 2:
            for _ in range(5): app.processEvents()
            return
        time.sleep(0.005)
    raise SystemExit("did not settle")
def start():
    w = A.MainWindow(); w.resize(1280, 800); w.show(); w.open("sort"); w.sort.src.setText(str(d)); w.sort.dst.setText(str(tmp / "out")); w.sort.to_settings(); w.sort.b_analyze.click(); settle(w); return w
def folders(w): return [(e.folder, e.parts) for e in w.sort.events]
def events_in_plan(w): return sorted({it.folder.split("/", 2)[2] if "Events" in it.folder else "-" for it in w.sort.items})
w = start(); print("found:", folders(w)); print("result step: title hidden:", w.sort.head.isHidden(), "steps hidden:", w.sort.steps.isHidden(), "| thumbs height:", w.sort.thumbs.height(), "of window", w.height()); w.sort.go(1); app.processEvents(); print("back on settings: title back:", not w.sort.head.isHidden(), "steps back:", not w.sort.steps.isHidden()); w.sort.go(2); app.processEvents()
keys = [e.key for e in w.sort.events]
print("tree lets several be selected:", w.sort.tree.selectionMode() == SP.QAbstractItemView.SelectionMode.ExtendedSelection)
w.sort.event_names[keys[2]] = "Sahel"
kept = w.sort.merge_outings(keys[:5]); w.sort.replan_keeping(kept); settle(w)
print("merged the 5 days:", folders(w)); print("   plan folders:", events_in_plan(w), "| shots in it:", sum("Sahel" in it.folder for it in w.sort.items), "| the one name moved to it:", w.sort.event_names)
print("   still selected after the merge:", w.sort.tree.currentItem() is not None and w.sort.tree.currentItem().data(0, SP.EVENT_KEY) == kept, "| thumbs:", w.sort.thumbs.count())
print("   saved:", recent.find(str(d), str(tmp / "out")).get("merged") == w.sort.merges, len(w.sort.merges))
node = w.sort.tree.currentItem(); node.setCheckState(0, Qt.CheckState.Unchecked); settle(w); print("   merged outing turned down:", [(e.folder, e.accepted) for e in w.sort.events][:2], "| shots left events:", sum("Sahel" in it.folder for it in w.sort.items))
node = next(n for n in w.sort.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive) if n.data(0, SP.EVENT_KEY) == kept); node.setCheckState(0, Qt.CheckState.Checked); settle(w)
print("   ticked again: still one merged outing:", folders(w)[0])
w.close()
w2 = start(); print("program reopened:", folders(w2), "| merge came back:", len(w2.sort.merges) == 4)
w2.sort.event_min.setValue(17); settle(w2); print("rules changed so no outing is left:", folders(w2), "| no crash, merges kept for later:", len(w2.sort.merges))
w2.sort.event_min.setValue(15); settle(w2); print("rules back:", folders(w2))
w2.sort.split_outing(kept); w2.sort.replan_keeping(kept); settle(w2); print("unmerged:", folders(w2), "| name stays on the first day:", w2.sort.event_names)
k = [e.key for e in w2.sort.events]
a = w2.sort.merge_outings(k[0:2]); b = w2.sort.merge_outings(k[2:4]); w2.sort.replan(); settle(w2); print("two separate merges:", folders(w2))
c = w2.sort.merge_outings([a, b]); w2.sort.replan(); settle(w2); print("merging the two merged ones:", folders(w2))
c2 = w2.sort.merge_outings([c, k[5]]); w2.sort.replan(); settle(w2); print("adding September to it:", folders(w2))
w2.sort.tick_all_outings(False); settle(w2); print("none ticked:", [e.accepted for e in w2.sort.events], "| no shot in an outing folder:", not any("Events" in it.folder for it in w2.sort.items)); w2.sort.tick_all_outings(True); settle(w2); print("all ticked:", [e.accepted for e in w2.sort.events], "| saved:", recent.find(str(d), str(tmp / "out")).get("rejected"))
w2.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

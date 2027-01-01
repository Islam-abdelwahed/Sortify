import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import numpy as np
import ui
tmp = Path(tempfile.mkdtemp())
SET = {"delete_to": "app"}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash, memory, search, vision
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"
people.NAMES_FILE = tmp / "people.json"; memory.MEMORY_FILE = tmp / "memory.json"; memory.MEMORY_DIR = tmp / "memory"
faces.load_me_refs = lambda: []
from PySide6.QtWidgets import QApplication
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
d = tmp / "shots"; d.mkdir()
N = 24
for i in range(N): Image.new("RGB", (320, 240), (30 + 9 * i, 200 - 7 * i, 90)).save(d / f"IMG_{2000 + i}.jpg")
paths = [d / f"IMG_{2000 + i}.jpg" for i in range(N)]
# made-up faces: person A in shots 0-11, person B in 6-17 (both in 6-11), nobody in 18-23
rng = np.random.default_rng(1)
def unit(v): return (v / np.linalg.norm(v)).astype(np.float32)
A_, B_ = unit(rng.normal(size=128)), unit(rng.normal(size=128))
def face(v): return [0.3, 0.95, unit(v + 0.03 * rng.normal(size=128)).tolist()]
fake = {}
for i, p in enumerate(paths):
    rows = ([face(A_)] if i < 12 else []) + ([face(B_)] if 6 <= i < 18 else [])
    fake[p] = rows
faces.detect_many = lambda photos, progress=None, cancelled=None: {p: fake.get(p, []) for p in photos}
# made-up picture understanding: shots 4-9 and 20-21 are "beach"
class FakeIndex:
    def __init__(self): self.paths = list(paths); self.unreadable = 0
    def scores(self, text):
        hit = set(range(4, 10)) | {20, 21} if text == "beach" else set()
        return np.array([0.9 - 0.01 * i if i in hit else 0.0 for i in range(N)], dtype=np.float32)
vision.ready = lambda *a: True; vision.embed_images = lambda photos, cancelled=None, progress=None: {}; vision.unload = lambda: None; vision.embed_text = lambda t: None
search.Index = lambda vecs: FakeIndex()
search.pick = lambda ps, scores, strict: ([(p, float(s)) for p, s in sorted(zip(ps, scores), key=lambda x: -x[1]) if s > 0.5], False)
import app as A; from pages import trash as trash_page
ui.show_failure = lambda parent, tb, doing="": print("FAILURE:", tb[-1500:], flush=True)
trash_page.confirm = lambda *a: True
import faulthandler; faulthandler.dump_traceback_later(120, exit=True)
w = A.MainWindow(); w.resize(1300, 800); w.show(); app.processEvents()
print("pages:", list(w.page_of))
f = w.find_page; w.open("find"); app.processEvents()
def wait():
    f.task.wait(60000)
    for _ in range(20): app.processEvents()
def nums(ps): return sorted(int(p.stem[-2:]) for p in ps)
def vis(x): return x.isVisible()
print("empty page: copy enabled:", f.b_copy.isEnabled(), "| extras hidden:", not vis(f.how) and not vis(f.chk_only) and not vis(f.strict_box) and not vis(f.b_folders) and not vis(f.b_cancel))
f.open_folder(str(d)); wait()
print("read:", len(f.persons), "people, shown", f.faces_list.count(), "|", f.status.text()[:60])
f.faces_list.item(0).setSelected(True); app.processEvents(); first = nums(f.results)
print("one face:", first, "|", f.summary.text(), "| only-box shown:", vis(f.chk_only), "| how hidden:", not vis(f.how))
f.faces_list.item(1).setSelected(True); app.processEvents()
print("two faces together:", nums(f.results), "| how shown:", vis(f.how))
f.how.buttons["any"].click(); app.processEvents(); print("any of them:", len(f.results), "|", f.summary.text())
f.how.buttons["all"].click(); f.faces_list.clearSelection(); app.processEvents(); print("cleared:", len(f.results), repr(f.summary.text()))
f.query.setText("beach"); f.run_search(); wait()
print("words only:", nums(f.results), "|", f.summary.text(), "| strict shown:", vis(f.strict_box))
who = 0 if nums([p for p in f.persons[f.faces_list.item(0).data(A.Qt.ItemDataRole.UserRole)].photos])[0] == 0 else 1
f.faces_list.item(who).setSelected(True); app.processEvents()
print("person A + beach:", nums(f.results), "(expected 4..9) |", f.summary.text())
f.chk_only.setChecked(True); app.processEvents(); print("  and nobody else:", nums(f.results), "(expected 4, 5)"); f.chk_only.setChecked(False)
f.query.setText(""); f.run_search(); app.processEvents(); print("words removed: back to person A:", nums(f.results) == list(range(12)), "| strict hidden:", not vis(f.strict_box))
f.faces_list.clearSelection(); f.name_person(f.persons[f.faces_list.item(who).data(A.Qt.ItemDataRole.UserRole)], "Mona"); app.processEvents()
print("named:", [f.person_name(p) for p in f.persons], "| folders link shown:", vis(f.b_folders), "| remembered:", [(r["name"], r["photos"]) for r in memory.load()])
f.query.setText("mona"); f.run_search(); app.processEvents()
print("typing a name picks the person:", nums(f.results) == list(range(12)), "|", f.summary.text(), "| box emptied:", f.query.text() == "")
# copy off the window thread
out = tmp / "out"; out.mkdir(); f.copy([(p, out) for p in f.results[:5]], "x"); wait()
print("copied:", len(list(out.iterdir())), "|", f.status.text()[:40]); f.copy([(p, out) for p in f.results[:5]], "x"); wait(); print("copying again adds nothing:", len(list(out.iterdir())))
# delete from the results
f.photos.item(0).setSelected(True); gone = f.photos.paths()[0]; f.photos.delete([gone])
for j in list(trash_page._jobs): j.wait(30000)
for _ in range(20): app.processEvents()
print("deleted one from results: file gone:", not gone.exists(), "| left in results:", len(f.results), "| grid:", f.photos.count())
f.faces_list.selectAll(); app.processEvents(); print("every face chosen, the counter shows:", f.faces_count.isVisible(), len(f.faces_list.selectedItems()))
f.folder.setText(str(tmp)); app.processEvents(); print("the counter went with the faces:", not f.faces_count.isVisible())
print("folder changed: cleared:", not f.persons and f.index is None and f.faces_list.count() == 0, "|", f.status.text()[:30])
w.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

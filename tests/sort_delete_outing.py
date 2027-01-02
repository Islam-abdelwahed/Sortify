"""Drawn pictures only: right-click an outing in the result tree and delete it with its photos.
The photos go to the program's bin the way any delete does, the outing leaves the plan, and
what was decided about the other outings stays."""
import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import ui
tmp = Path(tempfile.mkdtemp()); SET = {"delete_to": "app"}  # the program's bin, never the real Recycle Bin
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PIL import Image
import lang
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
asked = []; answer = [QMessageBox.StandardButton.Yes]
QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), answer[0])[1])
import app as A
import pages.sort as SP
import pages.trash as trash_page
from organizer.plan import EVENTS
import faulthandler; faulthandler.dump_traceback_later(300, exit=True)
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
d = tmp / "shots"; d.mkdir()
def shot(name, when):
    im = Image.new("RGB", (160, 120), (len(name) * 9 % 255, 90, 120)); ex = im.getexif()
    ex.get_ifd(0x8769)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S"); im.save(d / name, exif=ex)
for i in range(16): shot(f"IMG_A{i:02}.jpg", datetime(2024, 7, 10, 11) + timedelta(minutes=4 * i))   # outing A
for i in range(16): shot(f"IMG_B{i:02}.jpg", datetime(2024, 7, 20, 11) + timedelta(minutes=4 * i))   # outing B
for i in range(16): shot(f"IMG_C{i:02}.jpg", datetime(2024, 8, 5, 11) + timedelta(minutes=4 * i))    # outing C
def settle(w):
    t = time.time()
    while time.time() - t < 150:
        app.processEvents()
        if not (w.sort_page.task and w.sort_page.task.isRunning()) and w.sort_page.plan_job is None and w.sort_page.flow.currentIndex() != 2:
            for _ in range(5): app.processEvents()
            return
        time.sleep(0.005)
    raise SystemExit("did not settle")
def start():
    w = A.MainWindow(); w.resize(1280, 800); w.show(); w.open("sort"); w.sort_page.src.setText(str(d)); w.sort_page.dst.setText(str(tmp / "out")); w.sort_page.to_settings(); w.sort_page.b_analyze.click(); settle(w); return w
def nodes(w): return w.sort_page.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive)
def node_of(w, key): return next(n for n in nodes(w) if n.data(0, SP.EVENT_KEY) == key)
def outing_of(w, name): return next(e for e in w.sort_page.events if any(a.primary.path.name == name for a in e.assets))
def where(w, name): return next((it.folder for it in w.sort_page.items if it.asset.primary.path.name == name), None)
DELETE = lang.T("احذف الخروجة بالصور اللي فيها ({0})…").split("{0}")[0]
def answering(pick):
    """ui.menu, with the menu answering *pick(menu)* at once instead of waiting for a click."""
    real = ui.menu
    def made(parent=None):
        m = real(parent); m.exec = lambda *a: pick(m)
        return m
    return real, made
def menu_on(w, node):
    """The entries the tree's menu shows on *node*."""
    seen = []
    real, ui.menu = answering(lambda m: seen.extend(x.text() for x in m.actions() if not x.isSeparator()) or None)
    try:
        w.sort_page.tree.setCurrentItem(node); w.sort_page.tree_menu(w.sort_page.tree.visualItemRect(node).center())
    finally:
        ui.menu = real
    return seen
def choose_delete(w, node):
    real, ui.menu = answering(lambda m: next((x for x in m.actions() if x.text().startswith(DELETE)), None))
    try:
        w.sort_page.tree_menu(w.sort_page.tree.visualItemRect(node).center())
    finally:
        ui.menu = real
    t = time.time()  # the delete runs off the window's thread, and the plan is built again after it
    while trash_page._jobs and time.time() - t < 60:
        app.processEvents(); time.sleep(0.005)
    settle(w)

w = start(); p = w.sort_page
check("the rules found three outings", len(p.events) == 3, [e.folder for e in p.events])
A_, B_, C_ = (outing_of(w, n) for n in ("IMG_A00.jpg", "IMG_B00.jpg", "IMG_C00.jpg"))
p.event_names[B_.key] = "Sea"; p.replan(); settle(w)
plain = next(n for n in nodes(w) if not n.data(0, SP.EVENT_KEY))  # the year, or the outings' group
check("a row that is not an outing: its menu does not offer it", not any(t.startswith(DELETE) for t in menu_on(w, plain)), menu_on(w, plain))
entries = menu_on(w, node_of(w, A_.key))
check("an outing's menu offers to delete it with its photos, and says how many", any(t.startswith(DELETE) and "16" in t for t in entries), entries)
# saying no changes nothing
gone_now = [a.primary.path for a in A_.assets]; answer[0] = QMessageBox.StandardButton.No
choose_delete(w, node_of(w, A_.key))
check("asked first, naming the count", asked and "16" in asked[-1], asked[-1:] and asked[-1][:40])
check("answered no: every photo is still there, and the outing too", all(x.exists() for x in gone_now) and len(p.events) == 3)
# saying yes
answer[0] = QMessageBox.StandardButton.Yes
p.tree.setCurrentItem(node_of(w, A_.key)); app.processEvents()
choose_delete(w, node_of(w, A_.key))
check("answered yes: the outing's photos are gone from the folder", not any(x.exists() for x in gone_now))
check("and they are in the program's bin, to be put back", len(trash.held()) == 16, len(trash.held()))
check("the other photos are untouched", all((d / f"IMG_{g}{i:02}.jpg").exists() for g in "BC" for i in range(16)))
check("the outing left the plan, the other two stayed", len(p.events) == 2 and not any(e.key == A_.key for e in p.events), [e.folder for e in p.events])
check("the plan has no photo of it any more", where(w, "IMG_A00.jpg") is None and len(p.items) == 32, len(p.items))
check("the grid shows none of them", all(Path(p.thumbs.item(i).data(Qt.ItemDataRole.UserRole) or "x").name[:5] != "IMG_A" for i in range(p.thumbs.count())))
check("the name given to another outing is kept, and is the whole folder name", where(w, "IMG_B00.jpg").endswith("/Sea"), where(w, "IMG_B00.jpg"))
# a photo put into an outing by hand goes with it
p.move_photos([str(d / "IMG_B00.jpg")], SP.IN_EVENT + C_.key); settle(w)
check("a photo moved by hand into C", outing_of(w, "IMG_B00.jpg").key == C_.key)
gone_now = [a.primary.path for a in outing_of(w, "IMG_C00.jpg").assets]
check("C now counts 17", len(gone_now) == 17 and any("17" in t for t in menu_on(w, node_of(w, C_.key))))
choose_delete(w, node_of(w, C_.key))
check("deleting C took the photo moved into it too", not (d / "IMG_B00.jpg").exists() and not any(x.exists() for x in gone_now))
check("what was decided about the moved photo is forgotten", str(d / "IMG_B00.jpg") not in p.moved, p.moved)
# B's key is the time of its first photo, which was moved out: its name stayed with the old key, as after any such move
check("one outing left, of B's other photos", len(p.events) == 1 and len(p.events[0].assets) == 15 and where(w, "IMG_B01.jpg", ) is not None and EVENTS in where(w, "IMG_B01.jpg"), [e.folder for e in p.events])
w.close()
w2 = start()
check("program reopened: the deleted outings do not come back", len(w2.sort_page.events) == 1 and len(w2.sort_page.items) == 15, [e.folder for e in w2.sort_page.events])
w2.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")
sys.exit(1 if wrong else 0)

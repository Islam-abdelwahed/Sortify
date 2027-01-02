"""Drawn pictures only: select photos and make them an outing from the menu, name it, untick it,
take a photo out of it, and find it again when the program is reopened."""
import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import ui
tmp = Path(tempfile.mkdtemp()); SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PIL import Image
import lang
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
import pages.sort as SP
from organizer.plan import EVENTS, MADE
import faulthandler; faulthandler.dump_traceback_later(300, exit=True)
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
d = tmp / "shots"; d.mkdir()
def shot(name, when=None):
    im = Image.new("RGB", (160, 120), (len(name) * 9 % 255, 90, 120)); ex = im.getexif()
    if when: ex.get_ifd(0x8769)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S")
    im.save(d / name, exif=ex)
for i in range(16): shot(f"IMG_{3000 + i}.jpg", datetime(2024, 7, 10, 11) + timedelta(minutes=4 * i))   # an outing the rules find
for i in range(4): shot(f"LONE_{i}.jpg", datetime(2024, 8, 2, 9 + 3 * i))      # four shots hours apart: no outing by the rules
for i in range(3): shot(f"chat_{i}.jpg")                                       # no date at all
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
def where(w, name): return next(it.folder for it in w.sort_page.items if it.asset.primary.path.name == name)
def select(w, names):
    """Open the folder the first of them is in, and select them in the grid."""
    p = w.sort_page; folder = where(w, names[0])
    p.tree.setCurrentItem(next(n for n in nodes(w) if n.data(0, Qt.ItemDataRole.UserRole) == folder)); app.processEvents()
    p.thumbs.clearSelection()
    for i in range(p.thumbs.count()):
        if Path(p.thumbs.item(i).data(Qt.ItemDataRole.UserRole) or "").name in names: p.thumbs.item(i).setSelected(True)
    return p.thumbs.item(0)
MAKE = lang.T("اعمل من الـ {0} صور دي خروجة").split("{0}")[0]
BACK = lang.T("رجّعها لمكانها الأصلي{0}").split("{0}")[0]
def entry(w, item, text):
    m = ui.menu(); own = w.sort_page.thumb_menu(m, item)
    return next(((a.text(), f) for a, f in own.items() if a.text().startswith(text)), None)  # the words: the entry goes with its menu

w = start(); p = w.sort_page
before = [e.folder for e in p.events]; home = where(w, "LONE_0.jpg")
check("the rules found one outing, and the lone shots are not in one", len(before) == 1 and EVENTS not in home, (before, home))
lone = [f"LONE_{i}.jpg" for i in range(4)]
item = select(w, lone[:1]); check("one photo selected: the menu does not offer an outing", entry(w, item, MAKE) is None)
item = select(w, lone[:3]); got = entry(w, item, MAKE)
check("three selected: the menu offers to make them an outing", got is not None and "3" in got[0], got and got[0])
got[1](); settle(w)
made = [e for e in p.events if e.key.startswith(MADE)]
check("an outing was made of them", len(made) == 1 and len(made[0].assets) == 3 and made[0].accepted, [e.folder for e in p.events])
check("it is named by the day of its photos", made[0].folder.startswith("2024-08-02") and made[0].reliable, made[0].folder)
check("the three are in its folder, the fourth is not", all(where(w, n) == f"2024/{EVENTS}/{made[0].folder}" for n in lone[:3]) and where(w, lone[3]) == home, where(w, lone[0]))
check("the outing the rules found is as it was", [e.folder for e in p.events if not e.key.startswith(MADE)] == before)
node = p.tree.currentItem(); check("the tree is on the new outing, with its tick", node is not None and node.data(0, SP.EVENT_KEY) == made[0].key and node.checkState(0) == Qt.CheckState.Checked)
check("the line under the result says what happened", "3" in p.status.text() and len(p.status.text()) > 20, p.status.text()[:60])
key = made[0].key
# it behaves as any outing: a name, a drop, a tick
p.event_names[key] = "Farm"; p.replan(); settle(w)
check("it can be named, and the name is the whole folder name, with no date", where(w, lone[0]).endswith("/Farm"), where(w, lone[0]))
check("a photo can be dropped on it", p.drop_target(next(n for n in nodes(w) if n.data(0, SP.EVENT_KEY) == key)) == SP.IN_EVENT + key)
p.move_photos([str(d / lone[3])], SP.IN_EVENT + key); settle(w); check("and joins it", where(w, lone[3]).endswith("/Farm"), where(w, lone[3]))
p.rejected.add(key); p.replan(); settle(w)
check("unticked: it stays listed, and its photos go back to the other folders", any(e.key == key and not e.accepted for e in p.events) and where(w, lone[0]) == home, where(w, lone[0]))
p.rejected.discard(key); p.replan(); settle(w); check("ticked again: they are back in it", where(w, lone[0]).endswith("/Farm"))
# photos with no date, and one taken out of an outing the rules found
item = select(w, ["chat_0.jpg", "chat_1.jpg", "chat_2.jpg"]); entry(w, item, MAKE)[1](); settle(w)
undated = next(e for e in p.events if e.key.startswith(MADE) and e.key != key)
check("photos with no date make an outing with a name, not a made-up date", not undated.reliable and where(w, "chat_0.jpg").startswith(f"{SP.UNKNOWN_YEAR}/{EVENTS}/"), where(w, "chat_0.jpg"))
item = select(w, ["IMG_3000.jpg", "IMG_3001.jpg"]); entry(w, item, MAKE)[1](); settle(w)
found = next(e for e in p.events if not e.key.startswith(MADE))
check("two photos of a found outing leave it for their own", len(found.assets) == 14 and where(w, "IMG_3000.jpg") != where(w, "IMG_3002.jpg"), (found.folder, where(w, "IMG_3000.jpg")))
check("every made outing has a key of its own", len({e.key for e in p.events}) == len(p.events) == 4, [e.key for e in p.events])
check("saved with the folder's decisions", recent.find(str(d), str(tmp / "out")).get("moved") == p.moved and len(p.moved) == 9, len(p.moved))
w.close()
w2 = start(); p = w2.sort_page
check("program reopened: the made outings are there, with the name", len([e for e in p.events if e.key.startswith(MADE)]) == 3 and where(w2, lone[0]).endswith("/Farm"), [e.folder for e in p.events])
item = select(w2, lone[:2]); back = entry(w2, item, BACK); check("the menu offers putting them back", back is not None and "2" in back[0], back and back[0])
back[1](); settle(w2)
check("two put back: they left the outing, and it goes on with the other two", where(w2, lone[0]) == home and where(w2, lone[2]).endswith("/Farm"), (where(w2, lone[0]), where(w2, lone[2])))
item = select(w2, lone[2:]); entry(w2, item, BACK)[1](); settle(w2)
check("the last two put back: the outing is gone", not any(e.key == key for e in p.events) and where(w2, lone[2]) == home, [e.folder for e in p.events])
p.q_events.seg.buttons["off"].click(); settle(w2); item = select(w2, lone[:3])
check("with outings turned off the menu does not offer one", entry(w2, item, MAKE) is None)
w2.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")
sys.exit(1 if wrong else 0)

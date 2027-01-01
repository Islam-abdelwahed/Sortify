"""Drawn pictures only: drag photos onto an outing or a folder, and put them back."""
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
from PySide6.QtCore import Qt, QMimeData, QPointF, QEvent
from PySide6.QtGui import QDropEvent, QDragEnterEvent
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
import pages.sort as SP
import faulthandler; faulthandler.dump_traceback_later(200, exit=True)
d = tmp / "shots"; d.mkdir()
def shot(name, when): 
    im = Image.new("RGB", (160, 120), (len(name) * 9 % 255, 90, 120)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S"); im.save(d / name, exif=ex)
for g, start in enumerate((datetime(2024, 7, 10, 11), datetime(2024, 9, 1, 18))):
    for i in range(16): shot(f"IMG_{3000 + 100 * g + i}.jpg", start + timedelta(minutes=4 * i))
for i in range(3): shot(f"LONE_{i}.jpg", datetime(2024, 7, 10, 20, i))      # same day, hours later: not in the outing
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
def node_of(w, text): return next(n for n in nodes(w) if n.text(0).startswith(text))
def where(w, name): return next(it.folder for it in w.sort_page.items if it.asset.primary.path.name == name)
w = start(); print("found:", [e.folder for e in w.sort_page.events], "| lone shot is in:", where(w, "LONE_0.jpg"))
print("grid can be dragged from:", w.sort_page.thumbs.dragEnabled(), "| tree takes drops:", w.sort_page.tree.viewport().acceptDrops())
ev_node = node_of(w, "2024-07-10"); other = node_of(w, "9 - Other") if any(n.text(0).startswith("9 - Other") for n in nodes(w)) else None
year = node_of(w, "2024")
print("targets: outing ->", w.sort_page.drop_target(ev_node), "| a year ->", w.sort_page.drop_target(year), "| nothing ->", w.sort_page.drop_target(None))
lone = [str(d / f"LONE_{i}.jpg") for i in range(3)]
# a real drop event on the outing's row
mime = QMimeData(); mime.setData(ui.PHOTO_MIME, "\n".join(lone[:2]).encode())
pos = QPointF(w.sort_page.tree.visualItemRect(ev_node).center())
enter = QDragEnterEvent(pos.toPoint(), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); app.sendEvent(w.sort_page.tree.viewport(), enter)
drop = QDropEvent(pos, Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); app.sendEvent(w.sort_page.tree.viewport(), drop); settle(w)
print("dropped 2 on the outing: entering accepted:", enter.isAccepted(), "| outing:", [e.folder for e in w.sort_page.events][0], "| they are in:", where(w, "LONE_0.jpg"), "| the third stays:", where(w, "LONE_2.jpg"))
print("   status:", w.sort_page.status.text()[:70])
foreign = QMimeData(); foreign.setText("not photos"); e2 = QDragEnterEvent(pos.toPoint(), Qt.DropAction.MoveAction, foreign, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); app.sendEvent(w.sort_page.tree.viewport(), e2); print("   a drag that is not ours is refused:", not e2.isAccepted())
ypos = QPointF(w.sort_page.tree.visualItemRect(node_of(w, "2024")).center()); e3 = QDragEnterEvent(ypos.toPoint(), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier); app.sendEvent(w.sort_page.tree.viewport(), e3); print("   a drop on a year is refused:", not e3.isAccepted())
# out of an outing into a plain folder
target = where(w, "LONE_2.jpg"); leaf = next(n for n in nodes(w) if n.data(0, Qt.ItemDataRole.UserRole) == target)
w.sort_page.move_photos([str(d / "IMG_3000.jpg")], w.sort_page.drop_target(leaf)); settle(w)
print("one outing shot dragged to", target, "->", where(w, "IMG_3000.jpg"), "| outing:", [e.folder for e in w.sort_page.events][0])
key2 = w.sort_page.events[1].key; w.sort_page.event_names[key2] = "Party"; w.sort_page.move_photos([lone[2]], SP.IN_EVENT + key2); settle(w); print("into a renamed outing:", where(w, "LONE_2.jpg"))
print("saved with the folder's decisions:", recent.find(str(d), str(tmp / "out")).get("moved") == w.sort_page.moved, len(w.sort_page.moved))
w.close()
w2 = start(); print("program reopened:", [e.folder for e in w2.sort_page.events], "|", where(w2, "LONE_0.jpg"), "|", where(w2, "IMG_3000.jpg"))
node = node_of(w2, "2024-07-10"); w2.sort_page.tree.setCurrentItem(node); app.processEvents()
for i in range(w2.sort_page.thumbs.count()):
    if w2.sort_page.thumbs.item(i).data(Qt.ItemDataRole.UserRole) in lone: w2.sort_page.thumbs.item(i).setSelected(True)
from PySide6.QtWidgets import QMenu
m = QMenu(); own = w2.sort_page.thumb_menu(m, w2.sort_page.thumbs.item(0)); back = [a for a in own if a.text().startswith(__import__("lang").T("رجّعها لمكانها الأصلي{0}").split("{0}")[0])]
print("menu offers putting back:", [a.text() for a in back]); own[back[0]](); settle(w2)
print("put back:", where(w2, "LONE_0.jpg"), "| outing:", [e.folder for e in w2.sort_page.events][0], "| moved left:", len(w2.sort_page.moved))
w2.sort_page.event_min.setValue(40); settle(w2); print("rules changed, the outing is gone: the shot dragged into it falls back to:", where(w2, "LONE_2.jpg"), "| no crash")
w2.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

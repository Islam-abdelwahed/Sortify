import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
import ui
tmp = Path(tempfile.mkdtemp())
SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash, memory
S.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"
people.NAMES_FILE = tmp / "people.json"; memory.MEMORY_FILE = tmp / "memory.json"; memory.MEMORY_DIR = tmp / "memory"
faces.load_me_refs = lambda: []
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PIL import Image
RENDER = len(sys.argv) > 1
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft); ui.apply_theme(app, "light")
import app as A
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent)); import waitplan; waitplan.install(A, app)
ui.show_failure = lambda parent, tb, doing="": print("FAILURE:", tb[-1500:], flush=True)
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
w = A.MainWindow()
if RENDER: w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
w.resize(1280, 800); w.show(); app.processEvents()
def vis(x): return x.isVisible()
print("starts on home:", w.pages.currentWidget() is w.home, "| brand shown:", vis(w.top.brand), "| home link hidden:", not vis(w.top.b_home), "| recent card hidden:", not vis(w.home.recent_card))
print("tiles:", list(w.home.tiles), "| bar icons:", list(w.top.icons), "| min window:", w.minimumSizeHint().width(), "x", w.minimumSizeHint().height())
if RENDER:
    out = Path(sys.argv[1]); w.grab().save(str(out / "home_light.png"))
for key in ("sort", "clean", "find", "import", "backup"):
    w.home.tiles[key].clicked.emit(); app.processEvents()
    ok = w.pages.currentWidget() is w.page_of[key] and vis(w.top.b_home) and not vis(w.top.brand)
    w.top.b_home.click(); app.processEvents(); print(f"  tile {key}: opens its page and shows the way home: {ok} | back home: {w.pages.currentWidget() is w.home}")
for key in ("people", "trash", "settings"):
    w.top.icons[key][0].click(); app.processEvents()
    print(f"  icon {key}: {type(w.pages.currentWidget()).__name__} | lit: {w.top.icons[key][0].isChecked()} | others off: {sum(b.isChecked() for b, _ in w.top.icons.values()) == 1}")
if RENDER:
    w.open("find"); app.processEvents(); w.grab().save(str(out / "find_light.png"))
w.settings_page.q_theme.seg.buttons["dark"].click(); app.processEvents(); print("dark theme:", ui.theme.mode, "| still on settings:", w.pages.currentWidget() is w.settings_page)
if RENDER:
    w.open("home"); app.processEvents(); w.grab().save(str(out / "home_dark.png"))
w.settings_page.q_theme.seg.buttons["light"].click(); app.processEvents()
# a recent sort, made with drawn pictures
d = tmp / "Trip photos"; d.mkdir()
for i in range(30):
    im = Image.new("RGB", (320, 240), (30 + 7 * i, 200 - 5 * i, 90)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = (datetime(2024, 5, 1, 18) + timedelta(minutes=3 * i)).strftime("%Y:%m:%d %H:%M:%S"); im.save(d / f"IMG_{2000 + i}.jpg", exif=ex)
w.open("sort"); w.sort_page.src.setText(str(d)); w.sort_page.dst.setText(str(tmp / "Sorted")); w.sort_page.to_settings(); w.sort_page.b_analyze.click(); w.sort_page.task.wait(120000)
for _ in range(20): app.processEvents()
key = w.sort_page.events[0].key; w.sort_page.event_names[key] = "Sea"; w.sort_page.replan()
print("bar locked while busy: n/a now | analysed:", len(w.sort_page.items), "| recent:", len(recent.load()))
w.open("home"); app.processEvents()
links = [w.home.recent_rows.itemAt(i).layout().itemAt(0).widget() for i in range(w.home.recent_rows.count())]
print("home shows recent:", vis(w.home.recent_card), [b.text() for b in links])
w.sort_page.src.setText(""); w.sort_page.dst.setText(""); w.sort_page.assets = None; w.sort_page.event_names.clear()
links[0].click(); w.sort_page.task.wait(120000)
for _ in range(20): app.processEvents()
print("reopened: on sort page:", w.pages.currentWidget() is w.page_of["sort"], "| result step:", w.sort_page.flow.currentIndex() == 3, "| items:", len(w.sort_page.items), "| name back:", w.sort_page.event_names == {key: "Sea"}, "| folders:", [e.folder for e in w.sort_page.events])
w.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")

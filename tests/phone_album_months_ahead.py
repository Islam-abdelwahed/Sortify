"""A made-up phone: the months of an album are read in the background when its names arrive, and no other folder."""
import sys, os, time, types, tempfile, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from organizer import iphone
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
reads = []; SLOW = {"wait": 0.0}
class Item:
    IsFolder = False
    def __init__(self, name): self.Name, self.size = name, 10
    def ExtendedProperty(self, key): return self.size if key == "System.Size" else None
class Items:
    def __init__(self, folder): self.folder = folder
    @property
    def Count(self):  # asking how many is what makes the phone read the folder
        time.sleep(SLOW["wait"]); reads.append(self.folder.Name); return len(self.folder.files)
    def Item(self, i): return self.folder.files[i]
class Folder:
    IsFolder = True
    def __init__(self, name, files): self.Name, self.files = name, [Item(f) for f in files]
    @property
    def GetFolder(self): return types.SimpleNamespace(Items=lambda: Items(self))
months = [Folder("202404__a", ["IMG_0100.HEIC"]), Folder("202405__a", ["IMG_0200.HEIC", "IMG_0200.MOV", "IMG_0201.JPG"]),
          Folder("202405__b", ["IMG_0950.HEIC"]), Folder("202406__a", ["IMG_1000.PNG"]), Folder("202407__a", ["IMG_1100.PNG"])]
phone = {"here": True}
iphone._phone = lambda shell: types.SimpleNamespace(Name="Apple iPhone") if phone["here"] else None
iphone._shell = lambda: None; iphone._month_folders = lambda p: months
def wait(a, limit=10):
    t = time.time()
    while a.busy() and time.time() - t < limit: time.sleep(0.01)
picks = [{"name": "IMG_0200.jpeg", "modified": "2024-05-10T09:00:00Z"}, {"name": "IMG_0201.jpeg", "modified": "2024-05-11T09:00:00Z"},
         {"name": "IMG_1000.jpeg", "modified": "2024-06-02T09:00:00Z"}, {"name": "IMG_5555.jpeg", "modified": ""}]
check("the album's months, the one with most photos first", iphone.album_months(picks) == [(2024, 5), (2024, 6)], iphone.album_months(picks))
a = iphone.Ahead(); a.add(iphone.album_months(picks)); wait(a)
check("both folders of May and the one of June were read, in that order", reads == ["202405__a", "202405__b", "202406__a"], reads)
check("no other month of the phone was touched", "202404__a" not in reads and "202407__a" not in reads)
check("idle again afterwards", not a.busy() and a.reading == "")
check("the log says what was read, with no file name", len(a.timings) == 3 and all("read ahead 2024" in t and "IMG_" not in t for t in a.timings), a.timings)
a.add([(2024, 5)]); wait(a)
check("a month asked for again is not read again", len(reads) == 3)
a.add([(2024, 7)]); wait(a)
check("a new month of a later album is read", reads[-1] == "202407__a" and len(reads) == 4)
# the copy starts while a folder is being read: that one ends, no other starts
reads.clear(); SLOW["wait"] = 0.4; b = iphone.Ahead(); b.add([(2024, 5), (2024, 6), (2024, 4)])
t = time.time()
while not b.reading and time.time() - t < 5: time.sleep(0.01)
named = b.reading; b.halt(); wait(b)
check("while it reads it says which month", "2024" in named, named)
check("halted: the folder in hand ended and no other was started", reads == ["202405__a"] and not b.busy(), reads)
SLOW["wait"] = 0.0
# no phone on the cable when the names arrive: nothing breaks, and the next album tries again
reads.clear(); phone["here"] = False; c = iphone.Ahead(); c.add([(2024, 5)]); wait(c)
check("no phone: nothing read, nothing raised, idle", reads == [] and not c.busy())
phone["here"] = True; c.add([(2024, 5)]); wait(c)
check("the phone is there for the next album: its month is read", reads == ["202405__a", "202405__b"], reads)

# ---------------------------------------------------------------- the page
tmp = Path(tempfile.mkdtemp())
import lang, ui, app_log
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
logged = []; app_log.write = lambda m: logged.append(m)
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([]); ui.apply_theme(app, "light")
from pages.phone_import import ImportPage
iphone._read_into = lambda item, target, cancelled: (Path(target).write_bytes(b"x" * item.size), item.size)[1]
page = ImportPage(); reads.clear()
page.add_album("Trip", picks); wait(page.ahead)
check("the page: an album arrived and its months were read, before any copy was asked for", reads == ["202405__a", "202405__b", "202406__a"], reads)
page.check_dest = lambda: tmp; page.confirm_move = lambda *a, **k: True
SLOW["wait"] = 0.3; page.add_album("More", [{"name": "IMG_1100.jpeg", "modified": "2024-07-03T09:00:00Z"}])
page.start_albums(); t = time.time(); said = set()
while time.time() - t < 30 and (page.task and page.task.isRunning() or page.step != 2): app.processEvents(); said.add(page.load_text.text()); time.sleep(0.01)
for _ in range(5): app.processEvents()
copied = sorted(p.name for p in tmp.rglob("*") if p.is_file())
check("the page: the copy waited for the month in hand, then copied the picked shots", "IMG_0200.HEIC" in copied and "IMG_0200.MOV" in copied and "IMG_1100.PNG" in copied, copied)
check("the page: while it waited the screen named the month being read", any("2024-07" in s for s in said), sorted(s for s in said if s)[:4])
check("the page: the read-ahead is in the log, before the search", any("read ahead 202405__a" in m for m in logged) and not any("IMG_" in m for m in logged))
check("the page: nothing is read ahead once the copy has begun", not page.ahead.busy())
page.stop(); shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if wrong else 0)

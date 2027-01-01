import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import numpy as np
import ui
ui.store.save_setting = lambda *a, **k: None; ui.store.load_settings = lambda: {}
from organizer import faces, people, memory
tmp = Path(tempfile.mkdtemp())
people.NAMES_FILE = tmp / "people.json"; memory.MEMORY_FILE = tmp / "memory.json"; memory.MEMORY_DIR = tmp / "memory"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []
rng = np.random.default_rng(3)
def unit(v): return v / np.linalg.norm(v)
base = [unit(rng.normal(size=128)).astype(np.float32) for _ in range(4)]
crop = tmp / "crop.jpg"; crop.write_bytes(b"x" * 10)
class Cover:  # stands for people.Face: only .crop is read
    def __init__(self, c): self.crop = c
    def has_crop(self): return self.crop.is_file()
def person(i, photos, name="", noise=0.05, cover=True):
    c = unit(base[i] + noise * rng.normal(size=128)).astype(np.float32)
    return people.Person([], c, name, Cover(crop) if cover else None, {Path(f"X:/p{i}_{k}.jpg") for k in range(photos)})
people.save_name("Old friend", base[3])
print("before any folder: shows earlier names:", [(r["name"], r["photos"], r["id"][:5]) for r in memory.load()])
memory.remember([person(0, 40, "Mona"), person(1, 12), person(2, 2)])
rows = memory.load(); print("after folder 1:", [(r["name"], r["photos"]) for r in rows], "| pictures kept:", len(list(memory.MEMORY_DIR.iterdir())), "| passer-by (2 photos) left out:", len(rows) == 3)
ids = {r["name"]: r["id"] for r in rows}
memory.remember([person(0, 10), person(1, 30), person(3, 5, "Old friend")])
rows = memory.load(); print("after folder 2:", [(r["name"], r["photos"]) for r in rows], "| same people, no new rows:", len(rows) == 3, "| Mona kept her id:", ids["Mona"] in [r["id"] for r in rows],
      "| pictures:", len(list(memory.MEMORY_DIR.iterdir())), "| ids unique:", len({r["id"] for r in rows}) == len(rows))
p1 = next(r for r in rows if not r["name"]); print("averaged print still the same person:", round(float(p1["print"] @ base[1]), 3))
memory.rename(p1["id"], " Karim "); print("named:", sorted(n for n, _ in people.load_names()), "| row name:", next(r["name"] for r in memory.load() if r["id"] == p1["id"]))
memory.rename(p1["id"], ""); print("name taken away:", sorted(n for n, _ in people.load_names()))
mona = next(r for r in memory.load() if r["name"] == "Mona"); memory.forget(mona["id"])
print("forgot Mona: rows", [(r["name"], r["photos"]) for r in memory.load()], "| names:", sorted(n for n, _ in people.load_names()), "| her picture removed:", not Path(mona["crop"]).exists())
# ---- the page and the app
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
people.load_names_real = people.load_names
import app as A
w = A.MainWindow(); w.show(); app.processEvents()
print("pages:", list(w.page_of))
page = next(w.pages.widget(i) for i in range(w.pages.count()) if type(w.pages.widget(i)).__name__ == "PeoplePage")
w.open("people"); app.processEvents()
print("page shows:", page.grid.count(), "people:", [page.grid.item(i).text().replace("\n", " / ") for i in range(page.grid.count())])
print("settings has no names card:", not hasattr(w.settings_page, "names_box"), "| on people page:", w.pages.currentWidget() is page)
from PySide6.QtWidgets import QMessageBox, QListWidget
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
g = page.grid; at = lambda n: g.visualItemRect(g.item(n)).center(); n0 = g.count(); bad = []
QTest.mouseClick(g.viewport(), Qt.MouseButton.LeftButton, pos=at(0)); QTest.mouseClick(g.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, at(1)); app.processEvents()
ok = len(g.selectedItems()) == 2 and page.count_tag.isVisible(); print("several people can be selected, the counter shows:", ok, page.count_tag.text()); bad += [] if ok else [1]
asked = []; QMessageBox.question = staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), QMessageBox.StandardButton.Yes)[1])
page.forget(g.selectedItems()); app.processEvents()
ok = g.count() == n0 - 2 and len(asked) == 1 and len(memory.load()) == n0 - 2; print("forget the selected: asked once, both gone:", ok, g.count()); bad += [] if ok else [1]
w.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed"); sys.exit(1 if bad else 0)

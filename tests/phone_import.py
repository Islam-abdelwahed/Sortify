"""A made-up phone (no real device, no photos): the album search finds the same files as before,
reads each folder once, and says where the time went."""
import sys, os, tempfile, shutil, types
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime
from organizer import iphone
reads = []
class Item:
    IsFolder = False
    def __init__(self, name, size=10): self.Name, self.size = name, size
    def ExtendedProperty(self, key): return self.size if key == "System.Size" else datetime(2024, 5, 1, 10, 0)
class Items:
    def __init__(self, rows): self.rows = rows; self.Count = len(rows)
    def Item(self, i): return self.rows[i]
class Folder:
    IsFolder = True
    def __init__(self, name, files): self.Name, self.files = name, [Item(f) for f in files]
    @property
    def GetFolder(self):
        outer = self
        class G:
            def Items(_): reads.append(outer.Name); return Items(outer.files)
        return G()
months = [Folder("202404__a", ["IMG_0100.HEIC", "IMG_0101.JPG"]),
          Folder("202405__a", ["IMG_0200.HEIC", "IMG_0200.MOV", "IMG_E0200.HEIC", "IMG_0200.AAE", "IMG_0201.JPG"] + [f"IMG_{n:04}.JPG" for n in range(300, 900)]),
          Folder("202405__b", ["IMG_0950.HEIC"]), Folder("202406__a", ["IMG_1000.PNG"])]
iphone._phone = lambda shell: types.SimpleNamespace(Name="Apple iPhone"); iphone._shell = lambda: None; iphone._month_folders = lambda phone: months
copied = []
def fake_read(item, target, cancelled): Path(target).write_bytes(b"x" * item.size); copied.append(item.Name); return item.size
iphone._read_into = fake_read
tmp = Path(tempfile.mkdtemp()); said = []
picks = [{"name": "IMG_0200.jpeg", "modified": "2024-05-10T09:00:00Z"}, {"name": "IMG_0201.jpeg", "modified": "2024-05-11T09:00:00Z"},
         {"name": "IMG_0950.jpeg", "modified": "2024-05-20T09:00:00Z"}, {"name": "IMG_0100.jpeg", "modified": "2024-05-01T00:30:00+03:00"},
         {"name": "IMG_7777.jpeg", "modified": "2024-05-15T09:00:00Z"}, {"name": "IMG_0200.jpeg", "modified": "2024-05-10T09:00:00Z"}, {"name": "IMG_5555.jpeg", "modified": ""}]
r = iphone.import_albums([("Trip", picks)], tmp, progress=lambda text, done, total: said.append(text))
print("copied:", sorted(copied))
print("all four files of the shot, the second 202405 folder, and the neighbour month:", set(copied) == {"IMG_0200.HEIC", "IMG_0200.MOV", "IMG_E0200.HEIC", "IMG_0200.AAE", "IMG_0201.JPG", "IMG_0950.HEIC", "IMG_0100.HEIC"})
print("not found:", [n for _a, n in r.unmatched], "| copied", r.copied, "| a pick named twice copied once:", copied.count("IMG_0200.HEIC") == 1)
print("each folder read once:", sorted(reads), len(reads) == len(set(reads)))
print("screen named the months:", sorted({t for t in said if "2024-" in t}))
print("timings:"); [print("   ", t) for t in r.timings]
print("no file name in the timings:", not any("IMG_" in t for t in r.timings))
shutil.rmtree(tmp, ignore_errors=True)

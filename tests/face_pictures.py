"""Drawn pictures and a stand-in for the face model: reading faces keeps no face pictures; one is cut per person."""
import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import numpy as np
from PIL import Image
tmp = Path(tempfile.mkdtemp())
from organizer import faces, people
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "thumbs"; faces.FACE_DIR = faces.THUMB_DIR / "faces"; faces.CACHE_FILE = tmp / "faces.json"
faces.load_me_refs = lambda: []; people.load_names = lambda: []
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
# a stand-in for the model: every picture has two "faces", a big one and a smaller one
calls = {"found": 0}
def rows(bgr):
    calls["found"] += 1
    row = np.zeros(15, np.float32); row[3], row[14] = bgr.shape[0] * 0.5, 0.95
    small = row.copy(); small[3] = bgr.shape[0] * 0.3
    return [row, small]
class Rec:
    def alignCrop(self, bgr, row): return np.full((112, 112, 3), int(row[3]) % 255, np.uint8)
    def feature(self, crop): v = np.ones((1, 128), np.float32); v[0, 0] = float(crop[0, 0, 0]); return v
faces._face_rows = rows; faces._recognizer = lambda: Rec()
d = tmp / "Dump"; d.mkdir(); photos = []
for n in range(5):
    f = d / f"IMG_{n}.jpg"; Image.new("RGB", (640, 480), (40 * n, 90, 150)).save(f); photos.append(f)
found = faces.detect_many(photos)
check("every photo was read and each has its two faces with prints", len(found) == 5 and all(len(v) == 2 and len(v[0]) == 3 for v in found.values()))
check("reading kept the small pictures of the photos", len(list(faces.THUMB_DIR.glob("*.jpg"))) == 5)
check("reading kept no picture of any face", not faces.FACE_DIR.exists() or not list(faces.FACE_DIR.iterdir()))
all_faces = people.collect(found); check("ten faces to group", len(all_faces) == 10)
a = people.Person(all_faces[:6], all_faces[0].vec, cover=all_faces[0], photos={f.path for f in all_faces[:6]})
b = people.Person(all_faces[6:8], all_faces[6].vec, cover=all_faces[7], photos={all_faces[6].path})
c = people.Person(all_faces[8:], all_faces[8].vec, name="Mona", cover=all_faces[9], photos={all_faces[8].path})
before = calls["found"]
made = people.make_covers([a, b, c], least=3)
check("covers cut for the one seen often and the named one, not the passer-by", made == 2 and a.cover.crop.is_file() and c.cover.crop.is_file() and not b.cover.crop.exists(), made)
check("one picture per person: two files for ten faces", len(list(faces.FACE_DIR.iterdir())) == 2)
check("each cost opening one photo", calls["found"] - before == 2)
check("asked again: nothing is cut twice", people.make_covers([a, b, c], least=3) == 0 and calls["found"] - before == 2)
check("the passer-by gets one when they come on show", people.make_covers([a, b, c], least=1) == 1 and b.cover.crop.is_file())
check("the right face of the photo was cut (the second one)", b.cover.n == 1 and faces.make_face_crop(b.cover.path, 1) == b.cover.crop)
check("a face number the photo does not have gives nothing", faces.make_face_crop(photos[0], 7) is None)
check("a file that is gone gives nothing, and no error", faces.make_face_crop(d / "gone.jpg", 0) is None)
sys.exit(1 if wrong else 0)

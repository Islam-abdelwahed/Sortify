"""Made-up files only: two photos with one name landing in one folder. Nothing moves until the
clash is found, and then replace, skip and rename each do what they say, and undo puts back
what a replace took away."""
import sys, os, tempfile, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from organizer import apply as fileops
from organizer.plan import Item
from organizer.scan import Asset, MediaFile
from datetime import datetime
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)

def shot(folder, name, text):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name; p.write_text(text); return p

def item(path, folder):
    mf = MediaFile(path, "image", datetime(2024, 5, 1), "exif")
    return Item(Asset(path.stem, mf, [mf]), folder, 0, [(path, path.name)])

def fresh():
    tmp = Path(tempfile.mkdtemp())
    a = shot(tmp / "a", "IMG_1.jpg", "first")
    b = shot(tmp / "b", "IMG_1.jpg", "second")
    return tmp, [item(a, "out"), item(b, "out")]

# rename keeps both
tmp, items = fresh()
check("the clash is seen before anything moves", len(fileops.clashes(items, tmp / "dest")) == 1)
check("and nothing has moved yet", (tmp / "a" / "IMG_1.jpg").exists() and not (tmp / "dest").exists())
log = fileops.apply_plan(items, tmp / "dest", "copy", on_clash=fileops.RENAME)
names = sorted(p.name for p in (tmp / "dest" / "out").glob("*.jpg"))
check("rename: both are there, the second with a number", names == ["IMG_1 (2).jpg", "IMG_1.jpg"] and (tmp / "dest" / "out" / "IMG_1.jpg").read_text() == "first" and (tmp / "dest" / "out" / "IMG_1 (2).jpg").read_text() == "second", names)
fileops.undo(log)
check("undo of a copy removes both copies and leaves the originals", not (tmp / "dest" / "out" / "IMG_1.jpg").exists() and (tmp / "a" / "IMG_1.jpg").read_text() == "first")
shutil.rmtree(tmp, ignore_errors=True)

# skip leaves the second where it is
tmp, items = fresh()
fileops.apply_plan(items, tmp / "dest", "move", on_clash=fileops.SKIP)
check("skip: the first moved, the second stayed in its folder", (tmp / "dest" / "out" / "IMG_1.jpg").read_text() == "first" and (tmp / "b" / "IMG_1.jpg").read_text() == "second" and not (tmp / "a" / "IMG_1.jpg").exists())
check("skip: no second file was written", sorted(p.name for p in (tmp / "dest" / "out").glob("*")) == ["IMG_1.jpg"])
shutil.rmtree(tmp, ignore_errors=True)

# replace keeps the old file, and undo puts it back
tmp, items = fresh()
log = fileops.apply_plan(items, tmp / "dest", "move", on_clash=fileops.REPLACE)
check("replace: the name holds the second photo", (tmp / "dest" / "out" / "IMG_1.jpg").read_text() == "second")
check("replace: the first photo is not lost, it is kept beside the log", any(p.read_text() == "first" for p in (tmp / "dest" / fileops.LOG_DIR).rglob("*IMG_1.jpg")))
check("replace: both originals left their folders", not (tmp / "a" / "IMG_1.jpg").exists() and not (tmp / "b" / "IMG_1.jpg").exists())
restored, skipped = fileops.undo(log)
check("undo of replace: both photos are back where they were", (tmp / "a" / "IMG_1.jpg").read_text() == "first" and (tmp / "b" / "IMG_1.jpg").read_text() == "second", (restored, skipped))
check("undo of replace: the destination no longer holds them", not (tmp / "dest" / "out" / "IMG_1.jpg").exists())
shutil.rmtree(tmp, ignore_errors=True)

# a name already in the destination from before
tmp, items = fresh()
shot(tmp / "dest" / "out", "IMG_1.jpg", "older")
check("a name already in the destination is a clash too", len(fileops.clashes(items[:1], tmp / "dest")) == 1)
log = fileops.apply_plan(items[:1], tmp / "dest", "copy", on_clash=fileops.REPLACE)
check("replace over an older file: the new one is there, the older is kept", (tmp / "dest" / "out" / "IMG_1.jpg").read_text() == "first" and any(p.read_text() == "older" for p in (tmp / "dest" / fileops.LOG_DIR).rglob("*IMG_1.jpg")))
fileops.undo(log)
check("undo puts the older file back", (tmp / "dest" / "out" / "IMG_1.jpg").read_text() == "older")
shutil.rmtree(tmp, ignore_errors=True)

# a photo and its RAW share the suffix
tmp = Path(tempfile.mkdtemp())
shot(tmp / "a", "IMG_1.jpg", "j1"); shot(tmp / "a", "IMG_1.CR2", "r1")
shot(tmp / "b", "IMG_1.jpg", "j2"); shot(tmp / "b", "IMG_1.CR2", "r2")
def pair(folder):
    jpg, raw = folder / "IMG_1.jpg", folder / "IMG_1.CR2"
    mf, rf = MediaFile(jpg, "image", datetime(2024, 5, 1), "exif"), MediaFile(raw, "image", datetime(2024, 5, 1), "exif")
    return Item(Asset(jpg.stem, mf, [mf, rf]), "out", 0, [(jpg, jpg.name), (raw, raw.name)])
fileops.apply_plan([pair(tmp / "a"), pair(tmp / "b")], tmp / "dest", "copy", on_clash=fileops.RENAME)
names = sorted(p.name for p in (tmp / "dest" / "out").iterdir())
check("rename keeps a photo and its RAW under one number", names == ["IMG_1 (2).CR2", "IMG_1 (2).jpg", "IMG_1.CR2", "IMG_1.jpg"], names)
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if wrong else 0)

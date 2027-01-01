import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
from organizer.plan import Options, find_events
from organizer.scan import Asset, MediaFile
def lib(places):
    out = []
    for i in range(40):
        p = Path("X:/f") / f"IMG_{i:04}.jpg"; mf = MediaFile(p, "image", datetime(2024, 5, 1, 10) + timedelta(minutes=5 * i), "exif"); mf.gps = places(i); out.append(Asset(p.stem, mf, [mf]))
    return out
cairo, alex, giza = (30.04, 31.24), (31.20, 29.92), (30.01, 31.21)
for name, fn in (("no places at all", lambda i: None), ("all in Cairo", lambda i: cairo), ("Cairo then Giza (about 5 km)", lambda i: cairo if i < 20 else giza),
                 ("Cairo then Alexandria, 5 minutes apart on the clock", lambda i: cairo if i < 20 else alex), ("only some shots have a place", lambda i: (cairo if i < 20 else alex) if i % 3 == 0 else None)):
    print(f"{name}: {[e.folder for e in find_events(lib(fn), Options(name_places=False))]}")

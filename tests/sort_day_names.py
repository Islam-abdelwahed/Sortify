"""Made-up shots only: a name with the day and no hour joins that day's single outing."""
import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
from organizer import smart
from organizer.plan import Options, find_events, build_plan
from organizer.scan import Asset, MediaFile, name_date, name_has_hour
smart._look = lambda path, cache: None
one = [0.3, 0.95, [1.0] + [0.0] * 127]
def make():
    assets, fd = [], {}
    def add(name, when=None, source="exif", shot=False, who=1):
        p = Path("X:/fake") / name
        if source == "name": when = name_date(p)
        mf = MediaFile(p, "image", when, source); mf.is_screenshot = shot
        assets.append(Asset(p.stem, mf, [mf])); fd[p] = [one] * who
    for d, h in ((datetime(2024, 5, 1), 18), (datetime(2024, 6, 2), 9), (datetime(2024, 6, 2), 19), (datetime(2024, 7, 3), 15)):
        for i in range(30): add(f"IMG_{d:%m%d}{h:02d}{i:02d}.jpg", d + timedelta(hours=h, minutes=3 * i))
    for n in (1, 2, 3): add(f"IMG-20240501-WA000{n}.jpg", source="name")      # one outing that day
    add("IMG-20240501-WA0009.jpg", source="name", who=0)                      # same day, nobody in it
    add("IMG-20240602-WA0001.jpg", source="name")                             # two outings that day
    add("IMG-20240703-WA0001.jpg", source="name")                             # its outing gets turned down
    add("IMG-20240810-WA0001.jpg", source="name")                             # no outing that day
    add("20240501_093000.jpg", source="name")                                 # the name has the hour
    add("Screenshot 2024-05-01.jpg", source="name", shot=True)
    return assets, fd
print("name_has_hour:", name_has_hour(Path("IMG-20240501-WA0001.jpg")), name_has_hour(Path("20240501_093000.jpg")), name_has_hour(Path("IMG_4521.jpg")))
for smart_on in (False, True):
    assets, fd = make()
    opts = Options(smart_events=smart_on, rejected_events={"2024-07-03T15:00:00"})
    ev = find_events(assets, opts, fd)
    extra = {e.folder: sorted(a.primary.path.name for a in e.assets if not a.primary.path.name.startswith("IMG_")) for e in ev}
    print(f"smart {'on' if smart_on else 'off'}:")
    for folder, names in extra.items(): print("   ", folder, "+", names)
    items = build_plan(assets, fd, opts, None, ev)
    where = {it.asset.primary.path.name: it.folder for it in items}
    for n in ("IMG-20240501-WA0001.jpg", "IMG-20240501-WA0009.jpg", "IMG-20240602-WA0001.jpg", "IMG-20240810-WA0001.jpg", "20240501_093000.jpg"): print("      ", n, "->", where[n])
    ev2 = find_events(assets, opts, fd); print("    same again on a second run:", [e.folder for e in ev2] == [e.folder for e in ev])

"""Made-up shots with made-up looks: the smart outings and the borrowed people counts come out as
they did before the comparison was made to work in blocks, it says how far it is, and it can be stopped."""
import sys, os, json, hashlib, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import replace
import numpy as np
from organizer import smart, plan
from organizer.plan import Memo, Options, build_plan, find_events
from organizer.scan import Asset, MediaFile
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)

def make(n_shots: int, seed: int, shuffled: bool):
    rng = np.random.default_rng(seed)
    unit = lambda v: (v / np.linalg.norm(v)).astype(np.float32)
    who = [unit(rng.normal(size=128)) for _ in range(9)]
    D = smart.LOOK_SIZE
    LOOK, assets, fd = {}, [], {}
    levels = [0.04, 0.1, 0.16, 0.3, 0.5, 0.9, 1.6, 2.4]
    def add(name, when, source, people, base, kind="image", shot=False):
        p = Path("X:/fake") / name
        mf = MediaFile(p, kind, when, source)
        if shot: mf.is_screenshot = True
        assets.append(Asset(p.stem, mf, [mf]))
        if kind == "image":
            fd[p] = [[0.3, 0.95, unit(who[w] + 0.03 * rng.normal(size=128)).tolist()] for w in people]
            r = levels[int(rng.integers(len(levels)))]
            LOOK[p] = None if rng.random() < 0.01 else unit(base + np.sqrt(r / D) * rng.normal(size=D))
    day, n, counter = datetime(2022, 1, 3, 10), 0, 1000
    while len(assets) < n_shots:
        base = unit(rng.normal(size=D)); cast = [int(x) for x in rng.choice(9, size=int(rng.integers(1, 4)), replace=False)]
        kind = int(rng.integers(8)); size = int(rng.integers(3, 34))
        day += timedelta(days=int(rng.integers(0, 4)), hours=int(rng.integers(0, 9)))
        for i in range(size):
            n += 1; counter += int(rng.integers(1, 4))
            people = [c for c in cast if rng.random() < 0.7] if rng.random() < 0.8 else []
            when = day + timedelta(minutes=int(rng.integers(1, 6)) * i)
            if kind <= 2:   add(f"IMG_{counter}.jpg", when, "exif", people, base)                       # camera, dated
            elif kind == 3: add(f"IMG-{when:%Y%m%d}-WA{counter % 10000:04}.jpg", when.replace(hour=0, minute=0), "name", people, base)
            elif kind == 4: add(f"{10000000 + counter}.jpg", datetime(2026, 1, 1), "file", people, base)  # no date, a counter
            elif kind == 5: add(f"Snapchat-{int(rng.integers(1e9))}.jpg", datetime(2026, 1, 1), "file", people, base)
            elif kind == 6: add(f"VID_{counter}.mp4" if i % 4 == 0 else f"IMG_{counter}.jpg", when, "video" if i % 4 == 0 else "exif", people, base, "video" if i % 4 == 0 else "image")
            else:           add(f"Screenshot_{counter}.png" if i % 5 == 0 else f"IMG_{counter}.jpg", when, "exif", people if i % 5 else [], base, shot=i % 5 == 0)
        if rng.random() < 0.25:  # a late copy of one of them, with no date: the same picture
            src = assets[-1 - int(rng.integers(0, size))]
            if src.kind == "image" and LOOK.get(src.primary.path) is not None:
                p = Path("X:/fake") / f"copy_{n}.jpg"; mf = MediaFile(p, "image", datetime(2026, 2, 1), "file"); assets.append(Asset(p.stem, mf, [mf]))
                fd[p] = fd[src.primary.path]; LOOK[p] = unit(LOOK[src.primary.path] + np.sqrt(0.02 / D) * rng.normal(size=D))
    if shuffled:
        order = rng.permutation(len(assets)); assets = [assets[i] for i in order]
    return assets, fd, LOOK

def run(n_shots, seed, shuffled):
    assets, fd, LOOK = make(n_shots, seed, shuffled)
    def look(path, cache):
        if path not in cache: cache[path] = LOOK.get(path)
        return cache[path]
    smart._look = look
    base = Options(smart_events=True, name_places=False)
    out = {}
    t = time.perf_counter(); ev = find_events(assets, base, fd); took = time.perf_counter() - t
    keys = [e.key for e in ev]
    cases = {"plain": base, "two turned down": replace(base, rejected_events=frozenset(keys[1:3])),
             "short outings": replace(base, event_min=8, event_span=10), "people off": replace(base, split_people=False)}
    for name, opts in cases.items():
        ev = find_events(assets, opts, fd)
        items = build_plan(assets, fd, opts, None, ev)
        out[name] = {"events": [[e.key, e.folder, e.accepted, e.reliable, sorted(a.primary.path.name for a in e.assets)] for e in ev],
                     "items": sorted([it.asset.primary.path.name, it.folder, it.people] for it in items)}
    return out, took, len(assets)


# what the code gave before the change, on the same made-up shots (a digest of every outing and every folder)
BEFORE = {(1, 'plain'): '300b2251361a', (1, 'two turned down'): '57cbbe8fa1ca', (1, 'short outings'): '5a208c3e32b5', (1, 'people off'): 'd2211ea6d293', (2, 'plain'): '940f313fec98', (2, 'two turned down'): '1edf2eeeda67', (2, 'short outings'): '06a9186cfb08', (2, 'people off'): 'f1a6ac51047a', (3, 'plain'): '768758991607', (3, 'two turned down'): '8feb41f644d9', (3, 'short outings'): 'e467fb7bde0b', (3, 'people off'): 'feaddcf91056'}
for (seed, shuffled) in ((1, False), (2, True), (3, False)):
    out, took, count = run(1500, seed, shuffled)
    for name, val in out.items():
        digest = hashlib.sha1(json.dumps(val, sort_keys=True).encode()).hexdigest()[:12]
        check(f"seed {seed}{' shuffled' if shuffled else ''}, {name}: as before", digest == BEFORE[(seed, name)], f"({len(val['events'])} outings)")
    check(f"seed {seed}: smart outings were found at all", any(e[0].startswith("smart:") for e in out["plain"]["events"]))

# it says how far it is, and a watch that raises stops it
assets, fd, LOOK = make(600, 4, False)
def look(path, cache):
    if path not in cache: cache[path] = LOOK.get(path)
    return cache[path]
smart._look = look
opts = Options(smart_events=True, name_places=False)
seen = []
ev = find_events(assets, opts, fd, Memo(), lambda stage, done, total: seen.append((stage, done, total)))
build_plan(assets, fd, opts, None, ev, Memo(), lambda stage, done, total: seen.append((stage, done, total)))
check("progress was reported for reading, gathering and counting", {s for s, _d, _t in seen} == {"looks", "outings", "counts"}, sorted({s for s, _d, _t in seen}))
check("progress never passes its total", all(0 <= d <= t for _s, d, t in seen))
calls = []
def stopper(stage, done, total):
    calls.append(stage)
    if len(calls) == 3: raise smart.Stopped
memo = Memo()
try: find_events(assets, opts, fd, memo, stopper); stopped = False
except smart.Stopped: stopped = True
check("a watch that raises stops the work at once", stopped and len(calls) == 3)
check("a stopped run keeps no half-made outings", memo.rules is None and memo.events == [])
again = find_events(assets, opts, fd, memo)
check("the next run after a stop gives the same outings", [(e.key, len(e.assets)) for e in again] == [(e.key, len(e.assets)) for e in ev])
# the table of looks
from organizer.looks import Looks, LOOK_SIZE
t = Looks(); v = np.zeros(LOOK_SIZE, np.float32); v[0] = 1
t["a"] = v; t["b"] = None; t["c"] = np.zeros(5, np.float32)
check("the table: a look comes back, an unreadable or odd one is nothing", t["a"] is not None and t["b"] is None and t["c"] is None and len(t) == 3 and "a" in t and "z" not in t)
check("the table: rows as a matrix, zeros where there is no look", t.take(np.array([t.row("a"), t.row("b"), t.row("z")])).sum(axis=1).tolist() == [1.0, 0.0, 0.0])
check("the table keeps half-size numbers", t.table.dtype == np.float16)
sys.exit(1 if wrong else 0)

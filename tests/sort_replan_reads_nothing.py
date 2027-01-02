"""Made-up shots only: a drag, a merge or a name re-plans without looking at any picture again,
and gives the same plan as one built from nothing."""
import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import replace
import numpy as np
from organizer import smart, plan
from organizer.plan import IN_EVENT, Memo, Options, build_plan, find_events
from organizer.scan import Asset, MediaFile
wrong = []
def check(what, ok, more=""):
    print(what + ":", ok, more)
    if not ok: wrong.append(what)
rng = np.random.default_rng(3)
def unit(v): return (v / np.linalg.norm(v)).astype(np.float32)
P = [unit(rng.normal(size=128)) for _ in range(3)]
LOOK = {}  # each made-up shot's look: the shots of one outing look alike
opened = []
def look(path, cache):
    if path not in cache: opened.append(path); cache[path] = LOOK.get(path)
    return cache[path]
smart._look = look
assets, fd = [], {}
def add(name, when, source, who, base):
    p = Path("X:/fake") / name; mf = MediaFile(p, "image", when, source); assets.append(Asset(p.stem, mf, [mf]))
    fd[p] = [[0.3, 0.95, unit(P[w] + 0.03 * rng.normal(size=128)).tolist()] for w in who]
    LOOK[p] = unit(base + 0.05 * rng.normal(size=smart.LOOK_SIZE))
bases = [unit(rng.normal(size=smart.LOOK_SIZE)) for _ in range(5)]
for day in range(3):  # three timed outings of 20 shots
    for i in range(20): add(f"IMG_{day}_{i:02}.jpg", datetime(2024, 5, 1 + 4 * day, 10) + timedelta(minutes=4 * i), "exif", [day] if i % 3 else [], bases[day])
for i in range(12): add(f"WA_{i:02}.jpg", datetime(2026, 1, 1), "file", [0, 1], bases[3])  # no date: only the second look finds them
for i in range(9): add(f"odd_{i}.jpg", datetime(2026, 1, 1), "file", [], unit(rng.normal(size=smart.LOOK_SIZE)))
base = Options(smart_events=True, name_places=False)
def folders(items): return sorted((str(it.asset.primary.path), it.folder, it.people, tuple(n for _p, n in it.moves)) for it in items)
def both(opts, memo, shots=None):
    """(plan with the memo, plan from nothing, pictures the memo run looked at)"""
    shots = assets if shots is None else shots
    opened.clear(); ev = find_events(shots, opts, fd, memo); items = build_plan(shots, fd, opts, None, ev, memo); n = len(opened)
    fresh = build_plan(shots, fd, opts)
    return ev, folders(items), folders(fresh), n
memo = Memo()
ev, got, fresh, n = both(base, memo)
keys = [e.key for e in ev]
check("first plan: outings found, also the undated one", len(ev) >= 4 and any(not e.reliable for e in ev), [e.folder for e in ev])
check("first plan looked at the pictures", n > 0, n)
check("first plan is the plan built from nothing", got == fresh)
some = [a.primary.path for a in assets[:4]]
steps = [
    ("a drag into an outing", replace(base, placed={p: IN_EVENT + keys[1] for p in some})),
    ("a drag into a plain folder", replace(base, placed={p: "2024/9 - Other" for p in some})),
    ("a merge of two outings", replace(base, merged_events={keys[1]: keys[0]})),
    ("an outing made from selected photos", replace(base, placed={p: IN_EVENT + plan.MADE + "mine" for p in some})),
    ("a made outing merged into a found one", replace(base, placed={p: IN_EVENT + plan.MADE + "mine" for p in some}, merged_events={plan.MADE + "mine": keys[1]})),
    ("a name", replace(base, event_names={keys[0]: "Alex trip"})),
    ("a drag, a merge and a name together", replace(base, placed={some[0]: IN_EVENT + keys[2]}, merged_events={keys[1]: keys[0]}, event_names={keys[0]: "Sea"})),
    ("all of them taken back", base),
    ("named people (their faces are numbers)", replace(base, named_people=[("Mona", P[0])])),
]
for what, opts in steps:
    ev2, got, fresh, n = both(opts, memo)
    check(what + ": no picture looked at", n == 0, n)
    check(what + ": same plan as from nothing", got == fresh)
moved = dict((p, f) for p, f, *_ in both(steps[1][1], memo)[1])
check("a dragged photo is in the folder it was dragged to", all(moved[str(p)] == "2024/9 - Other" for p in some))
merged = both(steps[2][1], memo)[0]
check("the merge made one outing of two", len(merged) == len(ev) - 1 and max(e.parts for e in merged) == 2)
check("the kept outings were not changed by a re-plan", [len(e.assets) for e in both(base, memo)[0]] == [len(e.assets) for e in ev])
# a rule that changes which outings there are is worked out again, and still right
for what, opts in (("an outing turned down", replace(base, rejected_events=frozenset({keys[0]}))),
                   ("a longer least length", replace(base, event_min=25)),
                   ("the second look turned off", replace(base, smart_events=False))):
    ev2, got, fresh, n = both(opts, memo)
    check(what + ": same plan as from nothing", got == fresh)
check("a rule changed: the outings were found again", memo.rules == plan._rules(replace(base, smart_events=False)))
ev2, got, fresh, n = both(base, memo)
check("back to the first rules: same plan as from nothing, from the looks kept", got == fresh and n == 0, n)
# a photo deleted: nothing kept for the longer list is used
fewer = [a for a in assets if a.primary.path != some[0]]
ev2, got, fresh, n = both(base, memo, fewer)
check("one shot deleted: same plan as from nothing, and it is not in it", got == fresh and str(some[0]) not in {p for p, *_ in got})
# big folders do not keep every look in memory
for i in range(plan.KEEP_LOOKS): memo.looks[Path(f"X:/more/{i}")] = None
memo.trim()
check("past the limit the looks are let go", len(memo.looks) == 0)
ev2, got, fresh, n = both(replace(base, event_names={keys[0]: "After"}), memo, fewer)
check("and a name still looks at no picture", n == 0 and got == fresh, n)
sys.exit(1 if wrong else 0)

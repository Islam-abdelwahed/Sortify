"""Second look at the shots the time rules did not call an outing.

Used when Options.smart_events is on. Photos of the same people that look
like one outing are gathered even when the capture date is missing, and a
leftover that clearly belongs to an outing already found joins it.

"Look" is a tiny colour-neutral copy of the photo; two looks are compared by
their dot product. All looks of a set of shots are kept as one matrix, so a
shot is compared with thousands of others in one product.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from .faces import count_people, counted_rows, thumb_path
from .looks import LOOK_SIDE, LOOK_SIZE, Looks
from .plan import RELIABLE_DATES, Event, Options, logical_day
from .scan import Asset, name_date, name_sequence, natural_name

SAME_LOOK = 0.86  # near-duplicate or the same burst, after the colour cast is removed
JOIN_LOOK = 0.36  # a nearby shot of the same outing; used together with the people in it
UNDATED_LOOK = 0.68  # two shots need this when one has no capture date: same person on another day is common
SAME_PICTURE = 0.90  # an undated shot joins a dated outing only when it is essentially the same picture
SMART_MIN = 6  # a clear run of similar people photos, even if shorter than a timed outing
PERSON_LINK = 0.50  # stricter than a maybe-match, so unlike faces do not chain into one person
CORE_SHOTS = 24  # shots of an outing a leftover is compared with
NEAR_NAMES = 40  # file counters this close were shot one after the other
BLOCK = 1024  # photos compared with the others in one go
CHUNK = 2048  # photos they are compared with at a time: what is in memory at once is BLOCK x CHUNK scores


class Stopped(Exception):
    """The user stopped the work: raised by the *watch* a caller passes in."""


def _tick(watch, stage: str, done: int, total: int) -> None:
    """Say how far the work is. *watch(stage, done, total)* may raise Stopped to end it."""
    if watch is not None:
        watch(stage, done, total)


def refine_events(assets: list[Asset], opts: Options, faces: dict, events: list[Event],
                  looks: Looks | None = None, watch=None) -> list[Event]:
    """Add missed outings, and pull matching leftovers into outings already found.
    *looks*: looks read earlier; the ones read here are added to it.
    *watch*: see _tick."""
    if not opts.use_events or not opts.smart_events:
        return events
    people = _people_ids(faces)
    looks = Looks() if looks is None else looks
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    pool = [a for a in assets if _eligible(a, opts) and id(a) not in claimed]
    pool_rows = _rows(pool, looks, watch)

    live = [e for e in events if e.accepted and e.assets]
    # Compare with the shots that have a real date. A leftover that already
    # slipped in must not pull the next unrelated photo after it.
    cores = [([a for a in e.assets if _dated(a)] or list(e.assets))[:CORE_SHOTS] for e in live]
    # a photo with nobody in it never joins an outing this way, so its look is not compared
    able = [i for i, a in enumerate(pool) if not (a.kind == "image" and not _has_people(a, faces))]
    best, same = _against_cores(pool_rows[able], cores, looks, watch)
    for n, (event, core) in enumerate(zip(live, cores)):
        core_people = set().union(*(_ids(a, people) for a in core))
        joined = [pool[i] for k, i in enumerate(able)
                  if id(pool[i]) not in claimed
                  and _fits_event(pool[i], event, core, float(best[k, n]), int(same[k, n]), core_people, people, faces, opts)]
        if joined:
            event.assets = _keep_matching_undated(event.assets + joined, looks)
            claimed.update(id(a) for a in event.assets)
            event.assets.sort(key=_shot_order)

    keep = [i for i, a in enumerate(pool) if id(a) not in claimed]
    pool, pool_rows = [pool[i] for i in keep], pool_rows[keep]
    for group in _clusters(pool, pool_rows, looks, people, watch):
        group.sort(key=_shot_order)
        chosen = _keep_matching_undated(_outing_shots(group, people, looks), looks)
        if not chosen:
            continue
        start = next((a.taken for a in chosen if a.taken), None)
        dated = [a for a in chosen if _dated(a)]
        # an undated group has no day; plan.find_events then names its folder instead of dating it
        day = (logical_day(dated[0], opts) or dated[0].taken.date()) if dated else date.today()
        key = _free_key("smart:" + (start.isoformat(timespec="seconds") if start else chosen[0].primary.path.name), events)
        events.append(Event(key, day, chosen, key not in opts.rejected_events))
    events = _gather_name_days(assets, opts, faces, events)
    events = _gather_numbered_runs(assets, opts, faces, people, events)
    events.sort(key=lambda e: _shot_order(e.assets[0]))
    return events


def people_counts(assets: list[Asset], faces: dict, looks: Looks | None = None, watch=None) -> dict[Path, int]:
    """People in each photo. A shot whose face was missed borrows the count
    of photos that look like it, so it does not fall into Other.
    *looks*, *watch*: as in refine_events."""
    counts = {a.primary.path: count_people((faces or {}).get(a.primary.path)) for a in assets}
    looks = Looks() if looks is None else looks
    known = [a for a in assets if a.kind == "image" and counts[a.primary.path] > 0]
    if len(known) < 2:
        return counts
    known_rows = _rows(known, looks, watch)
    known_counts = np.array([counts[a.primary.path] for a in known])
    values = np.unique(known_counts)
    todo = [a for a in assets
            if counts[a.primary.path] <= 0 and a.kind == "image" and not a.primary.is_screenshot]
    todo_rows = _rows(todo, looks, watch)
    seen = todo_rows >= 0  # an unreadable picture looks like nothing
    todo, todo_rows = [a for a, ok in zip(todo, seen) if ok], todo_rows[seen]
    never = len(known) + 1
    for start in range(0, len(todo), BLOCK):
        _tick(watch, "counts", start, len(todo))
        block = looks.take(todo_rows[start:start + BLOCK])
        # for every count of people: how many look-alikes have it, and where the first of them is
        hits = np.zeros((len(block), len(values)), np.int64)
        first = np.full((len(block), len(values)), never, np.int64)
        for c0 in range(0, len(known), CHUNK):
            alike = block @ looks.take(known_rows[c0:c0 + CHUNK]).T >= JOIN_LOOK
            chunk_counts = known_counts[c0:c0 + CHUNK]
            for v, value in enumerate(values):
                cols = np.nonzero(chunk_counts == value)[0]
                if not len(cols):
                    continue
                these = alike[:, cols]
                n = these.sum(axis=1)
                hits[:, v] += n
                first[:, v] = np.minimum(first[:, v], np.where(n > 0, c0 + cols[these.argmax(axis=1)], never))
        for r in np.nonzero(hits.sum(axis=1) >= 2)[0]:
            most = hits[r].max()
            tied = np.nonzero(hits[r] == most)[0]  # the count met first wins a tie, as Counter does
            counts[todo[start + int(r)].primary.path] = int(values[tied[first[r, tied].argmin()]])
    return counts


# ------------------------------------------------------------------ pieces

def _dated(asset: Asset) -> bool:
    return asset.primary.date_source in RELIABLE_DATES and asset.taken is not None


def _eligible(asset: Asset, opts: Options) -> bool:
    return (asset.kind in ("image", "video") and not asset.primary.is_screenshot
            and asset.primary.path not in opts.already_there)


def _has_people(asset: Asset, faces: dict) -> bool:
    return count_people((faces or {}).get(asset.primary.path)) > 0


def _free_key(key: str, events: list[Event]) -> str:
    """Two undated groups can start with the same file name; keep the key unique."""
    return key + ":" + str(len(events)) if any(e.key == key for e in events) else key


def _shot_order(asset: Asset):
    """Real dates first, then names in numeric order. A backup file time is not used."""
    return (0, asset.taken, natural_name(asset.primary.path.name)) if _dated(asset) \
        else (1, datetime.max, natural_name(asset.primary.path.name))


@lru_cache(maxsize=200_000)  # asked for every pair of look-alikes, and a name never changes
def _counter(path: Path) -> tuple[str, int] | None:
    """A camera or chat counter. A timestamp written as the whole name is not a counter."""
    if path.stem.isdigit() and name_date(path) is not None:
        return None
    return name_sequence(path)


def _near_names(a: Asset, b: Asset) -> bool:
    left, right = _counter(a.primary.path), _counter(b.primary.path)
    return bool(left and right and left[0] == right[0] and abs(left[1] - right[1]) <= NEAR_NAMES)


def _dates_conflict(a: Asset, b: Asset) -> bool:
    """Two real capture dates more than a day apart are not the same outing."""
    return _dated(a) and _dated(b) and abs((a.taken.date() - b.taken.date()).days) > 1


def _same_name_day(a: Asset, b: Asset) -> bool:
    return (a.primary.date_source == "name" and b.primary.date_source == "name"
            and bool(a.taken and b.taken) and a.taken.date() == b.taken.date())


def _people_ids(faces: dict) -> dict[Path, set[int]]:
    """Cluster face prints against each group's centre, then say who is in each photo.

    A chain of weak maybes must not collapse different people into one id.
    """
    prints: list[tuple[Path, np.ndarray]] = []
    for path, rows in (faces or {}).items():
        for row in counted_rows(rows):
            if len(row) > 2:
                vec = np.asarray(row[2], dtype=np.float32)
                prints.append((Path(path), vec / (float(np.linalg.norm(vec)) or 1.0)))
    sums: list[np.ndarray] = []
    out: dict[Path, set[int]] = {}
    for path, vec in prints:
        best_i, best_s = -1, -1.0
        if sums:
            centres = np.stack(sums)
            centres /= np.linalg.norm(centres, axis=1, keepdims=True).clip(min=1e-9)
            scores = centres @ vec
            best_i = int(scores.argmax())
            best_s = float(scores[best_i])
        if best_s >= PERSON_LINK:
            sums[best_i] = sums[best_i] + vec
        else:
            sums.append(vec.copy())
            best_i = len(sums) - 1
        out.setdefault(path, set()).add(best_i)
    return out


def _ids(asset: Asset, people: dict) -> set[int]:
    return people.get(asset.primary.path, set())


def _look(path: Path, cache: dict) -> np.ndarray | None:
    if path in cache:
        return cache[path]
    vec = None
    thumb = thumb_path(path)
    try:
        with Image.open(thumb if thumb.exists() else path) as im:
            arr = np.asarray(im.convert("RGB").resize((LOOK_SIDE, LOOK_SIDE)), dtype=np.float32)
        # remove the overall colour so two portraits are not alike just because both are photos of people
        arr = (arr - arr.mean(axis=(0, 1), keepdims=True)).reshape(-1)
        vec = arr / (float(np.linalg.norm(arr)) or 1.0)
    except Exception:  # an unreadable picture simply looks like nothing
        vec = None
    cache[path] = vec
    return cache[path]  # as the table keeps it, so a look is the same the first time and later


def _rows(assets: list[Asset], looks: Looks, watch=None) -> np.ndarray:
    """Where each asset's look is in the table, reading the ones not read yet. -1 for a video
    (its thumbnail is one frame, and it matched unrelated photos) and for an unreadable picture."""
    new = sum(1 for a in assets if a.kind == "image" and a.primary.path not in looks)
    looks.reserve(new)
    out = np.full(len(assets), -1, np.int64)
    read = 0
    for i, asset in enumerate(assets):
        if asset.kind != "image":
            continue
        path = asset.primary.path
        if path not in looks:
            if read % 50 == 0:
                _tick(watch, "looks", read, new)
            read += 1
            _look(path, looks)
        out[i] = looks.row(path)
    return out


def _matrix(assets: list[Asset], looks: Looks) -> np.ndarray:
    """One row per asset; a row of zeros where _rows says there is no look."""
    return looks.take(_rows(assets, looks))


def _against_cores(rows: np.ndarray, cores: list[list[Asset]], looks: Looks, watch=None):
    """For every look in *rows* and every outing's core shots: the best match with one of them,
    and how many of them are the same picture. Two tables, rows x outings."""
    best = np.zeros((len(rows), len(cores)), np.float32)
    same = np.zeros((len(rows), len(cores)), np.uint8)
    if not len(rows) or not cores:
        return best, same
    core_rows = [_rows(core, looks) for core in cores]
    e0 = 0
    while e0 < len(cores):  # as many outings at a time as fit in one chunk of core shots
        e1, size = e0, 0
        while e1 < len(cores) and (e1 == e0 or size + len(core_rows[e1]) <= CHUNK):
            size += len(core_rows[e1])
            e1 += 1
        _tick(watch, "outings", e0, len(cores))
        these = looks.take(np.concatenate(core_rows[e0:e1]))
        starts = np.cumsum([0] + [len(r) for r in core_rows[e0:e1 - 1]])
        for r0 in range(0, len(rows), CHUNK):
            scores = looks.take(rows[r0:r0 + CHUNK]) @ these.T
            best[r0:r0 + CHUNK, e0:e1] = np.maximum.reduceat(scores, starts, axis=1)
            same[r0:r0 + CHUNK, e0:e1] = np.add.reduceat((scores >= SAME_LOOK).astype(np.uint8), starts, axis=1)
        e0 = e1
    return best, same


def _similar(a: Asset, b: Asset, looks: dict) -> float:
    if a.kind != "image" or b.kind != "image":
        return 0.0
    va, vb = _look(a.primary.path, looks), _look(b.primary.path, looks)
    if va is None or vb is None or va.shape != vb.shape:
        return 0.0
    return float(va @ vb)


def _fits_event(asset: Asset, event: Event, core: list[Asset], look: float, same: int, core_people: set[int],
                people: dict, faces: dict, opts: Options) -> bool:
    """Does this leftover belong to an outing already found? *look*: its best match with a core
    shot; *same*: how many core shots are the same picture as it."""
    if asset.kind == "image" and not _has_people(asset, faces):
        return False
    if not _dated(asset):
        # A file time is not a capture time, so a missing date does not keep a shot out. But the
        # same person on another day is common: without a date it must be the same picture, or
        # show someone of the outing and carry a file number next to one of its shots.
        return look >= SAME_PICTURE or bool(
            _ids(asset, people) & core_people and any(_near_names(asset, other) for other in core))
    day = logical_day(asset, opts)
    if day and event.day and any(_dated(a) for a in event.assets) and abs((day - event.day).days) > 1:
        return False
    if _ids(asset, people) & core_people and look >= JOIN_LOOK:
        return True
    if look >= SAME_LOOK:
        return same >= 2 or any(_near_names(asset, other) for other in core)
    return False


def _alike_pairs(ords: np.ndarray, rows: np.ndarray, looks: Looks, watch=None):
    """Every pair (i, j, look) with i < j whose looks match by JOIN_LOOK or more and whose real
    dates are not more than a day apart, in the order of i and then j.

    A dated photo is only compared with the undated ones and with the ones dated near it, so a
    folder of camera photos costs what its days hold and not the square of its size."""
    n = len(rows)
    every = np.arange(n)
    for a0 in range(0, n - 1, BLOCK):
        _tick(watch, "outings", a0, n)
        b0 = min(a0 + BLOCK, n)
        block_ords = ords[a0:b0]
        after = every[a0 + 1:]
        near = after
        if (block_ords >= 0).any():
            low, high = block_ords[block_ords >= 0].min() - 1, block_ords[block_ords >= 0].max() + 1
            near = after[(ords[a0 + 1:] < 0) | ((ords[a0 + 1:] >= low) & (ords[a0 + 1:] <= high))]
        found = []
        for mine, cols in ((np.nonzero(block_ords >= 0)[0], near), (np.nonzero(block_ords < 0)[0], after)):
            if not len(mine) or not len(cols):
                continue
            block = looks.take(rows[a0 + mine])
            own = (a0 + mine)[:, None]
            own_ords = block_ords[mine][:, None]
            for c0 in range(0, len(cols), CHUNK):
                there = cols[c0:c0 + CHUNK]
                scores = block @ looks.take(rows[there]).T
                their_ords = ords[there][None, :]
                ok = (scores >= JOIN_LOOK) & (there[None, :] > own)
                ok &= (own_ords < 0) | (their_ords < 0) | (np.abs(their_ords - own_ords) <= 1)
                r, c = np.nonzero(ok)
                if len(r):
                    found.append((a0 + mine[r], there[c], scores[r, c]))
        if not found:
            continue
        i = np.concatenate([f[0] for f in found])
        j = np.concatenate([f[1] for f in found])
        look = np.concatenate([f[2] for f in found])
        order = np.lexsort((j, i))
        yield from zip(i[order].tolist(), j[order].tolist(), look[order].tolist())


def _clusters(pool: list[Asset], pool_rows: np.ndarray, looks: Looks, people: dict, watch=None) -> list[list[Asset]]:
    """Group leftovers by shared people or a matching look. Dates are not required."""
    parent = list(range(len(pool)))
    days = [({a.taken.date()} if _dated(a) else set()) for a in pool]
    ords = np.array([a.taken.date().toordinal() if _dated(a) else -1 for a in pool], np.int64)

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ra, rb = root(i), root(j)
        if ra == rb:
            return
        if days[ra] and days[rb] and any(abs((x - y).days) > 1 for x in days[ra] for y in days[rb]):
            return
        parent[rb] = ra
        days[ra] = days[ra] | days[rb]

    # every rule below needs at least JOIN_LOOK, so only those pairs are looked at
    for i, j, look in _alike_pairs(ords, pool_rows, looks, watch):
        asset, other = pool[i], pool[j]
        shared = _ids(asset, people) & _ids(other, people)
        need = JOIN_LOOK if _dated_source(asset) and _dated_source(other) else UNDATED_LOOK
        if (shared and look >= need) or look >= SAME_LOOK or (_near_names(asset, other) and look >= need) \
                or (shared and _same_name_day(asset, other)):
            union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(len(pool)):
        groups.setdefault(root(i), []).append(i)
    big = [g for g in groups.values() if len(g) >= SMART_MIN]
    small = [g for g in groups.values() if len(g) < SMART_MIN]
    if not big:
        return [[pool[i] for i in g] for g in small]

    # A turned-away shot may sit just under the cluster threshold. Attach it
    # when it looks like several photos already in one group. Each one that is attached counts
    # for the ones after it, so they are taken in order, a block at a time.
    queue = [(n, i) for n, group in enumerate(small) for i in group]
    remain: list[list[int]] = [[] for _ in small]
    for q0 in range(0, len(queue), BLOCK):
        _tick(watch, "outings", q0, len(queue))
        mine = np.array([i for _n, i in queue[q0:q0 + BLOCK]])
        need = np.array([JOIN_LOOK if _dated_source(pool[i]) else UNDATED_LOOK for i in mine], np.float32)[:, None]
        block = looks.take(pool_rows[mine])
        members = np.array([k for g in big for k in g])  # as the groups are when this block starts
        label = np.repeat(np.arange(len(big)), [len(g) for g in big])
        hits = np.zeros((len(mine), len(big)), np.int64)
        for c0 in range(0, len(members), CHUNK):
            alike = block @ looks.take(pool_rows[members[c0:c0 + CHUNK]]).T >= need
            np.add.at(hits.T, label[c0:c0 + CHUNK], alike.T)
        among = block @ block.T >= need  # and the ones of this block attached before it
        joined: list[tuple[int, int]] = []  # (place in the block, the group it joined)
        for r, i in enumerate(mine.tolist()):
            row = hits[r].copy()
            for r2, g2 in joined:
                row[g2] += bool(among[r, r2])
            best = int(np.argmax(row))
            if row[best] >= 2 and not any(_dates_conflict(pool[i], pool[k]) for k in big[best]):
                big[best].append(i)
                joined.append((r, best))
            else:
                remain[queue[q0 + r][0]].append(i)
    return [[pool[i] for i in g] for g in big + [g for g in remain if g]]


def _dated_source(asset: Asset) -> bool:
    return asset.primary.date_source in RELIABLE_DATES


def _keep_matching_undated(chosen: list[Asset], looks: dict) -> list[Asset]:
    """In a group that has dated shots, an undated one stays only when it is the same picture as one of them."""
    dated = [a for a in chosen if _dated_source(a)]
    if not dated or len(dated) == len(chosen):
        return chosen
    stills = [a for a in dated if a.kind == "image"]
    if len(stills) < 2:
        return dated
    still_looks = _matrix(stills, looks)
    kept = list(dated)
    for asset in chosen:
        if not _dated_source(asset) and asset.kind == "image":
            vec = _look(asset.primary.path, looks)
            if vec is not None and float((still_looks @ vec).max()) >= SAME_PICTURE:
                kept.append(asset)
    return kept


def _outing_shots(group: list[Asset], people: dict, looks: dict) -> list[Asset]:
    """The shots of a group that hold together as one outing, or [] when it is not one."""
    if len(group) < SMART_MIN:
        return []
    m = _matrix(group, looks)
    sims = m @ m.T
    np.fill_diagonal(sims, 0.0)
    ids = [_ids(a, people) for a in group]
    kept_i = [i for i in range(len(group))
              if any(ids[i] & ids[j] for j in range(len(group)) if j != i) or int((sims[i] >= JOIN_LOOK).sum()) >= 2]
    if len(kept_i) < SMART_MIN:
        return []
    pairs = looks_ok = 0
    for n, i in enumerate(kept_i):  # neighbours in shooting order
        for j in kept_i[n + 1:n + 8]:
            pairs += 1
            looks_ok += sims[i, j] >= JOIN_LOOK
    alike = looks_ok / pairs if pairs else 1.0
    if alike < 0.45:
        return []
    kept = [group[i] for i in kept_i]
    who = set().union(*(ids[i] for i in kept_i))
    with_people = sum(1 for i in kept_i if ids[i])
    # the same people together, or a run of photos that clearly look like one outing
    if (len(who) >= 2 and with_people >= 3) \
            or (len(who) >= 1 and with_people >= max(3, len(kept) // 2) and alike >= 0.6) \
            or (with_people == 0 and alike >= 0.7):
        return kept
    return []


def _gather_numbered_runs(assets: list[Asset], opts: Options, faces: dict, people: dict,
                          events: list[Event]) -> list[Event]:
    """Photos with no capture date are one outing when their file numbers run together and they
    show the same people. A chat download named 1000024943.jpg has nothing else to go by.

    Numbers alone are not enough (two chats can reuse close numbers), and neither is the same
    person (they are in photos of other days too). An app's media id is not a number: _counter
    leaves those out.
    """
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    by_prefix: dict[str, list[tuple[int, Asset]]] = defaultdict(list)
    for asset in assets:
        if id(asset) in claimed or asset.kind != "image" or not _eligible(asset, opts) or _dated_source(asset) \
                or not _ids(asset, people):
            continue
        counter = _counter(asset.primary.path)
        if counter:
            by_prefix[counter[0]].append((counter[1], asset))

    # First into an undated outing that is already there.
    for event in events:
        if not event.accepted or any(_dated(a) for a in event.assets):
            continue
        members = list(event.assets)
        for run in by_prefix.values():
            for _number, asset in run:
                if id(asset) not in claimed and any(
                        _near_names(asset, other) and _ids(asset, people) & _ids(other, people) for other in members):
                    event.assets.append(asset)
                    claimed.add(id(asset))
        event.assets.sort(key=_shot_order)

    # Then runs of their own. Sorted by number, a shot is only compared with the few after it.
    for run in by_prefix.values():
        run = sorted(((n, a) for n, a in run if id(a) not in claimed), key=lambda pair: pair[0])
        parent = list(range(len(run)))

        def root(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i, (number, asset) in enumerate(run):
            for j in range(i + 1, len(run)):
                if run[j][0] - number > NEAR_NAMES:
                    break
                if _ids(asset, people) & _ids(run[j][1], people):
                    parent[root(j)] = root(i)
        groups: dict[int, list[Asset]] = defaultdict(list)
        for i, (_number, asset) in enumerate(run):
            groups[root(i)].append(asset)
        for group in groups.values():
            if len(group) >= SMART_MIN:
                group.sort(key=_shot_order)
                key = _free_key("smart:" + group[0].primary.path.name, events)
                # no shot has a date, so plan.find_events names the folder instead of dating it
                events.append(Event(key, date.today(), group, key not in opts.rejected_events))
    return events


def _gather_name_days(assets: list[Asset], opts: Options, faces: dict, events: list[Event]) -> list[Event]:
    """A date written in the file name is a real day. Photos of people from
    that day belong together as one outing. Photos with nobody in them stay out."""
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    by_day: dict[date, list[Asset]] = defaultdict(list)
    for asset in assets:
        if _eligible(asset, opts) and asset.primary.date_source == "name" and asset.taken and _has_people(asset, faces):
            by_day[asset.taken.date()].append(asset)
    for day, shots in by_day.items():
        leftovers = [a for a in shots if id(a) not in claimed]
        if len(shots) < SMART_MIN or not leftovers:
            continue
        target, best = None, 0
        for event in events:
            same = sum(1 for a in event.assets if a.primary.date_source == "name" and a.taken and a.taken.date() == day) \
                if event.accepted else 0
            if same > best:
                target, best = event, same
        if target is not None:
            target.assets.extend(leftovers)
            target.assets.sort(key=_shot_order)
        else:
            key = _free_key("name:" + day.isoformat(), events)
            events.append(Event(key, day, sorted(leftovers, key=_shot_order), key not in opts.rejected_events))
        claimed.update(id(a) for a in leftovers)
    return events

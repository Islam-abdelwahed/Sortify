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
from pathlib import Path

import numpy as np
from PIL import Image

from .faces import count_people, counted_rows, thumb_path
from .plan import RELIABLE_DATES, Event, Options, logical_day
from .scan import Asset, name_date, name_sequence, natural_name

LOOK_SIDE = 48
LOOK_SIZE = LOOK_SIDE * LOOK_SIDE * 3
SAME_LOOK = 0.86  # near-duplicate or the same burst, after the colour cast is removed
JOIN_LOOK = 0.36  # a nearby shot of the same outing; used together with the people in it
UNDATED_LOOK = 0.68  # two shots need this when one has no capture date: same person on another day is common
SAME_PICTURE = 0.90  # an undated shot joins a dated outing only when it is essentially the same picture
SMART_MIN = 6  # a clear run of similar people photos, even if shorter than a timed outing
PERSON_LINK = 0.50  # stricter than a maybe-match, so unlike faces do not chain into one person
CORE_SHOTS = 24  # shots of an outing a leftover is compared with
NEAR_NAMES = 40  # file counters this close were shot one after the other


def refine_events(assets: list[Asset], opts: Options, faces: dict, events: list[Event],
                  looks: dict | None = None) -> list[Event]:
    """Add missed outings, and pull matching leftovers into outings already found.
    *looks*: looks read earlier (path -> look); the ones read here are added to it."""
    if not opts.use_events or not opts.smart_events:
        return events
    people = _people_ids(faces)
    looks = {} if looks is None else looks
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    pool = [a for a in assets if _eligible(a, opts) and id(a) not in claimed]
    pool_looks = _matrix(pool, looks)

    for event in events:
        if not event.accepted or not event.assets:
            continue
        # Compare with the shots that have a real date. A leftover that already
        # slipped in must not pull the next unrelated photo after it.
        core = ([a for a in event.assets if _dated(a)] or list(event.assets))[:CORE_SHOTS]
        scores = pool_looks @ _matrix(core, looks).T if pool else np.zeros((0, len(core)), np.float32)
        core_people = set().union(*(_ids(a, people) for a in core))
        joined = [a for i, a in enumerate(pool)
                  if id(a) not in claimed and _fits_event(a, event, core, scores[i], core_people, people, faces, opts)]
        if joined:
            event.assets = _keep_matching_undated(event.assets + joined, looks)
            claimed.update(id(a) for a in event.assets)
            event.assets.sort(key=_shot_order)

    keep = [i for i, a in enumerate(pool) if id(a) not in claimed]
    pool, pool_looks = [pool[i] for i in keep], pool_looks[keep]
    for group in _clusters(pool, pool_looks, people):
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


def people_counts(assets: list[Asset], faces: dict, looks: dict | None = None) -> dict[Path, int]:
    """People in each photo. A shot whose face was missed borrows the count
    of photos that look like it, so it does not fall into Other.
    *looks*: as in refine_events."""
    counts = {a.primary.path: count_people((faces or {}).get(a.primary.path)) for a in assets}
    looks = {} if looks is None else looks
    known = [a for a in assets if a.kind == "image" and counts[a.primary.path] > 0]
    if len(known) < 2:
        return counts
    known_looks = _matrix(known, looks)
    known_counts = np.array([counts[a.primary.path] for a in known])
    for asset in assets:
        path = asset.primary.path
        if counts[path] > 0 or asset.kind != "image" or asset.primary.is_screenshot:
            continue
        vec = _look(path, looks)
        if vec is None:
            continue
        mates = known_counts[known_looks @ vec >= JOIN_LOOK]
        if len(mates) >= 2:
            counts[path] = Counter(mates.tolist()).most_common(1)[0][0]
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
    return vec


def _matrix(assets: list[Asset], cache: dict) -> np.ndarray:
    """One row per asset. A video is a row of zeros: its thumbnail is one frame
    and it matched unrelated photos."""
    out = np.zeros((len(assets), LOOK_SIZE), dtype=np.float32)
    for i, asset in enumerate(assets):
        if asset.kind == "image":
            vec = _look(asset.primary.path, cache)
            if vec is not None and vec.shape == (LOOK_SIZE,):
                out[i] = vec
    return out


def _similar(a: Asset, b: Asset, looks: dict) -> float:
    if a.kind != "image" or b.kind != "image":
        return 0.0
    va, vb = _look(a.primary.path, looks), _look(b.primary.path, looks)
    if va is None or vb is None or va.shape != vb.shape:
        return 0.0
    return float(va @ vb)


def _fits_event(asset: Asset, event: Event, core: list[Asset], scores: np.ndarray, core_people: set[int],
                people: dict, faces: dict, opts: Options) -> bool:
    """Does this leftover belong to an outing already found? *scores*: its look against each core shot."""
    if asset.kind == "image" and not _has_people(asset, faces):
        return False
    look = float(scores.max()) if len(scores) else 0.0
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
        return int((scores >= SAME_LOOK).sum()) >= 2 or any(_near_names(asset, other) for other in core)
    return False


def _clusters(pool: list[Asset], pool_looks: np.ndarray, people: dict) -> list[list[Asset]]:
    """Group leftovers by shared people or a matching look. Dates are not required."""
    parent = list(range(len(pool)))
    days = [({a.taken.date()} if _dated(a) else set()) for a in pool]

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

    for i, asset in enumerate(pool[:-1]):
        scores = pool_looks[i + 1:] @ pool_looks[i]
        # every rule below needs at least JOIN_LOOK, so only those pairs are looked at
        for offset in np.nonzero(scores >= JOIN_LOOK)[0]:
            j = i + 1 + int(offset)
            other, look = pool[j], float(scores[offset])
            if _dates_conflict(asset, other):
                continue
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

    # A turned-away shot may sit just under the cluster threshold. Attach it
    # when it looks like several photos already in one group.
    left: list[list[int]] = []
    for group in small:
        remain = []
        for i in group:
            need = JOIN_LOOK if _dated_source(pool[i]) else UNDATED_LOOK
            hits = [int((pool_looks[g] @ pool_looks[i] >= need).sum()) for g in big]
            best = int(np.argmax(hits)) if hits else -1
            if best >= 0 and hits[best] >= 2 and not any(_dates_conflict(pool[i], pool[k]) for k in big[best]):
                big[best].append(i)
            else:
                remain.append(i)
        if remain:
            left.append(remain)
    return [[pool[i] for i in g] for g in big + left]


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

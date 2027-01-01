"""Second look at shots the time rules did not call an outing.

Used when the sort setting "smart grouping" is on. Photos of the same people,
or photos that look like the same outing, are gathered even when the capture
date is missing. A face that was missed can still join when the picture looks
like the rest of the group.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

import numpy as np
from PIL import Image

from .faces import counted_rows, count_people, thumb_path
from .plan import Event, Options, logical_day
from .scan import Asset, name_date, name_sequence, natural_name

LOOK_SIDE = 48
SAME_LOOK = 0.86  # near-duplicate or the same burst, after the colour cast is removed
JOIN_LOOK = 0.36  # a nearby shot of the same outing; used together with the people in it
SMART_MIN = 6  # a clear run of similar people photos, even if shorter than a timed outing
RELIABLE_DATES = ("exif", "video", "name")
PERSON_LINK = 0.50  # stricter than a maybe-match, so unlike faces do not chain into one person


def refine_events(assets: list[Asset], opts: Options, faces: dict, events: list[Event]) -> list[Event]:
    """Add missed outings, and pull matching leftovers into outings already found."""
    if not opts.use_events or not opts.smart_events:
        return events
    people = _people_ids(faces)
    looks: dict[Path, np.ndarray | None] = {}
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    pool = [a for a in assets if _eligible(a, opts) and id(a) not in claimed]

    for event in events:
        if not event.accepted:
            continue
        for asset in list(pool):
            if _fits_event(asset, event, people, looks, faces):
                event.assets.append(asset)
                claimed.add(id(asset))
        event.assets = _keep_matching_undated(event.assets, looks, faces)
        claimed = {id(a) for e in events if e.accepted for a in e.assets}
        pool = [a for a in pool if id(a) not in claimed]
        event.assets.sort(key=_shot_order)

    for group in _clusters(pool, people, looks):
        group.sort(key=_shot_order)
        chosen = _outing_shots(group, people, looks)
        chosen = _keep_matching_undated(chosen, looks, faces)
        if not chosen:
            continue
        start = next((a.taken for a in chosen if a.taken), None)
        reliable = [a for a in chosen if a.primary.date_source in RELIABLE_DATES]
        if reliable:
            day = logical_day(reliable[0], opts) or reliable[0].taken.date()
        else:
            day = date.today()
        key = "smart:" + (start.isoformat(timespec="seconds") if start else chosen[0].primary.path.name)
        # two undated groups can share a file name stem; keep the key unique
        if any(e.key == key for e in events):
            key += ":" + str(len(events))
        events.append(Event(key, day, chosen, key not in opts.rejected_events))
        claimed.update(id(a) for a in chosen)
    events = _gather_name_days(assets, opts, faces, events)
    # Numbered chat downloads often have no date in the name. Faces plus a
    # nearby counter still show they are one outing.
    events = gather_undated_runs(assets, opts, faces, events)
    events.sort(key=lambda e: _shot_order(e.assets[0]))
    return events


def gather_undated_runs(assets: list[Asset], opts: Options, faces: dict, events: list[Event]) -> list[Event]:
    """Photos with no capture date still form an outing when the numbers run
    together and the same people appear. Snapchat ids are not a counter.

    A name like 1000024943.jpg is only a running number. WhatsApp counters
    work the same way. Snapchat names are media ids, and name_sequence skips
    them, so two Snapchat files are not joined just because the ids are close.
    The same person on another day is not enough: the numbers must also be near.
    """
    if not opts.use_events or not opts.smart_events:
        return events
    faces = faces or {}
    people = _people_ids(faces)
    claimed = {id(asset) for event in events if event.accepted for asset in event.assets}
    pool = []
    for asset in assets:
        if not _eligible(asset, opts) or id(asset) in claimed:
            continue
        if asset.kind != "image" or count_people(faces.get(asset.primary.path)) <= 0:
            continue
        if asset.primary.date_source in RELIABLE_DATES or name_sequence(asset.primary.path) is None:
            continue
        pool.append(asset)

    for event in events:
        if not event.accepted or event.reliable:
            continue
        for asset in list(pool):
            if any(
                _near_names(asset, other) and (_ids(asset, people) & _ids(other, people))
                for other in event.assets
            ):
                event.assets.append(asset)
                claimed.add(id(asset))
        event.assets.sort(key=_shot_order)
    pool = [asset for asset in pool if id(asset) not in claimed]

    parent = {id(asset): id(asset) for asset in pool}

    def root(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for index, asset in enumerate(pool):
        for other in pool[index + 1:]:
            if not _near_names(asset, other):
                continue
            if not (_ids(asset, people) & _ids(other, people)):
                continue
            left, right = root(id(asset)), root(id(other))
            if left != right:
                parent[right] = left

    groups: dict[int, list[Asset]] = {}
    for asset in pool:
        groups.setdefault(root(id(asset)), []).append(asset)
    for group in groups.values():
        if len(group) < SMART_MIN:
            continue
        group.sort(key=_shot_order)
        key = "smart:" + group[0].primary.path.name
        if any(event.key == key for event in events):
            key += ":" + str(len(events))
        event = Event(key, date.today(), group, key not in opts.rejected_events)
        # today is only a placeholder. reliable=False keeps the folder named
        # "خروجة" and stops a later same-day merge from using today's date.
        event.reliable = False
        events.append(event)
    return events


def _has_people(asset: Asset, faces: dict) -> bool:
    """True when the face model found at least one person in this shot."""
    if asset.kind not in ("image", "video") or asset.primary.is_screenshot:
        return False
    return count_people((faces or {}).get(asset.primary.path)) > 0


def _gather_name_days(assets: list[Asset], opts: Options, faces: dict, events: list[Event]) -> list[Event]:
    """A date written in the file name is a real day. Photos of people from
    that day belong together as one outing. Photos with nobody in them stay out."""
    claimed = {id(a) for e in events if e.accepted for a in e.assets}
    by_day: dict[date, list[Asset]] = defaultdict(list)
    for asset in assets:
        if not _eligible(asset, opts) or asset.primary.date_source != "name" or not asset.taken:
            continue
        if not _has_people(asset, faces):
            continue
        by_day[asset.taken.date()].append(asset)
    for day, shots in by_day.items():
        if len(shots) < SMART_MIN:
            continue
        leftovers = [a for a in shots if id(a) not in claimed]
        if not leftovers:
            continue
        target = None
        best = 0
        for event in events:
            if not event.accepted:
                continue
            same = sum(
                1 for a in event.assets
                if a.primary.date_source == "name" and a.taken and a.taken.date() == day
            )
            if same > best:
                target, best = event, same
        if target is not None:
            target.assets.extend(leftovers)
            target.assets.sort(key=_shot_order)
        else:
            start = min(a.taken for a in leftovers if a.taken)
            key = "name:" + day.isoformat()
            if any(e.key == key for e in events):
                key += ":" + str(len(events))
            events.append(Event(key, day, sorted(leftovers, key=_shot_order), key not in opts.rejected_events))
        claimed.update(id(a) for a in leftovers)
    return events


def _shot_order(asset: Asset):
    """Real dates first, then names in numeric order. A backup file time is not used."""
    if asset.primary.date_source in RELIABLE_DATES and asset.taken:
        return (0, asset.taken, natural_name(asset.primary.path.name))
    return (1, datetime.max, natural_name(asset.primary.path.name))


def _counter(path: Path) -> tuple[str, int] | None:
    """A camera or chat counter. A timestamp written as the whole name is not a counter."""
    if path.stem.isdigit() and name_date(path) is not None:
        return None
    return name_sequence(path)


def _near_names(a: Asset, b: Asset) -> bool:
    left, right = _counter(a.primary.path), _counter(b.primary.path)
    if not left or not right or left[0] != right[0]:
        return False
    return abs(left[1] - right[1]) <= 40


def _dates_conflict(a: Asset, b: Asset) -> bool:
    """Two real capture dates more than a day apart are not the same outing."""
    if a.primary.date_source not in RELIABLE_DATES or b.primary.date_source not in RELIABLE_DATES:
        return False
    if not a.taken or not b.taken:
        return False
    return abs((a.taken.date() - b.taken.date()).days) > 1


def _same_name_day(a: Asset, b: Asset) -> bool:
    if a.primary.date_source != "name" or b.primary.date_source != "name":
        return False
    if not a.taken or not b.taken:
        return False
    return a.taken.date() == b.taken.date()


def people_counts(assets: list[Asset], faces: dict) -> dict[Path, int]:
    """People in each photo. A shot whose face was missed borrows the count
    of photos that look like it, so it does not fall into Other."""
    counts = {a.primary.path: count_people((faces or {}).get(a.primary.path)) for a in assets}
    looks: dict[Path, np.ndarray | None] = {}
    known = [a for a in assets if counts.get(a.primary.path, 0) > 0 and a.kind in ("image", "video")]
    for asset in assets:
        path = asset.primary.path
        if counts.get(path, 0) > 0 or asset.kind not in ("image", "video") or asset.primary.is_screenshot:
            continue
        mates = [other for other in known if _similar(asset, other, looks) >= JOIN_LOOK]
        if len(mates) < 2:
            continue
        votes = Counter(counts[other.primary.path] for other in mates)
        counts[path] = votes.most_common(1)[0][0]
    return counts


def _eligible(asset: Asset, opts: Options) -> bool:
    return (asset.kind in ("image", "video") and not asset.primary.is_screenshot
            and asset.primary.path not in opts.already_there
            and asset.primary.path not in opts.duplicate_extras)


def _people_ids(faces: dict) -> dict[Path, set[int]]:
    """Cluster face prints against each group's centre, then say who is in each photo.

    A chain of weak maybes must not collapse different people into one id.
    """
    prints: list[tuple[Path, np.ndarray]] = []
    for path, rows in (faces or {}).items():
        for row in counted_rows(rows):
            if len(row) > 2:
                vec = np.asarray(row[2], dtype=np.float32)
                norm = float(np.linalg.norm(vec)) or 1.0
                prints.append((Path(path), vec / norm))
    clusters: list[dict] = []
    assigned: list[int] = []
    for _path, vec in prints:
        best_i, best_s = -1, -1.0
        for i, cluster in enumerate(clusters):
            centre = cluster["sum"] / cluster["n"]
            centre = centre / (float(np.linalg.norm(centre)) or 1.0)
            score = float(vec @ centre)
            if score > best_s:
                best_i, best_s = i, score
        if best_i >= 0 and best_s >= PERSON_LINK:
            clusters[best_i]["sum"] += vec
            clusters[best_i]["n"] += 1
            assigned.append(best_i)
        else:
            clusters.append({"sum": vec.copy(), "n": 1})
            assigned.append(len(clusters) - 1)
    out: dict[Path, set[int]] = {}
    for (path, _vec), cid in zip(prints, assigned):
        out.setdefault(path, set()).add(cid)
    return out


def _look(path: Path, cache: dict) -> np.ndarray | None:
    if path in cache:
        return cache[path]
    vec = None
    thumb = thumb_path(path)
    src = thumb if thumb.exists() else path
    try:
        with Image.open(src) as im:
            im = im.convert("RGB").resize((LOOK_SIDE, LOOK_SIDE))
            arr = np.asarray(im, dtype=np.float32)
        # remove the overall colour so two portraits are not alike just because both are photos of people
        arr = arr - arr.mean(axis=(0, 1), keepdims=True)
        vec = arr.reshape(-1)
        vec = vec / (float(np.linalg.norm(vec)) or 1.0)
    except Exception:
        vec = None
    cache[path] = vec
    return vec


def _similar(a: Asset, b: Asset, looks: dict) -> float:
    # a video thumbnail is one frame, and it matched unrelated photos
    if a.kind != "image" or b.kind != "image":
        return 0.0
    va, vb = _look(a.primary.path, looks), _look(b.primary.path, looks)
    if va is None or vb is None or va.shape != vb.shape:
        return 0.0
    return float(va @ vb)


def _ids(asset: Asset, people: dict) -> set[int]:
    return people.get(asset.primary.path, set())


def _fits_event(asset: Asset, event: Event, people: dict, looks: dict, faces: dict) -> bool:
    if not event.assets:
        return False
    if asset.kind == "image" and not _has_people(asset, faces):
        return False
    # File times are not capture times, so a missing date does not keep a
    # matching photo out of an outing that was already recognised.
    if asset.primary.date_source in RELIABLE_DATES and event.assets:
        times = [a.taken for a in event.assets if a.taken and a.primary.date_source in RELIABLE_DATES]
        day = logical_day(asset, Options())
        if times and asset.taken and day and event.day and abs((day - event.day).days) > 1:
            return False
    # Compare with the shots that have a real date. A leftover that already
    # slipped in must not pull the next unrelated photo after it.
    core = [a for a in event.assets if a.primary.date_source in RELIABLE_DATES] or list(event.assets)
    core = core[:24]
    share = _ids(asset, people) & set().union(*(_ids(a, people) for a in core))
    scores = [_similar(asset, other, looks) for other in core]
    look = max(scores, default=0.0)
    close = sum(1 for score in scores if score >= 0.45)
    undated = asset.primary.date_source not in RELIABLE_DATES
    if undated:
        # look alone mixed different people. A backup or Snapchat shot joins
        # when it is essentially the same picture as a dated shot.
        # A nearby counter plus a shared face is the other safe join: chat
        # downloads such as 1000024943.jpg often match a dated WhatsApp outing.
        if look >= 0.90:
            return True
        if share and any(_near_names(asset, other) for other in core):
            return True
        return False
    if share and look >= JOIN_LOOK:
        return True
    if look >= SAME_LOOK and sum(1 for score in scores if score >= SAME_LOOK) >= 2:
        return True
    if look >= SAME_LOOK and any(_near_names(asset, other) for other in core):
        return True
    return False


def _clusters(pool: list[Asset], people: dict, looks: dict) -> list[list[Asset]]:
    """Group photos by shared people or a matching look. Dates are not required."""
    parent = {id(a): id(a) for a in pool}
    owned = {
        id(a): ({a.taken.date()} if a.primary.date_source in RELIABLE_DATES and a.taken else set())
        for a in pool
    }

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = root(id(a)), root(id(b))
        if ra == rb:
            return
        days_a, days_b = owned[ra], owned[rb]
        if days_a and days_b and any(abs((left - right).days) > 1 for left in days_a for right in days_b):
            return
        parent[rb] = ra
        owned[ra] = days_a | days_b

    for i, asset in enumerate(pool):
        for other in pool[i + 1:]:
            if _dates_conflict(asset, other):
                continue
            look = _similar(asset, other, looks)
            shared = _ids(asset, people) & _ids(other, people)
            # leftovers with no capture date need a closer picture match;
            # the same person on another day is not enough
            need = 0.68 if asset.primary.date_source not in RELIABLE_DATES or other.primary.date_source not in RELIABLE_DATES else JOIN_LOOK
            # Crowd shots from one outing often look unalike, so the picture
            # match stays low. The same faces plus a nearby file number are
            # enough. Numbers alone are not: two chats can reuse close numbers.
            if shared and _near_names(asset, other):
                union(asset, other)
            elif shared and look >= need:
                union(asset, other)
            elif look >= SAME_LOOK:
                union(asset, other)
            elif _near_names(asset, other) and look >= need:
                union(asset, other)
            elif _same_name_day(asset, other) and shared and look >= JOIN_LOOK:
                union(asset, other)

    groups: dict[int, list[Asset]] = {}
    for asset in pool:
        groups.setdefault(root(id(asset)), []).append(asset)
    clusters = list(groups.values())

    # A turned-away shot may sit just under the cluster threshold. Attach it
    # when it looks like several photos already in one group.
    big = [group for group in clusters if len(group) >= SMART_MIN]
    attached: set[int] = set()
    for group in clusters:
        if len(group) >= SMART_MIN:
            continue
        for asset in group:
            best, score = None, 0
            for target in big:
                need = 0.68 if asset.primary.date_source not in RELIABLE_DATES else JOIN_LOOK
                hits = sum(1 for other in target if _similar(asset, other, looks) >= need)
                if hits > score:
                    best, score = target, hits
            if best is not None and score >= 2 and not any(
                _dates_conflict(asset, other) for other in best if other.primary.date_source in RELIABLE_DATES
            ):
                best.append(asset)
                attached.add(id(asset))
    small = []
    for group in clusters:
        if len(group) < SMART_MIN:
            remain = [a for a in group if id(a) not in attached]
            if remain:
                small.append(remain)
    return big + small


def _keep_matching_undated(chosen: list[Asset], looks: dict, faces: dict) -> list[Asset]:
    """Keep a backup or Snapchat shot only when a face matches the dated pictures of this outing."""
    if not chosen:
        return []
    if not any(a.primary.date_source in RELIABLE_DATES for a in chosen):
        return chosen
    stills = [a for a in chosen if a.kind == "image" and a.primary.date_source in RELIABLE_DATES]
    undated = [a for a in chosen if a.primary.date_source not in RELIABLE_DATES]
    if not undated:
        return chosen
    if len(stills) < 2:
        return [a for a in chosen if a.primary.date_source in RELIABLE_DATES]
    kept = [a for a in chosen if a.primary.date_source in RELIABLE_DATES]
    for asset in undated:
        look = max((_similar(asset, still, looks) for still in stills), default=0.0)
        if look >= 0.90:
            kept.append(asset)
    return kept


def _outing_shots(group: list[Asset], people: dict, looks: dict) -> list[Asset]:
    if len(group) < SMART_MIN:
        return []
    kept = []
    for asset in group:
        mates = [other for other in group if other is not asset]
        same_people = sum(1 for other in mates if _ids(asset, people) & _ids(other, people))
        same_look = sum(1 for other in mates if _similar(asset, other, looks) >= JOIN_LOOK)
        if same_people or same_look >= 2:
            kept.append(asset)
    if len(kept) < SMART_MIN:
        return []
    ids = set().union(*(_ids(a, people) for a in kept)) if kept else set()
    with_people = sum(1 for a in kept if count_people_ids(a, people))
    looks_ok = 0
    pairs = 0
    for i, asset in enumerate(kept):
        for other in kept[i + 1:i + 8]:
            pairs += 1
            if _similar(asset, other, looks) >= JOIN_LOOK:
                looks_ok += 1
    linked = sum(
        1 for asset in kept
        if any(_ids(asset, people) & _ids(other, people) for other in kept if other is not asset)
    )
    numbered = sum(
        1 for asset in kept
        if any(_near_names(asset, other) for other in kept if other is not asset)
    )
    # Do not demand that these pictures look alike. A numbered run of the
    # same people is one outing even when each shot is framed differently.
    if linked >= max(3, len(kept) // 2) and numbered >= max(3, len(kept) // 2):
        return kept
    coherent = (not pairs) or looks_ok / pairs >= 0.45
    if not coherent:
        return []
    # Same people together, or a run of photos that clearly look like one outing.
    if len(ids) >= 2 and with_people >= 3:
        return kept
    if len(ids) >= 1 and with_people >= max(3, len(kept) // 2) and looks_ok / max(pairs, 1) >= 0.6:
        return kept
    if with_people == 0 and looks_ok / max(pairs, 1) >= 0.7:
        return kept
    return []


def count_people_ids(asset: Asset, people: dict) -> bool:
    return bool(_ids(asset, people))

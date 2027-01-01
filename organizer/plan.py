"""Decide where every asset goes. Pure logic: no file is touched here.

Layout produced under the destination folder:

    2024/
        1 - Events/2024-11-18 (212)/   one outing: the shots of a known day, together
        2 - One person/Me/             photos of the owner alone
        2 - One person/Others/
        3 - Two people/
        4 - Group/
        5 - Videos/
        6 - Screenshots/
        7 - Nature/                    sky, trees, sea... with nobody in the shot
        8 - Buildings/                 buildings and landmarks, if asked to keep them apart
        9 - Other/                     sky, nature, objects, anything else
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from .faces import count_people, is_me, main_print, owner_print
from .scene import nature_share
from .places import place_of
from .scan import Asset

EVENTS = "1 - Events"
ONE = "2 - One person"
ME = "Me"
OTHERS = "Others"
TWO = "3 - Two people"
GROUP = "4 - Group"
VIDEOS = "5 - Videos"
SCREENSHOTS = "6 - Screenshots"
NATURE = "7 - Nature"
BUILDINGS = "8 - Buildings"
OTHER = "9 - Other"
RECEIVED = "10 - Saved and received"
SELFIES = "11 - Selfies"
DUPLICATES = "Duplicates"
UNKNOWN_YEAR = "Unknown date"


@dataclass
class Options:
    # An event (outing, trip, party) is a "session": a run of shots where no
    # two neighbours are more than event_gap minutes apart. It only counts if
    # it has at least event_min shots and lasts at least event_span minutes,
    # so a quick burst of 15 selfies in 4 minutes is not an outing.
    event_min: int = 15
    event_gap: int = 120
    event_span: int = 20
    day_starts_at: int = 4  # shots before 04:00 belong to the previous day
    use_events: bool = True
    split_people: bool = True
    separate_videos: bool = True  # False: file videos by people, like photos
    split_me: bool = True  # One person -> Me / Others
    # (name, face print) of people the user named: each gets a folder under One person.
    named_people: list = field(default_factory=list)
    split_nature: bool = True
    nature_min: float = 0.6  # how sure the model must be that the photo is scenery
    # Photos of buildings / landmarks: "nature" files them with nature,
    # "own" gives them their own folder, "other" leaves them in Other.
    buildings: str = "nature"
    # Pictures and clips that did not come from the owner's camera (saved from chats, the web, apps).
    split_received: bool = True
    split_selfies: bool = False  # photos shot with the front camera get their own folder
    name_places: bool = True  # put the city in an outing's folder name when its shots carry GPS
    # Adding to a library sorted earlier (organizer.library.Library), or None for a fresh sort:
    # shots it already holds are left out, and shots from an outing it has a folder for join that folder.
    library: object = None
    already_there: frozenset = frozenset()  # primary paths of shots the library already holds
    duplicate_extras: frozenset = frozenset()  # extra copies: kept out of sorting, filed in Duplicates
    rejected_events: frozenset = frozenset()  # Event.key of sessions the user turned down
    event_names: dict = field(default_factory=dict)  # Event.key -> name typed by the user
    smart_events: bool = True  # second look: same people, same clothes, many shots


@dataclass
class Item:
    asset: Asset
    folder: str  # relative to the destination root, "/"-separated
    people: int  # -1 when not applicable (video, screenshot)
    moves: list[tuple[Path, str]]  # (source file, file name in folder)


def _far_apart(left: Asset, right: Asset) -> bool:
    """True when both shots have a place and those places are far apart."""
    if not left.gps or not right.gps:
        return False
    lat1, lon1 = left.gps
    lat2, lon2 = right.gps
    north = math.radians(lat2 - lat1)
    east = math.radians(lon2 - lon1)
    a = (math.sin(north / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(east / 2) ** 2)
    km = 6371 * 2 * math.asin(min(1.0, math.sqrt(a)))
    return km >= 25


def logical_day(asset: Asset, opts: Options) -> date | None:
    if asset.taken is None:
        return None
    return (asset.taken - timedelta(hours=opts.day_starts_at)).date()


@dataclass
class Event:
    key: str  # start time of the session; identifies it between re-plans
    day: date
    assets: list[Asset]
    accepted: bool
    folder: str = ""  # folder name under "<year>/1 - Events"
    place: str = ""  # city most of its located shots were taken in
    reliable: bool = True  # False when no shot has a capture date; the folder is then named, not dated


def find_events(assets: list[Asset], opts: Options, faces: dict | None = None) -> list[Event]:
    """Candidate events, oldest first. Ones the user turned down come back
    with accepted=False so they can still be shown and switched on again."""
    if not opts.use_events:
        return []
    shots = [a for a in assets
             if a.kind in ("image", "video") and a.taken is not None
             and a.primary.path not in opts.already_there and a.primary.path not in opts.duplicate_extras
             and _old_outing(a, opts) is None
             and not a.primary.is_screenshot
             and a.primary.date_source in ("exif", "video", "name")]  # a file time is the copy time, not the shot
    shots.sort(key=lambda a: a.taken)

    sessions: list[list[Asset]] = []
    gap = timedelta(minutes=opts.event_gap)
    for a in shots:
        previous = sessions[-1][-1] if sessions else None
        close_in_time = previous is not None and a.taken - previous.taken <= gap
        # A long jump on the map starts a new outing even when the clock is close.
        moved = previous is not None and _far_apart(previous, a)
        if close_in_time and not moved:
            sessions[-1].append(a)
        else:
            sessions.append([a])

    span = timedelta(minutes=opts.event_span)
    events = []
    for s in sessions:
        if len(s) >= opts.event_min and s[-1].taken - s[0].taken >= span:
            key = s[0].taken.isoformat(timespec="seconds")
            events.append(Event(key, logical_day(s[0], opts), s, key not in opts.rejected_events))

    if opts.smart_events:
        from .smart import refine_events

        events = refine_events(assets, opts, faces or {}, events)

    faces = faces or {}
    kept_events = []
    for event in events:
        event.assets = [
            a for a in event.assets
            if a.kind != "image" or count_people(faces.get(a.primary.path)) > 0
        ]
        if event.assets:
            kept_events.append(event)
    events = kept_events
    undated = 0
    for e in events:
        dated = [a for a in e.assets if a.primary.date_source in ("exif", "video", "name")]
        e.reliable = bool(dated)
        if dated:
            days = [logical_day(a, opts) for a in dated]
            days = sorted(d for d in days if d)
            if days:
                # the middle day, so one wrong date cannot rename the whole outing
                e.day = days[len(days) // 2]
    # Time gaps used to split one known day into folders like "2022-07-16 05-45"
    # and "2022-07-16 12-00". Once the date is known, those shots are one outing.
    events = join_same_day(events, assets, opts, faces)
    for e in events:
        label = _clean_name(opts.event_names.get(e.key, ""))
        if opts.name_places:
            points = [a.gps for a in e.assets if a.gps]
            e.place = _clean_name(place_of(points) or "") if len(points) >= 3 else ""
        if e.reliable:
            name = e.day.isoformat()
            if label:
                name += f" {label}"
            else:
                if e.place:
                    name += f" {e.place}"
                if not e.accepted and e.assets[0].taken:
                    # Accepted shots of a known day already share one folder.
                    # A rejected outing stays separate, so the start time still
                    # tells it apart from the day's folder.
                    name += f" {e.assets[0].taken:%H-%M}"
        else:
            undated += 1
            people_here = any(count_people(faces.get(a.primary.path)) > 0 for a in e.assets)
            name = "خروجة" if people_here else "صور شبه بعض"
            if sum(1 for other in events if not other.reliable) > 1:
                name += f" {undated}"
            if label:
                name += f" {label}"
            elif e.place:
                name += f" {e.place}"
        e.folder = f"{name} ({len(e.assets)})"
    return events


def join_same_day(events: list[Event], assets: list[Asset] | None, opts: Options,
                  faces: dict | None = None) -> list[Event]:
    """Photos of one known day share one folder. The hour does not split them.

    Only reliable accepted outings are merged. An undated outing has no real
    day: its day may be today, and merging those would glue unrelated groups
    together. A rejected outing stays visible so the user can turn it back on.
    """
    faces = faces or {}
    groups: dict[date, list[Event]] = defaultdict(list)
    kept: list[Event] = []
    for event in events:
        if event.reliable and event.accepted and event.assets:
            groups[event.day].append(event)
        else:
            kept.append(event)
    joined: list[Event] = []
    for day, group in groups.items():
        keeper = _day_keeper(group, opts)
        seen = {id(asset) for asset in keeper.assets}
        for other in group:
            if other is keeper:
                continue
            for asset in other.assets:
                if id(asset) not in seen:
                    keeper.assets.append(asset)
                    seen.add(id(asset))
        places = {other.place for other in group if other.place}
        keeper.place = places.pop() if len(places) == 1 else ""
        keeper.day = day
        keeper.reliable = True
        keeper.assets.sort(key=_outing_order)
        joined.append(keeper)
    events = kept + joined
    if assets is not None:
        _pull_same_day(events, assets, opts, faces)
    events.sort(key=lambda event: _outing_order(event.assets[0]) if event.assets else (2, datetime.max, event.key))
    return events


def _day_keeper(group: list[Event], opts: Options) -> Event:
    # Keep the user's name when only one of the merged outings was renamed.
    # Otherwise keep the earliest outing, so the saved key stays stable.
    named = [event for event in group if _clean_name(opts.event_names.get(event.key, ""))]
    pool = named if len(named) == 1 else group
    return min(pool, key=lambda event: (_outing_order(event.assets[0]), event.key))


def _outing_order(asset: Asset):
    if asset.primary.date_source in ("exif", "video", "name") and asset.taken:
        return (0, asset.taken, asset.primary.path.name)
    return (1, datetime.max, asset.primary.path.name)


def _pull_same_day(events: list[Event], assets: list[Asset], opts: Options, faces: dict) -> None:
    """A people shot whose date is known joins that day's folder.

    The time rules can miss a single morning photo, or a WhatsApp shot whose
    name has the day but no hour. If that day already has an outing, the shot
    belongs there. A photo with nobody in it stays out.
    """
    by_day = {event.day: event for event in events if event.reliable and event.accepted}
    if not by_day:
        return
    claimed = {id(asset) for event in events for asset in event.assets}
    for asset in assets:
        if id(asset) in claimed or not _dated_outing_shot(asset, opts):
            continue
        if asset.kind == "image" and count_people(faces.get(asset.primary.path)) <= 0:
            continue
        day = logical_day(asset, opts)
        target = by_day.get(day) if day else None
        if target is None:
            continue
        target.assets.append(asset)
        claimed.add(id(asset))
    for event in by_day.values():
        event.assets.sort(key=_outing_order)


def _dated_outing_shot(asset: Asset, opts: Options) -> bool:
    return (
        asset.kind in ("image", "video")
        and asset.taken is not None
        and asset.primary.path not in opts.already_there
        and asset.primary.path not in opts.duplicate_extras
        and not asset.primary.is_screenshot
        and asset.primary.date_source in ("exif", "video", "name")
        and _old_outing(asset, opts) is None
    )


def _old_outing(a: Asset, opts: Options) -> str | None:
    """Folder (relative to the library) of the outing this shot continues, if the library has one."""
    if opts.library is None or not opts.use_events or a.taken is None or a.primary.is_screenshot \
            or a.kind not in ("image", "video") or a.primary.date_source not in ("exif", "video", "name"):
        return None
    return opts.library.outing_for(a.taken, opts.event_gap)


def _clean_name(text: str) -> str:
    """Make a user-typed event name safe as part of a Windows folder name."""
    text = "".join(" " if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in text)
    return " ".join(text.split()).strip(". ")[:60]


def build_plan(assets: list[Asset], faces: dict[Path, list | None], opts: Options,
               scenes: dict[Path, dict | None] | None = None,
               known_events: list[Event] | None = None) -> list[Item]:
    scenes = scenes or {}
    if known_events is None:
        known_events = find_events(assets, opts, faces)
    found_events = [e for e in known_events if e.accepted]
    events = {id(a): e for e in found_events for a in e.assets}
    from .smart import people_counts
    counts = people_counts(assets, faces)

    me = None
    if opts.split_me and opts.split_people:
        solo = [faces.get(a.primary.path) for a in assets if a.kind == "image"]
        prints = [main_print(f) for f in solo if count_people(f) == 1]
        me = owner_print([p for p in prints if p is not None])

    items: list[Item] = []
    for a in assets:
        if a.primary.path in opts.duplicate_extras:
            items.append(Item(a, DUPLICATES, -1, []))
            continue
        if a.primary.path in opts.already_there:
            continue  # the library has this shot: it stays where it is
        joined = _old_outing(a, opts)
        if joined:
            items.append(Item(a, joined, -1, []))
            continue
        day = logical_day(a, opts) if a.primary.date_source in ("exif", "video", "name") else None
        year = str(day.year) if day else UNKNOWN_YEAR
        is_media = a.kind in ("image", "video")
        people = -1
        if is_media and not a.primary.is_screenshot:
            people = counts.get(a.primary.path, count_people(faces.get(a.primary.path)))

        if not is_media:
            sub = OTHER
        elif a.primary.is_screenshot:
            sub = SCREENSHOTS
        elif a.kind == "image" and people <= 0:
            # Use the borrowed count, not only the faces found in this file.
            # A missed face can still be a person when look-alike shots have one.
            # Nobody in the photo: it does not belong in an outing of people.
            sub = _scenery(scenes.get(a.primary.path), opts) or OTHER
        elif id(a) in events:
            outing = events[id(a)]
            # a backup or Snapchat shot that joined an outing follows that outing's day
            year = str(outing.day.year) if outing.reliable else UNKNOWN_YEAR
            sub = f"{EVENTS}/{outing.folder}"
        elif opts.split_received and a.primary.source == "received":
            sub = RECEIVED
        elif opts.split_selfies and a.kind == "image" and a.primary.selfie and a.primary.source == "camera":
            sub = SELFIES
        elif a.kind == "video" and opts.separate_videos:
            sub = VIDEOS
        elif a.kind == "image" and people > 0:
            # People photos must not fall into Other, even when the user turned
            # off splitting by person count. Other is for shots with nobody,
            # and for files that are not photos. Screenshots already left above.
            if people == 1:
                sub = ONE
                if opts.split_people:
                    face = main_print(faces.get(a.primary.path))
                    who = None if me is not None and is_me(face, me) else _who(face, opts.named_people)
                    if who:
                        sub += "/" + who
                    elif me is not None:
                        sub += "/" + (ME if is_me(face, me) else OTHERS)
                    elif opts.named_people:
                        sub += "/" + OTHERS
            elif people == 2:
                sub = TWO
            else:
                sub = GROUP
        elif not opts.split_people:
            sub = OTHER
        elif people == 1:
            sub = ONE
            face = main_print(faces.get(a.primary.path))
            who = None if me is not None and is_me(face, me) else _who(face, opts.named_people)
            if who:
                sub += "/" + who
            elif me is not None:
                sub += "/" + (ME if is_me(face, me) else OTHERS)
            elif opts.named_people:
                sub += "/" + OTHERS
        elif people == 2:
            sub = TWO
        elif people >= 3:
            sub = GROUP
        else:
            sub = OTHER
        items.append(Item(a, f"{year}/{sub}", people, []))

    items.sort(key=_item_order)
    _assign_names(items)
    return items


def _item_order(item: Item):
    """Dated shots first, then names in numeric order. Backup file times stay out of this."""
    from .scan import natural_name

    asset = item.asset
    source = asset.primary.date_source
    dated = source in ("exif", "video", "name") and asset.taken is not None
    return (
        item.folder,
        0 if dated else 1,
        asset.taken if dated else datetime.max,
        natural_name(asset.primary.path.name),
    )


SAME_AS_NAMED = 0.45  # a face this close to a named person's average face is that person


def _who(face, named: list) -> str | None:
    """Folder name of the named person this face belongs to, if any."""
    if face is None or not named:
        return None
    best, score = None, SAME_AS_NAMED
    for name, vec in named:
        s = float(vec @ face)
        if s >= score:
            best, score = name, s
    return _clean_name(best) if best else None


def _scenery(m: dict | None, opts: Options) -> str | None:
    """Folder for a photo with nobody in it, if it is a scenery shot."""
    if not m:
        return None
    if opts.buildings == "own" and m["built"] >= m["nature"] and nature_share(m, True) >= opts.nature_min:
        return BUILDINGS
    if opts.split_nature and nature_share(m, opts.buildings == "nature") >= opts.nature_min:
        return NATURE
    return None


def _assign_names(items: list[Item]) -> None:
    """Keep original names; if two assets collide in one folder, suffix the
    later one. All files of an asset get the same suffix so they stay paired."""
    used: dict[str, set[str]] = defaultdict(set)
    for it in items:
        taken = used[it.folder]
        n = 1
        while True:
            suffix = "" if n == 1 else f" ({n})"
            names = [f"{p.stem}{suffix}{p.suffix}" for p in it.asset.paths]
            if not any(name.lower() in taken for name in names):
                break
            n += 1
        taken.update(name.lower() for name in names)
        it.moves = list(zip(it.asset.paths, names))
    _number_duplicates(items)


def _number_duplicates(items: list[Item]) -> None:
    """Name every extra copy 1, 2, ... n. Files of one shot share the number."""
    n = 1
    for it in items:
        if it.folder != DUPLICATES:
            continue
        used: set[str] = set()
        names = []
        for path in it.asset.paths:
            name = f"{n}{path.suffix}"
            k = 2
            while name.lower() in used:
                name = f"{n} ({k}){path.suffix}"
                k += 1
            used.add(name.lower())
            names.append(name)
        it.moves = list(zip(it.asset.paths, names))
        n += 1


def summarize(items: list[Item]) -> dict[str, dict[str, int]]:
    """folder -> {"assets": n, "files": n}, sorted by folder."""
    out: dict[str, dict[str, int]] = {}
    for it in items:
        row = out.setdefault(it.folder, {"assets": 0, "files": 0})
        row["assets"] += 1
        row["files"] += len(it.moves)
    def natural(folder: str):  # "10 - x" after "9 - x"
        return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", folder)]

    return dict(sorted(out.items(), key=lambda kv: natural(kv[0])))

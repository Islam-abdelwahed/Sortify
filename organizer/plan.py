"""Decide where every asset goes. Pure logic: no file is touched here.

Layout produced under the destination folder:

    2024/
        1 - Events/2024-11-18 (212)/   one outing: a long run of shots close in time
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
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

from .faces import count_people, is_me, main_print, owner_print
from .looks import Looks
from .scene import nature_share
from .places import place_of
from .scan import Asset, name_has_hour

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
    rejected_events: frozenset = frozenset()  # Event.key of sessions the user turned down
    event_names: dict = field(default_factory=dict)  # Event.key -> name typed by the user
    merged_events: dict = field(default_factory=dict)  # Event.key -> key of the outing the user merged it into
    # A shot the user put somewhere by hand: its path -> "event:<Event.key>" or a folder of the result.
    # "event:made:<name>" is an outing the user made from selected photos; it lives in this dict alone.
    placed: dict = field(default_factory=dict)
    # second look after the time rules: shots of the same people that look like one outing are
    # gathered too, even with no capture date (see smart.py)
    smart_events: bool = False


@dataclass
class Item:
    asset: Asset
    folder: str  # relative to the destination root, "/"-separated
    people: int  # -1 when not applicable (video, screenshot)
    moves: list[tuple[Path, str]]  # (source file, file name in folder)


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
    reliable: bool = True  # False when no shot has a capture date: the folder is named, not dated
    parts: int = 1  # how many outings the user merged into this one
    last_day: date | None = None  # of a merged outing that runs over several days


RELIABLE_DATES = ("exif", "video", "name")  # a file time is only when the file was copied
KEEP_LOOKS = 15000  # pictures whose looks stay in memory between re-plans (about 14 KB each)


@dataclass
class Memo:
    """What a plan works out from the pictures and the rules, and not from what the user did to
    the result. Kept from one re-plan of an analysis to the next, so dragging a photo, merging
    or naming an outing does not look at every picture of the folder again."""
    looks: Looks = field(default_factory=Looks)  # the looks of the pictures (smart.py)
    shots: int = -1  # how many shots the rest below was worked out for
    counts: dict | None = None  # people in each photo, with the borrowed counts
    rules: Options | None = None  # the options the outings below were found with
    events: list = field(default_factory=list)  # the outings, before the user's merges and drags

    def fits(self, assets: list) -> None:
        """Forget what was worked out for another set of shots (one was deleted)."""
        if self.shots != len(assets):
            self.shots, self.counts, self.rules, self.events = len(assets), None, None, []

    def trim(self) -> None:
        if len(self.looks) > KEEP_LOOKS:
            self.looks.clear()


def _rules(opts: Options) -> Options:
    """The options with what the user did to the result taken out: two sets of options with the
    same rules find the same outings."""
    return replace(opts, placed={}, merged_events={}, event_names={}, named_people=[])


def find_events(assets: list[Asset], opts: Options, faces: dict | None = None, memo: Memo | None = None,
                watch=None) -> list[Event]:
    """Candidate events, oldest first. Ones the user turned down come back
    with accepted=False so they can still be shown and switched on again.

    *memo*: what the last plan of the same analysis worked out; the outings are found again
    only when a rule changed, and not for a merge, a drag or a name.
    *watch(stage, done, total)*: told how far the long part is; it may raise smart.Stopped."""
    if not opts.use_events:
        return []
    rules = _rules(opts)
    if memo is not None:
        memo.fits(assets)
    if memo is not None and memo.rules == rules:
        events = [replace(e, assets=list(e.assets)) for e in memo.events]
    else:
        events = _found_events(assets, opts, faces, memo.looks if memo is not None else None, watch)
        if memo is not None:
            memo.rules, memo.events = rules, [replace(e, assets=list(e.assets)) for e in events]
    return _as_decided(assets, opts, faces, events)


def _found_events(assets: list[Asset], opts: Options, faces: dict | None, looks: Looks | None, watch=None) -> list[Event]:
    """The outings the rules find, before anything the user did to them."""
    shots = [a for a in assets
             if a.kind in ("image", "video") and a.taken is not None
             and a.primary.path not in opts.already_there and _old_outing(a, opts) is None
             and not a.primary.is_screenshot
             and a.primary.date_source in ("exif", "video")]  # a file time or a name is not a capture time
    shots.sort(key=lambda a: a.taken)

    sessions: list[list[Asset]] = []
    gap = timedelta(minutes=opts.event_gap)
    located = None  # the last shot of the current session that says where it was taken
    for a in shots:
        # a long jump on the map starts a new outing even when the clock says it is the same one
        if sessions and a.taken - sessions[-1][-1].taken <= gap and not (located and _far_apart(located, a)):
            sessions[-1].append(a)
        else:
            sessions.append([a])
            located = None
        if a.gps:
            located = a

    span = timedelta(minutes=opts.event_span)
    events = []
    for s in sessions:
        if len(s) >= opts.event_min and s[-1].taken - s[0].taken >= span:
            key = s[0].taken.isoformat(timespec="seconds")
            events.append(Event(key, logical_day(s[0], opts), s, key not in opts.rejected_events))

    if opts.smart_events:
        from .smart import refine_events

        events = refine_events(assets, opts, faces or {}, events, looks, watch)
        for e in events:
            e.reliable = any(a.taken and a.primary.date_source in RELIABLE_DATES for a in e.assets)

    _join_day_only_shots(assets, opts, events)
    return events


def _as_decided(assets: list[Asset], opts: Options, faces: dict | None, events: list[Event]) -> list[Event]:
    """Apply what the user did to the outings (merged, dragged, named), and name their folders."""
    events = _merge_chosen(events, opts)
    events = _place_chosen(assets, opts, events)
    if any(e.key.startswith(MADE) for e in events):
        events = _merge_chosen(events, opts)  # an outing the user made can be merged like any other
    per_day: dict[date, int] = defaultdict(int)
    for e in events:
        if e.reliable:
            per_day[e.day] += e.accepted
    undated = sum(1 for e in events if not e.reliable)
    nth = 0
    named: list[Event] = []
    for e in events:
        label = _clean_name(opts.event_names.get(e.key, ""))
        if label:  # the user named it: the name is the whole folder name, with no date in front
            e.folder = label
            named.append(e)
            continue
        if opts.name_places:
            points = [a.gps for a in e.assets if a.gps]
            e.place = _clean_name(place_of(points) or "") if len(points) >= 3 else ""
        if e.reliable:
            name = e.day.isoformat()
            if e.last_day and e.last_day != e.day:  # a trip: its first and last day
                name += f" to {e.last_day.isoformat()}"
        else:  # nothing in it says when it was: a name, not a made-up date
            nth += 1
            people_here = any(count_people((faces or {}).get(a.primary.path)) > 0 for a in e.assets)
            name = ("Undated outing" if people_here else "Similar photos") + (f" {nth}" if undated > 1 else "")
        if e.place:
            name += f" {e.place}"
        start = e.assets[0].taken
        if e.reliable and start and (per_day[e.day] > 1 or not e.accepted):
            # two outings on one day: tell them apart by start time
            name += f" {start:%H-%M}"
        e.folder = f"{name} ({len(e.assets)})"
    # two outings given one name stay two folders: the later gets a number, as Explorer does
    taken = {e.folder.lower() for e in events if not any(e is n for n in named)}
    for e in named:
        base, n = e.folder, 2
        while e.folder.lower() in taken:
            e.folder = f"{base} ({n})"
            n += 1
        taken.add(e.folder.lower())
    return events


IN_EVENT = "event:"  # how Options.placed names an outing
MADE = "made:"  # the key of an outing the user made from photos they selected


def _place_chosen(assets: list[Asset], opts: Options, events: list[Event]) -> list[Event]:
    """Shots the user moved by hand: into an outing they join it, into a plain folder they leave
    whatever outing they were in (build_plan then sends them to that folder).

    A shot moved into an outing that no longer exists stays where the program put it. An
    outing the user made themselves (its key starts with MADE) exists for as long as a shot
    is placed in it: no rule found it, so no rule can take it away."""
    if not opts.placed:
        return events
    by_key = {e.key: e for e in events}
    owner = {id(a): e for e in events for a in e.assets}
    touched = set()
    made = []
    for a in assets:
        target = opts.placed.get(a.primary.path)
        if not target:
            continue
        key = target[len(IN_EVENT):] if target.startswith(IN_EVENT) else None
        into = by_key.get(key) if key else None
        if key and into is None:
            if not key.startswith(MADE):
                continue
            into = by_key[key] = Event(key, date.today(), [], key not in opts.rejected_events, reliable=False)
            made.append(into)
        was = owner.get(id(a))
        if was is into:
            continue
        # turned down, the user's outing is only listed: its shots stay in the outings they had
        if was is not None and (into is None or into.accepted):
            was.assets = [x for x in was.assets if x is not a]
            touched.add(id(was))
        if into is not None:
            into.assets.append(a)
            touched.add(id(into))
    for e in made:
        dated = sorted(a.taken for a in e.assets if a.taken and a.primary.date_source in RELIABLE_DATES)
        if dated:  # it is named by the day of its first dated shot; with none it gets a name, as any undated outing
            e.day, e.reliable = (dated[0] - timedelta(hours=opts.day_starts_at)).date(), True
    events = events + made
    for e in events:
        if id(e) in touched:
            e.assets.sort(key=lambda a: (a.taken is None, a.taken or 0, a.primary.path.name))
    return [e for e in events if e.assets]


FAR_KM = 25  # two shots this far apart were not taken on the same outing


def _far_apart(left: Asset, right: Asset) -> bool:
    """True when both shots say where they were taken and those places are far apart."""
    if not left.gps or not right.gps:
        return False
    (lat1, lon1), (lat2, lon2) = left.gps, right.gps
    north, east = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(north / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(east / 2) ** 2
    return 6371 * 2 * math.asin(min(1.0, math.sqrt(a))) >= FAR_KM


def _merge_chosen(events: list[Event], opts: Options) -> list[Event]:
    """Outings the user merged become one: a holiday the time rules cut into its days.

    The merged outing keeps the key of the one the others were merged into, so its name and
    its tick stay with it: turning it down turns all of it down. A key that no longer exists
    (the rules were changed since) is ignored."""
    if not opts.merged_events:
        return events
    groups: dict[str, list[Event]] = defaultdict(list)
    targets = set(opts.merged_events.values())
    for e in events:
        into = opts.merged_events.get(e.key, e.key)
        if into in targets:
            groups[into].append(e)
    gone = set()
    for into, group in groups.items():
        if len(group) < 2:
            continue
        keeper = next((e for e in group if e.key == into), group[0])
        for e in group:
            if e is not keeper:
                keeper.assets.extend(e.assets)
                gone.add(id(e))
        keeper.parts = sum(e.parts for e in group)
        keeper.reliable = any(e.reliable for e in group)
        days = sorted(e.day for e in group if e.reliable)
        if days:
            keeper.day, keeper.last_day = days[0], days[-1]
        keeper.assets.sort(key=lambda a: (a.taken is None, a.taken or 0, a.primary.path.name))
    return [e for e in events if id(e) not in gone]


def _join_day_only_shots(assets: list[Asset], opts: Options, events: list[Event]) -> None:
    """A shot whose name gives the day but not the hour (a chat app's IMG-20240501-WA0001) joins
    that day's outing. Its midday time is a stand-in, so the time rules cannot place it.

    Only when the day has one outing: with two, nothing says which one it was."""
    on_day: dict[date, list[Event]] = defaultdict(list)
    for e in events:
        if e.reliable:
            on_day[e.day].append(e)
    claimed = {id(a) for e in events for a in e.assets}
    for a in assets:
        if id(a) in claimed or a.kind not in ("image", "video") or a.taken is None \
                or a.primary.date_source != "name" or a.primary.is_screenshot \
                or a.primary.path in opts.already_there or name_has_hour(a.primary.path) \
                or _old_outing(a, opts) is not None:
            continue
        found = on_day.get(a.taken.date(), [])
        if len(found) == 1 and found[0].accepted:
            found[0].assets.append(a)


def _old_outing(a: Asset, opts: Options) -> str | None:
    """Folder (relative to the library) of the outing this shot continues, if the library has one."""
    if opts.library is None or not opts.use_events or a.taken is None or a.primary.is_screenshot \
            or a.kind not in ("image", "video") or a.primary.date_source not in ("exif", "video"):
        return None
    return opts.library.outing_for(a.taken, opts.event_gap)


def _clean_name(text: str) -> str:
    """Make a user-typed event name safe as part of a Windows folder name."""
    text = "".join(" " if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in text)
    return " ".join(text.split()).strip(". ")[:60]


def build_plan(assets: list[Asset], faces: dict[Path, list | None], opts: Options,
               scenes: dict[Path, dict | None] | None = None, events: list[Event] | None = None,
               memo: Memo | None = None, watch=None) -> list[Item]:
    """*events*: the result of find_events for the same inputs, when the caller already has it.
    *memo*, *watch*: as in find_events."""
    scenes = scenes or {}
    if memo is not None:
        memo.fits(assets)
    if events is None:
        events = find_events(assets, opts, faces, memo, watch)
    events = {id(a): e for e in events if e.accepted for a in e.assets}
    counts = {}
    if opts.smart_events and opts.split_people:
        from .smart import people_counts

        if memo is None:
            counts = people_counts(assets, faces, None, watch)
        else:  # it depends on the pictures alone, so one reading serves every re-plan
            if memo.counts is None:
                memo.counts = people_counts(assets, faces, memo.looks, watch)
            counts = memo.counts

    me = None
    if opts.split_me and opts.split_people:
        solo = [faces.get(a.primary.path) for a in assets if a.kind == "image"]
        prints = [main_print(f) for f in solo if count_people(f) == 1]
        me = owner_print([p for p in prints if p is not None])

    items: list[Item] = []
    for a in assets:
        if a.primary.path in opts.already_there:
            continue  # the library has this shot: it stays where it is
        placed = opts.placed.get(a.primary.path, "")
        joined = _old_outing(a, opts)
        if joined and not placed:
            items.append(Item(a, joined, -1, []))
            continue
        day = logical_day(a, opts)
        year = str(day.year) if day else UNKNOWN_YEAR
        is_media = a.kind in ("image", "video")
        people = -1
        if is_media and not a.primary.is_screenshot and a.primary.path in faces:
            # with smart grouping, a shot whose face was missed borrows the count of shots that look like it
            people = counts.get(a.primary.path, count_people(faces[a.primary.path]))

        if not is_media:
            sub = OTHER
        elif a.primary.is_screenshot and not (placed.startswith(IN_EVENT) and id(a) in events):
            sub = SCREENSHOTS  # (one the user put in an outing by hand goes with the outing)
        elif id(a) in events:
            outing = events[id(a)]
            # the whole outing sits under one year, also a shot with no date of its own that joined it
            year = str(outing.day.year) if outing.reliable else UNKNOWN_YEAR
            sub = f"{EVENTS}/{outing.folder}"
        elif opts.split_received and a.primary.source == "received":
            sub = RECEIVED
        elif opts.split_selfies and a.kind == "image" and a.primary.selfie and a.primary.source == "camera":
            sub = SELFIES
        elif a.kind == "video" and opts.separate_videos:
            sub = VIDEOS
        elif a.kind == "image" and people <= 0 and _scenery(scenes.get(a.primary.path), opts):
            sub = _scenery(scenes.get(a.primary.path), opts)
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
        # a plain folder the user chose by hand wins; an outing was already handled through *events*
        by_hand = placed and not placed.startswith(IN_EVENT)
        items.append(Item(a, placed if by_hand else f"{year}/{sub}", people, []))

    _assign_names(items)
    return items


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
    """Every file keeps its own name. Two photos with one name in one folder (two outings merged,
    a photo moved by hand) are not renamed here behind the user's back: apply_plan sees the
    clash when it carries the plan out, and the user says what to do, as in Explorer."""
    for it in items:
        it.moves = [(p, p.name) for p in it.asset.paths]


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

"""Choose sort settings from what the scan actually found.

Used when a setting is left on "auto": the application decides after it has
the dates, faces, and scene scores. A setting the user fixed stays as chosen.
"""
from __future__ import annotations

import math
from datetime import datetime

from .faces import count_people, main_print, owner_print
from .scan import Asset

RELIABLE = ("exif", "video", "name")


def _two_means_boundary(values: list[float]) -> float | None:
    """Split gaps into a small group and a large group. The cut sits between them."""
    if len(values) < 6:
        return None
    low, high = min(values), max(values)
    if high - low < 1e-6:
        return None
    for _ in range(16):
        left = [v for v in values if abs(v - low) <= abs(v - high)]
        right = [v for v in values if abs(v - low) > abs(v - high)]
        if not left or not right:
            return None
        low = sum(left) / len(left)
        high = sum(right) / len(right)
    small, big = sorted((low, high))
    return (small + big) / 2


def choose_event_rules(assets: list[Asset]) -> dict:
    """Pick outing limits from this folder's own capture times.

    Consecutive gaps are split into short pauses and long breaks, the same
    idea as the usual photo-event methods: a break starts a new outing.
    """
    times = sorted(
        a.taken for a in assets
        if a.kind in ("image", "video") and not a.primary.is_screenshot
        and a.primary.date_source in RELIABLE and a.taken
    )
    gaps = []
    for before, after in zip(times, times[1:]):
        minutes = (after - before).total_seconds() / 60
        if minutes >= 1:
            gaps.append(minutes)
    # Log spacing treats an hour and a day as farther apart than a week and a month.
    scaled = [math.log1p(gap) for gap in gaps]
    cut = _two_means_boundary(scaled)
    if cut is None:
        gap = 120
    else:
        gap = int(round(math.expm1(cut)))
        gap = max(30, min(360, gap))

    sessions: list[list] = []
    for stamp in times:
        if sessions and (stamp - sessions[-1][-1]).total_seconds() <= gap * 60:
            sessions[-1].append(stamp)
        else:
            sessions.append([stamp])
    real = [session for session in sessions if len(session) >= 4]
    if real:
        sizes = sorted(len(session) for session in real)
        spans = sorted((session[-1] - session[0]).total_seconds() / 60 for session in real)
        event_min = max(6, min(18, sizes[len(sizes) // 2]))
        typical = spans[len(spans) // 2]
        event_span = 10 if typical < 25 else 20
    else:
        event_min, event_span = 8, 15
    return {"event_gap": gap, "event_min": event_min, "event_span": event_span}


def decide(assets: list[Asset], faces: dict, scenes: dict, choices: dict, spins: dict,
           scene_ready: bool, library_sorted: bool) -> dict:
    """Return resolved choices, clustering numbers, and a short Arabic note."""
    media = [a for a in assets if a.kind in ("image", "video") and not a.primary.is_screenshot]
    total = max(len(media), 1)
    received = sum(1 for a in media if a.primary.source == "received")
    reliable = [a for a in media if a.primary.date_source in RELIABLE and a.taken]
    undated = total - len(reliable)
    videos = sum(1 for a in media if a.kind == "video")
    selfies = sum(1 for a in media if a.kind == "image" and a.primary.selfie)
    gps = sum(1 for a in media if a.gps)
    people_shots = sum(1 for a in media if count_people((faces or {}).get(a.primary.path)) > 0)
    solo = [main_print((faces or {}).get(a.primary.path)) for a in media
            if a.kind == "image" and count_people((faces or {}).get(a.primary.path)) == 1]
    owner = owner_print([p for p in solo if p is not None])
    nature_scores = []
    built_scores = []
    for row in (scenes or {}).values():
        if not row:
            continue
        nature_scores.append(float(row.get("nature") or 0))
        built_scores.append(float(row.get("built") or 0))
    clear_nature = sum(1 for score in nature_scores if score >= 0.55)
    clear_built = sum(1 for score, nature in zip(built_scores, nature_scores) if score >= 0.55 and score >= nature)

    resolved = dict(choices)
    notes = []

    if choices.get("library") == "auto":
        resolved["library"] = "add" if library_sorted else "fresh"
        notes.append("المكتبة: " + ("كمّل عليها" if library_sorted else "فولدر جديد"))

    if choices.get("events") == "auto":
        resolved["events"] = "on" if len(media) >= 6 else "off"
        notes.append("الخروجات: " + ("فولدر لكل خروجة" if resolved["events"] == "on" else "من غير خروجات"))

    events_on = resolved.get("events") == "on"
    if choices.get("smart") == "auto":
        resolved["smart"] = "on" if events_on and (undated >= 3 or received >= 3 or people_shots >= 6) else "off"
        if not events_on:
            resolved["smart"] = "off"
        notes.append("التجميع الأذكى: " + ("شغّال" if resolved["smart"] == "on" else "الوقت بس"))

    if choices.get("place") == "auto":
        resolved["place"] = "on" if events_on and gps >= 3 else "off"
        notes.append("اسم الخروجة: " + ("التاريخ والمكان" if resolved["place"] == "on" else "التاريخ بس"))

    if choices.get("received") == "auto":
        resolved["received"] = "on" if received >= 8 and received / total >= 0.12 else "off"
        notes.append("الصور المستلمة: " + ("فولدر لوحدها" if resolved["received"] == "on" else "مع الباقي"))

    if choices.get("selfies") == "auto":
        resolved["selfies"] = "on" if selfies >= 8 else "off"
        notes.append("السيلفي: " + ("فولدر لوحده" if resolved["selfies"] == "on" else "زي باقي الصور"))

    if choices.get("people") == "auto":
        resolved["people"] = "on" if people_shots >= 3 else "off"
        notes.append("صور الناس: " + ("مقسومة بعدد الأشخاص" if resolved["people"] == "on" else "من غير تقسيم"))

    people_on = resolved.get("people") == "on"
    if choices.get("me") == "auto":
        if people_on and owner is not None:
            resolved["me"] = "on"
        else:
            resolved["me"] = "off"
        notes.append("صورك لوحدك: " + ("فولدر Me" if resolved["me"] == "on" else "مع صور الشخص الواحد"))

    if choices.get("nature") == "auto":
        resolved["nature"] = "on" if scene_ready and clear_nature >= 4 else "off"
        notes.append("الطبيعة: " + ("فولدر Nature" if resolved["nature"] == "on" else "مع Other"))

    nature_on = resolved.get("nature") == "on"
    if choices.get("buildings") == "auto":
        if scene_ready and clear_built >= 4:
            resolved["buildings"] = "own"
        elif nature_on:
            resolved["buildings"] = "nature"
        else:
            resolved["buildings"] = "other"
        notes.append({"own": "المباني: فولدر لوحدها", "nature": "المباني: مع الطبيعة",
                      "other": "المباني: مع Other"}[resolved["buildings"]])

    if choices.get("videos") == "auto":
        resolved["videos"] = "on" if videos >= 3 else "off"
        notes.append("الفيديو: " + ("فولدر Videos" if resolved["videos"] == "on" else "زي الصور"))

    if choices.get("dates") == "auto":
        shifted = 0
        checked = 0
        for asset in reliable[:400]:
            try:
                file_time = datetime.fromtimestamp(asset.primary.path.stat().st_mtime)
            except OSError:
                continue
            checked += 1
            if abs((file_time - asset.taken).total_seconds()) > 36 * 3600:
                shifted += 1
        resolved["dates"] = "fix" if checked and shifted / checked >= 0.35 else "keep"
        notes.append("تاريخ الملف: " + ("يتظبط على تاريخ التصوير" if resolved["dates"] == "fix" else "يفضل زي ما هو"))

    numbers = {
        "event_min": int(spins.get("event_min", 15)),
        "event_span": int(spins.get("event_span", 20)),
        "event_gap": int(spins.get("event_gap", 120)),
        "nature_min": int(spins.get("nature_min", 60)),
    }
    if choices.get("events") == "auto" and resolved.get("events") == "on":
        numbers.update(choose_event_rules(assets))
        notes.append(
            f"حد الخروجة من فواصل الوقت في الفولدر: {numbers['event_min']} صور، "
            f"{numbers['event_span']} دقيقة، وفاصل {numbers['event_gap']} دقيقة"
        )
    if choices.get("nature") == "auto" and resolved.get("nature") == "on":
        numbers["nature_min"] = 55 if clear_nature >= 12 else 65
        notes.append(f"حد الطبيعة: {numbers['nature_min']}%")

    note = ""
    if notes:
        note = "التطبيق اختار: " + "، ".join(notes) + "."
    return {"choices": resolved, "numbers": numbers, "note": note}

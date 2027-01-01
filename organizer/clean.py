"""Stock-take of a photo folder: find what is probably not worth keeping.

Finds blurry shots, dark / blank frames, duplicate copies (and which copy is
the best one), very short videos and stray files. Nothing here moves or
changes a file: the result is a list of suggestions for the user to review.
"""
from __future__ import annotations

from lang import T

import hashlib
import json
import os
import re
import struct
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import faces
from .scan import Asset, scan

CACHE_FILE = faces.CACHE_DIR / "quality.json"
CACHE_VERSION = 2
REVIEW_DIR = "_sortify_review"

MEASURE_SIDE = 1024  # every photo is judged at this size so scores compare
TILES = 6
HASH_SIDE = 16  # 16x16 difference hash = 256 bits

BLURRY, DARK, DUPES, SHORT, MISC, BURSTS = "blurry", "dark", "dupes", "short", "misc", "bursts"
FOLDERS = {BLURRY: "Blurry", DARK: "Dark or blank", DUPES: "Duplicates",
           SHORT: "Short videos", MISC: "Other", BURSTS: "Extra takes"}


@dataclass
class Options:
    blur_max: float = 30.0  # sharpness below this is "blurry"
    dupe_distance: int = 12  # hash bits (of 256) two copies may differ by
    short_seconds: float = 3.0
    tiny_side: int = 400  # images smaller than this are leftovers/thumbnails
    # which kinds of clutter to look for at all
    want_dupes: bool = True
    want_blurry: bool = True
    want_short: bool = True
    want_dark: bool = True
    want_misc: bool = True
    # Several takes of one scene: shots seconds apart that look alike. The best one is kept.
    want_bursts: bool = True
    burst_seconds: float = 8.0  # two takes are of one scene when no further apart than this
    burst_distance: int = 70  # hash bits (of 256) two takes may differ by


@dataclass
class Shot:
    asset: Asset
    bytes: int = 0  # the main file
    total_bytes: int = 0  # with its sidecars / live clip / edits
    width: int = 0
    height: int = 0
    sharp: float | None = None
    mean: float | None = None  # brightness 0-255
    std: float | None = None  # contrast
    hash: np.ndarray | None = None  # 4 x uint64
    duration: float | None = None  # videos, seconds
    readable: bool = True
    sha1: str = ""  # of the main file, once copies were looked for: judging again does not read the file again

    @property
    def path(self) -> Path:
        return self.asset.primary.path

    @property
    def pixels(self) -> int:
        return self.width * self.height


@dataclass
class DupeGroup:
    shots: list[Shot]
    best: Shot
    exact: bool  # every copy is byte-for-byte the same file
    why: str  # why *best* was picked, for the user
    takes: bool = False  # not copies: separate takes of one scene


@dataclass
class Report:
    shots: list[Shot]
    blurry: list[Shot] = field(default_factory=list)
    dark: list[tuple[Shot, str]] = field(default_factory=list)
    dupes: list[DupeGroup] = field(default_factory=list)
    short: list[Shot] = field(default_factory=list)
    misc: list[tuple[Shot, str]] = field(default_factory=list)
    bursts: list[DupeGroup] = field(default_factory=list)

    def suggested(self) -> dict[int, str]:
        """{id(shot): category} for everything proposed for removal."""
        out: dict[int, str] = {}
        for s, _ in self.misc:
            out.setdefault(id(s), MISC)
        for s in self.short:
            out.setdefault(id(s), SHORT)
        for g in self.dupes:
            for s in g.shots:
                if s is not g.best:
                    out.setdefault(id(s), DUPES)
        for g in self.bursts:
            for s in g.shots:
                if s is not g.best:
                    out.setdefault(id(s), BURSTS)
        for s, _ in self.dark:
            out.setdefault(id(s), DARK)
        for s in self.blurry:
            out.setdefault(id(s), BLURRY)
        return out


# ------------------------------------------------------------ measuring

# Second-difference kernels along four directions. A shaky hand smears the
# picture along one direction only: detail survives across the smear but is
# wiped out along it. Taking the weakest direction catches that, where a
# plain "amount of edges" measure is fooled.
_DIRECTIONS = [
    np.array([[1, -2, 1]], np.float32),
    np.array([[1], [-2], [1]], np.float32),
    np.array([[1, 0, 0], [0, -2, 0], [0, 0, 1]], np.float32),
    np.array([[0, 0, 1], [0, -2, 0], [1, 0, 0]], np.float32),
]


def sharpness(gray: np.ndarray) -> float:
    """How crisp the crispest parts of the picture are (higher = sharper).

    The frame is cut into tiles and only the sharpest few count, so a portrait
    with a soft background is not mistaken for a blurry photo."""
    energy = [cv2.filter2D(gray, cv2.CV_32F, k) ** 2 for k in _DIRECTIONS]
    h, w = gray.shape
    th, tw = max(1, h // TILES), max(1, w // TILES)
    scores = [min(float(e[y:y + th, x:x + tw].mean()) for e in energy)
              for y in range(0, th * TILES, th) for x in range(0, tw * TILES, tw)]
    scores.sort(reverse=True)
    top = scores[:4] or [0.0]
    return sum(top) / len(top)


def dhash(gray: np.ndarray) -> list[int]:
    small = cv2.resize(gray, (HASH_SIDE + 1, HASH_SIDE), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return [int(x) for x in np.packbits(bits).view(">u8")]


def measure(path: Path, is_video: bool) -> dict | None:
    """Open one file and return its numbers, or None if it cannot be read."""
    try:
        if is_video:
            im = faces._video_frame(path)
            if im is None:
                return None
            width, height = im.size
        else:
            with Image.open(path) as src:
                width, height = src.size
                src.draft("RGB", (MEASURE_SIDE, MEASURE_SIDE))
                im = ImageOps.exif_transpose(src).convert("RGB")
            if im.width * im.height and (im.width > im.height) != (width > height):
                width, height = height, width
        im.thumbnail((MEASURE_SIDE, MEASURE_SIDE))
        tp = faces.thumb_path(path)
        if not tp.exists():
            faces.THUMB_DIR.mkdir(parents=True, exist_ok=True)
            thumb = im.copy()
            thumb.thumbnail((faces.THUMB_SIDE, faces.THUMB_SIDE))
            thumb.save(tp, "JPEG", quality=80)
        gray = np.ascontiguousarray(np.asarray(im.convert("L"), dtype=np.float32))
    except Exception:
        return None
    return {
        "w": width, "h": height,
        "sharp": round(sharpness(gray), 2),
        "mean": round(float(gray.mean()), 1),
        "std": round(float(gray.std()), 1),
        "hash": dhash(gray),
    }


def video_duration(path: Path) -> float | None:
    """Length in seconds from the QuickTime/MP4 header."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            pos = 0
            while pos + 8 <= size:
                f.seek(pos)
                length, tag = struct.unpack(">I4s", f.read(8))
                header = 8
                if length == 1:
                    length = struct.unpack(">Q", f.read(8))[0]
                    header = 16
                elif length == 0:
                    length = size - pos
                if length < header:
                    return None
                if tag == b"moov":
                    return _mvhd_duration(f, pos + header, pos + length)
                pos += length
    except Exception:
        return None
    return None


def _mvhd_duration(f, start: int, end: int) -> float | None:
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        length, tag = struct.unpack(">I4s", f.read(8))
        if length < 8:
            return None
        if tag == b"mvhd":
            version = f.read(4)[0]
            if version == 1:
                f.read(16)
                scale, dur = struct.unpack(">IQ", f.read(12))
            else:
                f.read(8)
                scale, dur = struct.unpack(">II", f.read(8))
            return dur / scale if scale else None
        pos += length
    return None


def _load_cache() -> dict:
    try:
        blob = json.loads(CACHE_FILE.read_text("utf-8"))
        return blob["files"] if blob.get("version") == CACHE_VERSION else {}
    except (OSError, ValueError, KeyError):
        return {}


def _save_cache(data: dict) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": CACHE_VERSION, "files": data}), "utf-8")
    os.replace(tmp, CACHE_FILE)


def inspect(folder: str | os.PathLike, recursive: bool = True, progress=None, cancelled=None,
            images: bool = True, videos: bool = True, durations: bool = True) -> list[Shot]:
    """Scan *folder* and measure the photos and videos in it. Opening every file is the slow
    part, so the caller says what its questions need: *images* (sharpness, brightness and the
    look-alike print of each photo), *videos* (whether each video opens) and *durations* (how
    long each video is). What is not asked for is not read, and stays None on the shot."""
    def step(label):
        return (lambda d, n: progress(label, d, n)) if progress else None

    assets = scan(folder, recursive=recursive, progress=step("scan"))
    shots = [Shot(a) for a in assets]
    cache = _load_cache()
    todo: list[tuple[Shot, str]] = []
    for s in shots:
        try:
            s.bytes = s.path.stat().st_size
            s.total_bytes = sum(p.stat().st_size for p in s.asset.paths)
        except OSError:
            s.readable = False
            continue
        if s.asset.kind == "video" and durations:
            s.duration = video_duration(s.path)
        if s.bytes and ((s.asset.kind == "image" and images) or (s.asset.kind == "video" and videos)):
            todo.append((s, faces.file_id(s.path)))

    pending = [(s, fid) for s, fid in todo if fid not in cache or not faces.thumb_path(s.path).exists()]
    done = len(todo) - len(pending)
    if progress:
        progress("measure", done, len(todo))
    if pending:
        workers = max(1, min(6, (os.cpu_count() or 2) - 1))
        with ThreadPoolExecutor(workers) as pool:
            jobs = pool.map(lambda sf: measure(sf[0].path, sf[0].asset.kind == "video"), pending)
            for n, ((s, fid), result) in enumerate(zip(pending, jobs), 1):
                cache[fid] = result
                done += 1
                if progress:
                    progress("measure", done, len(todo))
                if n % 300 == 0:
                    _save_cache(cache)
                if cancelled and cancelled():
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
        _save_cache(cache)

    for s, fid in todo:
        m = cache.get(fid)
        if m is None:
            s.readable = fid not in cache  # measured and failed -> unreadable
            continue
        s.width, s.height = m["w"], m["h"]
        s.sharp, s.mean, s.std = m["sharp"], m["mean"], m["std"]
        s.hash = np.array(m["hash"], dtype=np.uint64)
    return shots


# ------------------------------------------------------------ judging

_COPY_NAME = re.compile(r"(\(\d+\)|[-_ ]copy|[-_ ]نسخة| - Copy)\s*$", re.IGNORECASE)


def _file_sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _pick_best(group: list[Shot], exact: bool) -> tuple[Shot, str]:
    """Choose the copy to keep and say why, in Arabic for the UI."""
    def name_rank(s: Shot):
        # an untouched camera name beats "IMG_1234 (2)" or "... - Copy"
        return (bool(_COPY_NAME.search(s.path.stem)), len(s.asset.members) * -1, len(str(s.path)))

    if exact:
        best = min(group, key=name_rank)
        return best, T("النسخ متطابقة تمامًا؛ دي صاحبة الاسم الأصلي")

    top_px = max(s.pixels for s in group)
    full = [s for s in group if s.pixels >= top_px * 0.9]
    top_sharp = max(s.sharp or 0 for s in full)
    crisp = [s for s in full if (s.sharp or 0) >= top_sharp * 0.92]
    # A copy that still carries the camera's own date is the original; apps
    # like WhatsApp strip it. Only then does file size (less compression) decide.
    def from_camera(s: Shot) -> bool:
        return s.asset.primary.date_source == "exif"

    best = min(crisp, key=lambda s: (not from_camera(s), -s.bytes, name_rank(s)))

    reasons = []
    if len(full) < len(group):
        reasons.append(T("أعلى دقة ({0}×{1})").format(best.width, best.height))
    if len(crisp) < len(full):
        reasons.append(T("الأوضح"))
    if len(crisp) > 1 and from_camera(best) and not all(from_camera(s) for s in crisp):
        reasons.append(T("الأصلية من الكاميرا (فيها تاريخ التصوير)"))
    elif len(crisp) > 1 and best.bytes > min(s.bytes for s in crisp):
        reasons.append(T("أكبر حجم (ضغط أقل)"))
    if any(m.kind == "image" and m is not best.asset.primary for m in best.asset.members):
        reasons.append(T("معاها نسختها المعدّلة"))
    return best, T("، ").join(reasons) or T("كلهم قريبين من بعض؛ دي صاحبة الاسم الأصلي")


@dataclass
class Memo:
    """What judging works out by comparing every photo with every other, kept from one judging of
    a stock-take to the next: an answer changed or photos moved away must not compare them all again."""
    alike: dict = field(default_factory=dict)  # distance -> (the shots compared, the pairs that look alike)


def _alike(shots: list[Shot], idx: list[int], distance: int, memo: Memo | None) -> list[tuple[int, int]]:
    """Pairs of places in *shots* that are almost the same picture and the same shape."""
    ids = [id(shots[i]) for i in idx]
    kept = memo.alike.get(distance) if memo is not None else None
    if kept is not None and kept[0].issuperset(ids):
        # the same shots, or fewer of them: whether two look alike does not depend on the others
        place = {sid: i for sid, i in zip(ids, idx)}
        return [(place[a], place[b]) for a, b in kept[1] if a in place and b in place]
    hashes = np.stack([shots[i].hash for i in idx])
    ratio = np.array([shots[i].width / shots[i].height for i in idx])
    pairs = []
    for a in range(len(idx) - 1):
        diff = np.bitwise_count(hashes[a + 1:] ^ hashes[a]).sum(axis=1)
        shape_ok = np.abs(ratio[a + 1:] - ratio[a]) <= 0.03 * ratio[a]
        pairs.extend((a, a + 1 + int(b)) for b in np.nonzero((diff <= distance) & shape_ok)[0])
    if memo is not None:
        memo.alike[distance] = (frozenset(ids), [(ids[a], ids[b]) for a, b in pairs])
    return [(idx[a], idx[b]) for a, b in pairs]


def find_dupes(shots: list[Shot], distance: int, memo: Memo | None = None) -> list[DupeGroup]:
    parent = list(range(len(shots)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        parent[root(i)] = root(j)

    # byte-identical files of any kind (also catches copied videos)
    by_size: dict[int, list[int]] = {}
    for i, s in enumerate(shots):
        if s.bytes and s.asset.kind in ("image", "video"):
            by_size.setdefault(s.bytes, []).append(i)
    sha: dict[int, str] = {}
    for same in by_size.values():
        if len(same) > 1:
            seen: dict[str, int] = {}
            for i in same:
                try:
                    if not shots[i].sha1:
                        shots[i].sha1 = _file_sha1(shots[i].path)
                    sha[i] = shots[i].sha1
                except OSError:
                    continue
                if sha[i] in seen:
                    join(i, seen[sha[i]])
                seen.setdefault(sha[i], i)

    # look-alike photos: almost the same picture and the same shape
    idx = [i for i, s in enumerate(shots) if s.asset.kind == "image" and s.hash is not None and s.height]
    if len(idx) > 1 and distance >= 0:  # a negative distance = identical files only
        for i, j in _alike(shots, idx, distance, memo):
            join(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(len(shots)):
        groups.setdefault(root(i), []).append(i)
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        group = [shots[i] for i in members]
        exact = len({sha.get(i, f"?{i}") for i in members}) == 1
        best, why = _pick_best(group, exact)
        group.sort(key=lambda s: (s is not best, -s.pixels, -s.bytes))
        out.append(DupeGroup(group, best, exact, why))
    out.sort(key=lambda g: (g.best.asset.taken is None, g.best.asset.taken, str(g.best.path)))
    return out


def find_bursts(shots: list[Shot], opts: Options, skip: set[int], faces: dict | None = None) -> list[DupeGroup]:
    """Runs of takes of one scene: camera photos seconds apart that look alike.
    *skip* holds id()s of shots already handled as copies. *faces* maps a path to
    its cached face list, when the photos were analysed before; it is optional."""
    from .faces import count_people

    takes = [s for s in shots
             if s.asset.kind == "image" and s.hash is not None and s.height and s.sharp is not None
             and id(s) not in skip and not s.asset.primary.is_screenshot
             and s.asset.taken is not None and s.asset.primary.date_source == "exif"]
    takes.sort(key=lambda s: (s.asset.taken, s.path.name))
    runs: list[list[Shot]] = []
    for s in takes:
        last = runs[-1][-1] if runs else None
        if (last is not None
                and (s.asset.taken - last.asset.taken).total_seconds() <= opts.burst_seconds
                and abs(s.width / s.height - last.width / last.height) <= 0.03
                and int(np.bitwise_count(s.hash ^ last.hash).sum()) <= opts.burst_distance):
            runs[-1].append(s)
        else:
            runs.append([s])

    out = []
    for run in runs:
        if len(run) < 2:
            continue
        seen = {id(s): count_people(faces.get(s.path)) for s in run if faces and s.path in faces}
        pool = run
        why = []
        if len(seen) == len(run) and len(set(seen.values())) > 1:
            most = max(seen.values())
            pool = [s for s in run if seen[id(s)] == most]
            why.append(T("كل الوشوش باينة فيها ({0})").format(most))
        best = max(pool, key=lambda s: (s.sharp, s.bytes))
        if len(pool) > 1:
            why.append(T("الأوضح"))
        group = sorted(run, key=lambda s: (s is not best, s.asset.taken, s.path.name))
        out.append(DupeGroup(group, best, False, T(" و").join(why) or T("الأوضح"), takes=True))
    return out


def judge(shots: list[Shot], opts: Options, faces: dict | None = None, memo: Memo | None = None) -> Report:
    """*memo*: what an earlier judging of these shots, or of more of them, worked out."""
    rep = Report(shots)
    for s in shots:
        kind = s.asset.kind
        if kind not in ("image", "video"):
            what = T("ملف تعديل من غير صورته") if kind == "sidecar" else T("مش صورة ولا فيديو")
            rep.misc.append((s, what))
        elif s.bytes == 0:
            rep.misc.append((s, T("ملف فاضي (0 بايت)")))
        elif not s.readable:
            rep.misc.append((s, T("تالف أو مش بيتفتح")))
        elif kind == "video":
            if s.duration is not None and s.duration <= opts.short_seconds:
                rep.short.append(s)
        elif s.sharp is not None:
            if max(s.width, s.height) < opts.tiny_side:
                rep.misc.append((s, T("صورة صغيرة جدًا ({0}×{1})").format(s.width, s.height)))
            elif s.std < 6:
                rep.dark.append((s, T("لون واحد تقريبًا (لقطة فاضية)")))
            elif s.mean < 18:
                rep.dark.append((s, T("مظلمة جدًا")))
            elif s.mean > 242:
                rep.dark.append((s, T("محروقة (بيضا تقريبًا)")))
            elif s.sharp < opts.blur_max and not s.asset.primary.is_screenshot:
                rep.blurry.append(s)
    if not opts.want_blurry:
        rep.blurry = []
    if not opts.want_short:
        rep.short = []
    if not opts.want_dark:
        rep.dark = []
    if not opts.want_misc:
        rep.misc = []
    rep.blurry.sort(key=lambda s: s.sharp)
    rep.short.sort(key=lambda s: s.duration)
    rep.dupes = find_dupes(shots, opts.dupe_distance, memo) if opts.want_dupes else []
    if opts.want_bursts:
        rep.bursts = find_bursts(shots, opts, {id(s) for g in rep.dupes for s in g.shots}, faces)
    return rep


def review_items(shots: list[Shot], category_of: dict[int, str], root: Path):
    """Turn the chosen shots into apply.py move items: each goes to
    _sortify_review/<category>/<its original sub-folder>/, sidecars included."""
    from .plan import Item

    items = []
    used: dict[str, set[str]] = {}
    for s in shots:
        cat = category_of.get(id(s))
        if cat is None:
            continue
        try:
            rel = s.path.parent.relative_to(root).as_posix()
        except ValueError:
            rel = ""
        folder = FOLDERS[cat] + (f"/{rel}" if rel not in ("", ".") else "")
        taken = used.setdefault(folder, set())
        n = 1
        while True:
            suffix = "" if n == 1 else f" ({n})"
            names = [f"{p.stem}{suffix}{p.suffix}" for p in s.asset.paths]
            if not any(x.lower() in taken for x in names):
                break
            n += 1
        taken.update(x.lower() for x in names)
        items.append(Item(s.asset, folder, -1, list(zip(s.asset.paths, names))))
    return items

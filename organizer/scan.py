"""Scan a folder, read capture dates, and group files that belong together.

Nothing in this module modifies files.

An "asset" is one photo or video as the user thinks of it, plus everything
that must travel with it: the Live Photo clip (IMG_1234.MOV next to
IMG_1234.HEIC), the edited render (IMG_E1234.HEIC) and the edit sidecars
(IMG_1234.AAE / IMG_O1234.AAE).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # HEIC files will fall back to file time
    pillow_heif = None

IMAGE_EXTS = {".heic", ".heif", ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
VIDEO_EXTS = {".mov", ".mp4", ".m4v", ".3gp", ".avi", ".mkv"}
SIDECAR_EXTS = {".aae", ".xmp"}

# A clip is treated as the moving half of a Live Photo only if it was shot
# within this many seconds of the still with the same number.
LIVE_PHOTO_WINDOW = 10

_IPHONE_NAME = re.compile(r"^IMG_([EO]?)(\d+)$", re.IGNORECASE)
_MAC_EPOCH = datetime(1904, 1, 1, tzinfo=timezone.utc)


@dataclass
class MediaFile:
    path: Path
    kind: str  # "image" | "video" | "sidecar" | "other"
    taken: datetime | None = None
    date_source: str = "none"  # "exif" | "video" | "name" (read from the file's name) | "file" | "none"
    is_screenshot: bool = False
    # Where the file came from, read from its own data (an iPhone names everything IMG_0000):
    # "camera" (shot on a camera), "received" (saved from a chat, the web or an app: no camera data),
    # "screenshot", or "" when unknown.
    source: str = ""
    camera: str = ""  # camera model, when the file says
    selfie: bool = False  # shot with the front camera
    gps: tuple[float, float] | None = None  # (latitude, longitude)


@dataclass
class Asset:
    key: str
    primary: MediaFile
    members: list[MediaFile] = field(default_factory=list)  # includes primary

    @property
    def kind(self) -> str:
        return self.primary.kind

    @property
    def taken(self) -> datetime | None:
        return self.primary.taken

    @property
    def gps(self) -> tuple[float, float] | None:
        return self.primary.gps or next((m.gps for m in self.members if m.gps), None)

    @property
    def paths(self) -> list[Path]:
        return [m.path for m in self.members]


def kind_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in SIDECAR_EXTS:
        return "sidecar"
    return "other"


# ----------------------------------------------------------------- dates

def _parse_exif_date(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, bytes):
        text = value.decode("utf-8", "replace")
    else:
        text = str(value)
        try:  # a phone set to Arabic writes the date in Arabic digits, as UTF-8, and it is read as Latin-1
            text = text.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    found = _EXIF_DATE.search(ascii_name(text))
    if not found:
        return None
    try:
        dt = datetime(*(int(x) for x in found.groups()))
    except ValueError:
        return None
    return dt if 1990 <= dt.year <= datetime.now().year + 1 else None


# year, month, day, hour, minute, second, whatever stands between them (":" by the standard)
_EXIF_DATE = re.compile(r"(\d{4})\D(\d{1,2})\D(\d{1,2})\D+(\d{1,2})\D(\d{1,2})\D(\d{1,2})")


def _degrees(value, ref) -> float | None:
    try:
        d, m, s = (float(x) for x in value)
        out = d + m / 60 + s / 3600
        return -out if str(ref).strip().upper() in ("S", "W") else out
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def image_info(path: Path) -> dict:
    """What an image says about itself: date, camera, GPS, screenshot. Never raises."""
    info = {"taken": None, "screenshot": False, "camera": "", "selfie": False, "gps": None}
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            sub = exif.get_ifd(0x8769) if exif else {}
            info["taken"] = (
                _parse_exif_date(sub.get(0x9003))  # DateTimeOriginal
                or _parse_exif_date(sub.get(0x9004))  # DateTimeDigitized
                or _parse_exif_date(exif.get(0x0132) if exif else None)  # DateTime
            )
            make = str(exif.get(0x010F, "") if exif else "").strip("\x00 ")
            model = str(exif.get(0x0110, "") if exif else "").strip("\x00 ")
            info["camera"] = model or make
            info["selfie"] = "front" in str(sub.get(0xA434, "")).lower()  # LensModel
            comment = str(sub.get(0x9286, "")) if sub else ""
            info["screenshot"] = "screenshot" in comment.lower() or (
                path.suffix.lower() == ".png" and not info["camera"]
            )
            gps = exif.get_ifd(0x8825) if exif else {}
            if gps:
                lat, lon = _degrees(gps.get(2), gps.get(1)), _degrees(gps.get(4), gps.get(3))
                if lat is not None and lon is not None and (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180:
                    info["gps"] = (lat, lon)
    except Exception:
        pass
    return info


_ISO6709 = re.compile(rb"([+-]\d{2}\.\d+)([+-]\d{3}\.\d+)")


def video_info(path: Path) -> dict:
    """Camera and GPS of a video, from the text an iPhone writes into its header."""
    info = {"camera": "", "gps": None}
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
                    break
                if tag == b"moov":
                    blob = f.read(min(length - header, 8_000_000))
                    if b"com.apple.quicktime.make" in blob or b"com.apple.quicktime.model" in blob:
                        info["camera"] = "Apple"
                    m = _ISO6709.search(blob)
                    if m:
                        lat, lon = float(m.group(1)), float(m.group(2))
                        if (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180:
                            info["gps"] = (lat, lon)
                    break
                pos += length
    except Exception:
        pass
    return info


def video_date(path: Path) -> datetime | None:
    """Creation time from the QuickTime/MP4 'mvhd' atom, as local time."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            pos = 0
            while pos + 8 <= size:
                f.seek(pos)
                head = f.read(8)
                if len(head) < 8:
                    return None
                length, tag = struct.unpack(">I4s", head)
                header = 8
                if length == 1:
                    length = struct.unpack(">Q", f.read(8))[0]
                    header = 16
                elif length == 0:
                    length = size - pos
                if length < header:
                    return None
                if tag == b"moov":
                    return _mvhd_date(f, pos + header, pos + length)
                pos += length
    except Exception:
        return None
    return None


def _mvhd_date(f, start: int, end: int) -> datetime | None:
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        length, tag = struct.unpack(">I4s", f.read(8))
        if length < 8:
            return None
        if tag == b"mvhd":
            version = f.read(4)[0]
            secs = struct.unpack(">Q", f.read(8))[0] if version == 1 else struct.unpack(">I", f.read(4))[0]
            if secs == 0:
                return None
            dt = (_MAC_EPOCH + timedelta(seconds=secs)).astimezone().replace(tzinfo=None)
            return dt if 1990 <= dt.year <= datetime.now().year + 1 else None
        pos += length
    return None


def file_date(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return None


# Apps and Android cameras write the date into the name; a copy or a chat app wipes
# every other date, so the name is the only place it survives.
# Scanned prints and old camera files are named by date too, so the years start at 1980.
_YEAR = r"(19[89]\d|20\d{2})"
_NAME_DATES = [
    re.compile(rf"(?<!\d){_YEAR}(\d{{2}})(\d{{2}})[_\- ]?(\d{{2}})(\d{{2}})(\d{{2}})(?!\d{{4}})"),  # 20240501_102030, PXL_..., VID_...
    re.compile(rf"(?<!\d){_YEAR}-(\d{{2}})-(\d{{2}})(?:[ _\-]| at )(\d{{2}})[.\-:h]?(\d{{2}})[.\-:m]?(\d{{2}})(?!\d)"),  # 2024-05-01-10-20-30
    re.compile(rf"(?<!\d){_YEAR}[\-_.]?(\d{{2}})[\-_.]?(\d{{2}})(?!\d)"),  # IMG-20240501-WA0001, 2024-05-01
]
NAME_DATE_FROM = datetime(1980, 1, 1)
_NAME_STAMP = re.compile(r"(?<!\d)(1[2-9]\d{8})(\d{3})?(?!\d)")  # seconds (or milliseconds) since 1970


_SEQ_TAIL = re.compile(r"(\d+)$")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_APP_ID_NAME = re.compile(r"^(snapchat|snap|instagram|fb_img|received)[-_]", re.I)
# These apps name a file by a random number. It can look like a date or a time and is neither:
# Snapchat-1268169401 would read as a day in 2010, before the app existed.
_NO_DATE_NAME = re.compile(r"^(snapchat|snap|instagram)[-_]", re.I)


def ascii_name(name: str) -> str:
    """Arabic and Persian digits become the usual digits."""
    return name.translate(_ARABIC_DIGITS)


def name_sequence(path: Path) -> tuple[str, int] | None:
    """The running number in a camera, WhatsApp or backup name, with its prefix."""
    stem = ascii_name(path.stem)
    if _APP_ID_NAME.match(stem):
        return None  # Snapchat and similar names are media ids, not a shooting counter
    if stem.isdigit():
        return "", int(stem)
    match = _SEQ_TAIL.search(stem)
    if not match:
        return None
    return stem[:match.start()].upper(), int(match.group(1))


def natural_name(name: str) -> list:
    """Sort key that puts 2 before 10, so names stay in shooting order."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", ascii_name(name))]


def name_date(path: Path) -> datetime | None:
    """A date written in the file's name, or None. Midday when the name has no time."""
    found = _name_date(path.stem)
    return found[0] if found else None


def name_has_hour(path: Path) -> bool:
    """False when the name gives the day only, so the midday in name_date is a stand-in."""
    found = _name_date(path.stem)
    return bool(found and found[1])


def _name_date(stem: str) -> tuple[datetime, bool] | None:
    """(the date in a file name, whether the name also gave the time)."""
    stem = ascii_name(stem)
    if _NO_DATE_NAME.match(stem):
        return None
    latest = datetime.now() + timedelta(days=2)
    for rx in _NAME_DATES:
        for m in rx.finditer(stem):
            parts = [int(x) for x in m.groups()]
            try:
                dt = datetime(*parts) if len(parts) == 6 else datetime(*parts, 12, 0, 0)
            except ValueError:
                continue
            if NAME_DATE_FROM <= dt <= latest:  # a date still to come is a number, not a date
                return dt, len(parts) == 6
    m = _NAME_STAMP.search(stem)
    if m:
        try:
            dt = datetime.fromtimestamp(int(m.group(1)))
        except (OverflowError, OSError, ValueError):
            return None
        if datetime(2005, 1, 1) <= dt <= latest:
            return dt, True
    return None


def read_date(mf: MediaFile) -> None:
    if mf.kind == "image":
        info = image_info(mf.path)
        mf.taken, mf.is_screenshot = info["taken"], info["screenshot"]
        mf.camera, mf.selfie, mf.gps = info["camera"], info["selfie"], info["gps"]
        mf.source = "screenshot" if mf.is_screenshot else "camera" if mf.camera else "received"
        if mf.taken:
            mf.date_source = "exif"
    elif mf.kind == "video":
        mf.taken = video_date(mf.path)
        info = video_info(mf.path)
        mf.camera, mf.gps = info["camera"], info["gps"]
        if mf.path.stem.lower().startswith("rpreplay"):  # the one name an iPhone does keep: screen recordings
            mf.is_screenshot = True
        mf.source = "screenshot" if mf.is_screenshot else "camera" if mf.camera else "received"
        if mf.taken:
            mf.date_source = "video"
    if mf.taken is None:
        mf.taken = name_date(mf.path)
        if mf.taken:
            mf.date_source = "name"
    if mf.taken is None:
        mf.taken = file_date(mf.path)
        mf.date_source = "file" if mf.taken else "none"


# ------------------------------------------------- remembering what was read
# Reading the date of a file opens it. A file that has not changed since it was
# read (same place, size and modified time) is not opened again, so a folder
# analysed before is ready at once and new files in it are still noticed.

DATE_CACHE = Path.home() / ".sortify" / "dates.json"
DATE_CACHE_VERSION = 4  # raise when read_date would answer differently for the same file
DATE_CACHE_MAX = 300_000  # files remembered; the oldest are dropped beyond this


def _date_key(path: Path) -> str:
    try:
        st = path.stat()
    except OSError:
        return ""
    return hashlib.sha1(f"{path}|{st.st_size}|{st.st_mtime_ns}".encode("utf-8")).hexdigest()


def _pack(mf: MediaFile) -> list:
    return [mf.taken.isoformat() if mf.taken else None, mf.date_source, mf.is_screenshot, mf.source, mf.camera,
            mf.selfie, list(mf.gps) if mf.gps else None]


def _unpack(mf: MediaFile, row: list) -> None:
    taken, mf.date_source, mf.is_screenshot, mf.source, mf.camera, mf.selfie, gps = row
    mf.taken = datetime.fromisoformat(taken) if taken else None
    mf.gps = (gps[0], gps[1]) if gps else None


def _load_dates() -> dict:
    try:
        blob = json.loads(DATE_CACHE.read_text("utf-8"))
        return blob["files"] if blob.get("version") == DATE_CACHE_VERSION else {}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def _save_dates(cache: dict) -> None:
    if len(cache) > DATE_CACHE_MAX:
        cache = dict(list(cache.items())[-DATE_CACHE_MAX:])
    try:
        DATE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = DATE_CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": DATE_CACHE_VERSION, "files": cache}), "utf-8")
        os.replace(tmp, DATE_CACHE)
    except OSError:
        pass  # the cache only saves time


# -------------------------------------------------------------- grouping

def _group_key(path: Path) -> tuple[str, str]:
    """(key shared by files of one iPhone shot, role). role: '', 'E' or 'O'."""
    m = _IPHONE_NAME.match(path.stem)
    if m:
        return f"IMG_{m.group(2)}", m.group(1).upper()
    return path.stem.upper(), ""


def scan(folder: str | os.PathLike, recursive: bool = False, progress=None) -> list[Asset]:
    """Read every file in *folder* and return the assets, oldest first."""
    root = Path(folder)
    it = root.rglob("*") if recursive else root.iterdir()
    # Folders this program created (review bin, logs) are never scanned.
    paths = sorted(p for p in it if p.is_file()
                   and not any(part.startswith("_sortify") for part in p.relative_to(root).parts))

    files: list[MediaFile] = []
    cache, fresh = _load_dates(), 0
    for i, p in enumerate(paths):
        mf = MediaFile(p, kind_of(p))
        if mf.kind in ("image", "video"):
            key = _date_key(p)
            if key in cache:
                _unpack(mf, cache[key])
            else:
                read_date(mf)
                if key:
                    cache[key] = _pack(mf)
                    fresh += 1
        files.append(mf)
        if progress and (i % 25 == 0 or i == len(paths) - 1):
            progress(i + 1, len(paths))
    if fresh:
        _save_dates(cache)

    _mark_other_cameras(files)
    buckets: dict[tuple[Path, str], list[MediaFile]] = {}
    for mf in files:
        key, _ = _group_key(mf.path)
        buckets.setdefault((mf.path.parent, key), []).append(mf)

    assets: list[Asset] = []
    for (_, key), group in buckets.items():
        assets.extend(_split_bucket(key, group))

    assets.sort(key=lambda a: (a.taken or datetime.max, a.primary.path.name))
    return assets


def shot_files(paths: list[Path]) -> list[list[Path]]:
    """For each path, the files of the shot it belongs to (itself, an edited copy, a live clip,
    a sidecar), grouped the way scan() groups them. A shot is returned once."""
    by_folder: dict[Path, dict[str, list[Path]]] = {}
    out: list[list[Path]] = []
    seen: set[Path] = set()
    for path in map(Path, paths):
        if path in seen or not path.is_file():
            continue
        if path.parent not in by_folder:  # one listing per folder, not one per photo
            keys: dict[str, list[Path]] = {}
            try:
                for p in path.parent.iterdir():
                    if p.is_file():
                        keys.setdefault(_group_key(p)[0], []).append(p)
            except OSError:
                pass
            by_folder[path.parent] = keys
        key = _group_key(path)[0]
        mates = by_folder[path.parent].get(key) or [path]
        shot = [path]
        if len(mates) > 1:
            files = [MediaFile(p, kind_of(p)) for p in sorted(mates)]
            for mf in files:
                if mf.kind in ("image", "video"):
                    read_date(mf)
            shot = next((a.paths for a in _split_bucket(key, files) if path in a.paths), [path])
        shot = [p for p in shot if p not in seen]
        seen.update(shot)
        out.append([path] + [p for p in shot if p != path])
    return out


OWN_CAMERA_SHARE = 0.05  # a camera model behind fewer shots than this is somebody else's


def _mark_other_cameras(files: list[MediaFile]) -> None:
    """Photos taken on a camera the owner hardly ever used were sent by someone else."""
    counts: dict[str, int] = {}
    for mf in files:
        if mf.kind == "image" and mf.source == "camera":
            counts[mf.camera] = counts.get(mf.camera, 0) + 1
    total = sum(counts.values())
    if total < 40:  # too few shots to tell whose camera is whose
        return
    for mf in files:
        if mf.kind == "image" and mf.source == "camera" and counts[mf.camera] < max(3, total * OWN_CAMERA_SHARE):
            mf.source = "received"


def _split_bucket(key: str, group: list[MediaFile]) -> list[Asset]:
    images = [m for m in group if m.kind == "image"]
    videos = [m for m in group if m.kind == "video"]
    rest = [m for m in group if m.kind not in ("image", "video")]

    if not images and not videos:
        # Orphan sidecars / unknown files: each is its own "other" asset.
        return [Asset(m.path.name, m, [m]) for m in rest]

    out: list[Asset] = []
    if images:
        # Prefer the untouched original as the primary; edits ride along.
        images.sort(key=lambda m: (_group_key(m.path)[1] == "E", m.path.name))
        primary = images[0]
        asset = Asset(key, primary, list(images))
        for v in videos:
            if _is_live_clip(primary, v):
                asset.members.append(v)
            else:
                out.append(Asset(f"{key}{v.path.suffix.upper()}", v, [v]))
        asset.members.extend(rest)
        out.append(asset)
    else:
        videos.sort(key=lambda m: (_group_key(m.path)[1] == "E", m.path.name))
        out.append(Asset(key, videos[0], videos + rest))
    return out


def _is_live_clip(still: MediaFile, clip: MediaFile) -> bool:
    if still.path.suffix.lower() not in (".heic", ".heif", ".jpg", ".jpeg"):
        return False
    if not still.taken or not clip.taken:
        return False
    if still.date_source in ("file", "name") or clip.date_source in ("file", "name"):
        return False
    return abs((still.taken - clip.taken).total_seconds()) <= LIVE_PHOTO_WINDOW

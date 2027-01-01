"""Copy photos off an iPhone plugged into a Windows PC.

Windows shows the phone as a "portable device", not a drive: there is no path
to open, so everything goes through the Windows shell. The phone stores shots
in month folders named YYYYMM_a, YYYYMM_b... (older iOS: 100APPLE, 101APPLE
under DCIM). Nothing is ever written to the phone. Nothing is deleted from it
either unless the caller asks for a move, and then only files whose copy on
the computer was checked. Deleting from the PC is PERMANENT: the file does
not go to the phone's "Recently Deleted" album (tested on iOS, Dec 2026).

The shell objects belong to the thread that made them, so every public
function here finds the phone again by itself and can run in a worker thread.
"""
from __future__ import annotations

from lang import T

import os
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

MONTH_RE = re.compile(r"^(\d{4})(\d{2})_+([a-z]+)$", re.I)
CHUNK = 4 << 20
MAX_FAILS_IN_A_ROW = 5  # after this many the cable / lock screen is the likely cause


class PhoneError(Exception):
    """Something the user can fix; str() is the Arabic sentence to show."""


@dataclass
class Month:
    name: str  # the folder's name on the phone
    year: int | None
    month: int | None
    title: str = ""  # what to call it on screen, when the phone's own name is not friendly
    preselect: bool = True

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}" if self.year else (self.title or self.name)


@dataclass
class Result:
    copied: int = 0
    skipped: int = 0  # already in the destination from an earlier import
    bytes: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)  # (folder/name, why)
    deleted: int = 0  # files removed from the phone (move only)
    kept: int = 0  # files left on the phone because part of the same shot did not copy
    delete_failed: int = 0
    unmatched: list[tuple[str, str]] = field(default_factory=list)  # (album, picked name) not found on the phone
    stopped: str = ""  # "" = ran to the end, else why it stopped early
    timings: list[str] = field(default_factory=list)  # where the time went, for the log (no file names)


def available() -> bool:
    return sys.platform == "win32"


def _shell():
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    return win32com.client.Dispatch("Shell.Application")


APPLE = re.compile(r"iphone|ipad|apple", re.I)
SD_CARD = re.compile(r"sd|card|كارت|بطاقة|external|خارجي", re.I)


def is_apple(name: str) -> bool:
    return bool(APPLE.search(name or ""))


def _phone(shell):
    """The plugged-in phone's shell item (an iPhone first, else an Android), or None."""
    devices = [item for item in shell.NameSpace(17).Items()  # 17 = This PC
               if not item.IsFileSystem and item.IsFolder]
    for item in devices:
        if is_apple(item.Name):
            return item
    for item in devices:  # an Android in "File transfer" mode shows up the same way
        if "Portable" in str(item.Type) or "Phone" in str(item.Type) or T("محمول") in str(item.Type) or len(devices) == 1:
            return item
    return None


class _Place:
    """A photo folder deep inside an Android phone, named by its path."""

    def __init__(self, name: str, item):
        self.Name, self._item = name, item

    @property
    def GetFolder(self):
        return self._item.GetFolder


# (path inside the phone's storage, what to call it, ticked from the start)
ANDROID_PLACES = [
    ("Pictures", T("صور متفرقة (Pictures)"), True),
    ("Movies", T("فيديوهات (Movies)"), True),
    ("Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images", T("صور واتساب"), True),
    ("Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Video", T("فيديوهات واتساب"), True),
    ("WhatsApp/Media/WhatsApp Images", T("صور واتساب"), True),
    ("WhatsApp/Media/WhatsApp Video", T("فيديوهات واتساب"), True),
    ("Download", T("التنزيلات (Download)"), False),
]
ANDROID_TITLES = {"camera": T("الكاميرا"), "screenshots": T("سكرين شوتس"), "screen recordings": T("تسجيلات الشاشة"),
                  "telegram": T("تيليجرام"), "instagram": T("إنستجرام"), "snapchat": T("سناب شات"), "facebook": T("فيسبوك"),
                  "messenger": T("ماسنجر"), "bluetooth": T("بلوتوث")}
_titles: dict[str, tuple[str, bool]] = {}


def _child(folder_item, name: str):
    """The sub-folder *name* of a shell folder, or None."""
    try:
        found = folder_item.GetFolder.ParseName(name)
        if found is not None and found.IsFolder:
            return found
    except Exception:
        pass
    try:
        for it in folder_item.GetFolder.Items():
            if it.IsFolder and it.Name.lower() == name.lower():
                return it
    except Exception:
        pass
    return None


def _walk(storage, path: str):
    item = storage
    for part in path.split("/"):
        item = _child(item, part)
        if item is None:
            return None
    return item


def _android_folders(storage) -> list:
    """The folders of an Android phone that normally hold photos and videos."""
    out = []
    for top in ("DCIM", "Pictures"):
        parent = _child(storage, top)
        if parent is None:
            continue
        for sub in parent.GetFolder.Items():
            if sub.IsFolder and not sub.Name.startswith("."):
                path = f"{top}/{sub.Name}"
                friendly = ANDROID_TITLES.get(sub.Name.lower())
                _titles[path] = (f"{friendly} ({path})" if friendly else path, True)
                out.append(_Place(path, sub))
    for path, title, ticked in ANDROID_PLACES:
        item = _walk(storage, path)
        if item is not None:
            _titles[path] = (title, ticked)
            out.append(_Place(path, item))
    return out


def _month_folders(phone) -> list:
    """Shell items of the folders that hold photos, whatever the phone."""
    storage = list(phone.GetFolder.Items())
    if not is_apple(phone.Name):
        if not storage:
            raise PhoneError(T("التليفون متوصل بس مش باعت ملفاته. افتح قفل الشاشة، انزل بإشعارات التليفون، دوس على إشعار "
                             "USB واختار «File transfer / نقل الملفات»، وجرّب تاني."))
        inside = [s for s in storage if not SD_CARD.search(s.Name)] or storage  # the phone itself, not its card
        found = _android_folders(inside[0])
        if not found:
            raise PhoneError(T("التليفون متوصل بس مش لاقي فيه فولدرات صور (DCIM أو Pictures). اتأكد إن وضع USB هو "
                             "«File transfer / نقل الملفات»."))
        return found
    if not storage:
        raise PhoneError(T("التليفون متوصل بس مقفول. افتح قفل الشاشة ودوس «Trust» أو «Allow» على التليفون، وجرّب تاني."))
    top = [f for f in storage[0].GetFolder.Items() if f.IsFolder]
    if len(top) == 1 and top[0].Name.upper() == "DCIM":
        top = [f for f in top[0].GetFolder.Items() if f.IsFolder]
    if not top:
        raise PhoneError(T("التليفون متوصل بس مفيش فولدرات صور ظاهرة. افتح قفل الشاشة ودوس «Trust» على التليفون، وجرّب تاني."))
    return top


def _as_month(name: str) -> Month:
    m = MONTH_RE.match(name)
    if m and 1 <= int(m.group(2)) <= 12:
        return Month(name, int(m.group(1)), int(m.group(2)))
    title, ticked = _titles.get(name, ("", True))
    return Month(name, None, None, title, ticked)


def find() -> tuple[str, list[Month]] | None:
    """(phone name, its folders newest first), or None when no phone is plugged in."""
    phone = _phone(_shell())
    if phone is None:
        return None
    months = [_as_month(f.Name) for f in _month_folders(phone)]
    if is_apple(phone.Name):
        months.sort(key=lambda m: (m.year or 0, m.month or 0, m.name), reverse=True)
    return phone.Name, months


def _read_into(item, target: Path, cancelled) -> int:
    """Stream one file off the phone into *target*; returns the bytes written."""
    import pythoncom
    from win32com.shell import shell

    pidl = shell.SHGetIDListFromObject(item._oleobj_.QueryInterface(pythoncom.IID_IUnknown))
    shell_item = shell.SHCreateItemFromIDList(pidl, shell.IID_IShellItem)
    stream = shell_item.BindToHandler(None, shell.BHID_Stream, pythoncom.IID_IStream)
    written = 0
    with open(target, "wb") as out:
        while True:
            chunk = stream.Read(CHUNK)
            if not chunk:
                break
            out.write(chunk)
            written += len(chunk)
            if cancelled():
                break
    return written


SHOT_RE = re.compile(r"^IMG_[EO]?(\d+)$", re.I)


def _shot_key(folder: str, name: str) -> tuple[str, str]:
    """Files of one shot share this key: IMG_1234.HEIC, its Live Photo IMG_1234.MOV,
    the edit IMG_E1234.HEIC and the sidecars IMG_1234.AAE / IMG_O1234.AAE."""
    stem = os.path.splitext(name)[0]
    m = SHOT_RE.match(stem)
    return folder, (m.group(1) if m else stem.upper())


def _delete(item) -> None:
    """Remove one file from the phone. Permanent. Raises if the phone refuses."""
    import pythoncom
    from win32com.shell import shell, shellcon

    pidl = shell.SHGetIDListFromObject(item._oleobj_.QueryInterface(pythoncom.IID_IUnknown))
    shell_item = shell.SHCreateItemFromIDList(pidl, shell.IID_IShellItem)
    op = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None, pythoncom.CLSCTX_ALL, shell.IID_IFileOperation)
    op.SetOperationFlags(shellcon.FOF_NO_UI)
    op.DeleteItem(shell_item, None)
    op.PerformOperations()
    if op.GetAnyOperationsAborted():
        raise OSError("the phone refused the delete")


def _free_name(dest: Path, name: str, size: int | None) -> tuple[Path, bool]:
    """Where *name* should go in *dest*, and whether that exact file is already there.
    The phone reuses IMG_0001 after IMG_9999, so a clash with a different size gets " (2)"."""
    stem, ext = os.path.splitext(name)
    n = 1
    while True:
        path = dest / (name if n == 1 else f"{stem} ({n}){ext}")
        if not path.exists():
            return path, False
        if size is None or path.stat().st_size == size:
            return path, True
        n += 1


def import_months(names: list[str], dest: Path, progress=lambda text, done, total: None,
                  cancelled=lambda: False, delete_after: bool = False) -> Result:
    """Copy every file of the named phone folders into *dest* (one flat folder,
    which is what the sorter reads). Files already there are skipped, so an
    interrupted import can simply be run again.

    delete_after turns the copy into a move: once copying is over, a shot is
    removed from the phone only if EVERY file of it (photo, Live Photo clip,
    edit, sidecar) is on the computer with the right size. A shot with any
    file missing is left whole on the phone."""
    import pywintypes

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    result = Result()
    phone = _phone(_shell())
    if phone is None:
        raise PhoneError(T("التليفون مش متوصل. وصّله بالكابل وافتح قفل الشاشة."))
    if delete_after and not is_apple(phone.Name):
        raise PhoneError(T("النقل (المسح من التليفون بعد النسخ) متاح للآيفون بس دلوقتي. اختار النسخ."))
    folders = {f.Name: f for f in _month_folders(phone)}

    # 1) list what is in the chosen folders (the phone answers slowly the first time)
    todo = []  # (folder name, shell item, file name, size, created)
    for n, name in enumerate(names):
        if cancelled():
            result.stopped = T("اتوقف بطلبك.")
            return result
        progress(T("قراءة قايمة الملفات من التليفون ({0})…").format(_as_month(name).label), n, len(names))
        folder = folders.get(name)
        if folder is None:
            result.failed.append((name, T("الفولدر مش موجود على التليفون")))
            continue
        try:
            items = folder.GetFolder.Items()
            for i in range(items.Count):
                it = items.Item(i)
                if it.IsFolder:
                    continue
                todo.append((name, it, it.Name, it.ExtendedProperty("System.Size"),
                             it.ExtendedProperty("System.DateCreated"), dest))
        except pywintypes.com_error:
            result.stopped = T("الاتصال بالتليفون اتقطع وهو بيقرا قايمة الملفات. اتأكد من الكابل وإن الشاشة مفتوحة، وشغّل الاستيراد تاني.")
            return result
    progress(T("قراءة قايمة الملفات من التليفون…"), len(names), len(names))
    return _copy_all(todo, result, progress, cancelled, delete_after)


def _copy_all(todo: list, result: Result, progress, cancelled, delete_after: bool = False) -> Result:
    """Copy (folder name, phone item, file name, size, created, target folder) entries,
    then, for a move, delete what is safely on the computer."""
    import time

    import pywintypes

    # 2) copy, skipping what an earlier run already brought over
    began = time.perf_counter()
    fails_in_a_row = 0
    safe: dict[tuple[str, str], list] = {}  # shot -> its phone items now on the computer
    for n, (folder_name, item, name, size, created, dest) in enumerate(todo):
        if cancelled():
            result.stopped = T("اتوقف بطلبك. اللي اتنسخ محفوظ، وتشغيل الاستيراد تاني هيكمّل من مكانه.")
            break
        progress(T("جاري النسخ من التليفون…"), n, len(todo))
        size = int(size) if size else None
        target, already = _free_name(dest, name, size)
        if already:
            result.skipped += 1
            if size is not None:  # same name and same size: it is the same file
                safe.setdefault(_shot_key(folder_name, name), []).append(item)
            continue
        part = target.with_name(target.name + ".part")
        try:
            written = _read_into(item, part, cancelled)
            if cancelled():
                part.unlink(missing_ok=True)
                continue  # the loop's check above ends the run
            if size is not None and written != size:
                raise OSError(T("اتنسخ {0} بايت من {1}").format(written, size))
            os.replace(part, target)
            if created is not None:
                try:
                    stamp = created.timestamp()
                    os.utime(target, (stamp, stamp))
                except (OSError, ValueError, OverflowError):
                    pass
            result.copied += 1
            result.bytes += written
            fails_in_a_row = 0
            if size is not None and target.stat().st_size == size:
                safe.setdefault(_shot_key(folder_name, name), []).append(item)
        except (pywintypes.com_error, OSError) as err:
            part.unlink(missing_ok=True)
            if isinstance(err, OSError) and getattr(err, "winerror", None) == 112:
                result.stopped = T("المساحة خلصت على الهارد اللي فيه فولدر الحفظ. فضّي مساحة وشغّل الاستيراد تاني.")
                break
            why = T("التليفون ما بعتش الملف") if isinstance(err, pywintypes.com_error) else str(err)
            result.failed.append((f"{folder_name}/{name}", why))
            fails_in_a_row += 1
            if fails_in_a_row >= MAX_FAILS_IN_A_ROW:
                result.stopped = (T("الاتصال بالتليفون اتقطع. اتأكد من الكابل وإن الشاشة مفتوحة، وشغّل الاستيراد تاني: "
                                  "هيكمّل من مكانه. لو بيتكرر، غيّر على التليفون Settings ← Photos ← "
                                  "Transfer to Mac or PC إلى Keep Originals."))
                del result.failed[-MAX_FAILS_IN_A_ROW:]
                break
    progress(T("جاري النسخ من التليفون…"), len(todo), len(todo))
    result.timings.append(f"copy: {result.copied} files, {result.bytes / 1e6:.0f} MB, {result.skipped} already there, "
                          f"{len(result.failed)} failed, in {time.perf_counter() - began:.1f}s")

    # 3) move only: delete the shots that are completely and verifiably on the computer
    if delete_after and not result.stopped:
        members: dict[tuple[str, str], int] = {}
        for folder_name, _item, name, _size, _created, _dest in todo:
            key = _shot_key(folder_name, name)
            members[key] = members.get(key, 0) + 1
        # a shot picked into two albums is in todo twice: delete each phone file once
        whole = [list({id(it): it for it in items}.values())
                 for key, items in safe.items() if len(items) == members[key]]
        result.kept = len({id(e[1]) for e in todo}) - sum(len(items) for items in whole)
        total = sum(len(items) for items in whole)
        done = 0
        for items in whole:
            if cancelled():
                result.stopped = T("اتوقف بطلبك أثناء المسح من التليفون. كل اللي اتمسح نسخته موجودة على الكمبيوتر.")
                break
            for item in items:
                progress(T("جاري المسح من التليفون…"), done, total)
                try:
                    _delete(item)
                    result.deleted += 1
                except (pywintypes.com_error, OSError):
                    result.delete_failed += 1
                done += 1
        progress(T("جاري المسح من التليفون…"), total, total)
    return result


# -------------------------------------------------------------- albums

BAD_IN_NAMES = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def folder_name_for(title: str) -> str:
    """An album title made safe to be a Windows folder name."""
    name = BAD_IN_NAMES.sub(" ", title).strip(" .")
    return re.sub(r"\s+", " ", name)[:80] or "Album"


def _picked_month(modified: str) -> tuple[int, int] | None:
    """(year, month) the phone's picker reported for a photo, in local time."""
    from datetime import datetime

    try:
        when = datetime.fromisoformat(modified.replace("Z", "+00:00")).astimezone()
    except (ValueError, AttributeError):
        return None
    return (when.year, when.month) if when.year > 2000 else None


def _near_months(ym: tuple[int, int]) -> list[tuple[int, int]]:
    """The month itself, then its neighbours (the phone files a shot by its own clock)."""
    y, m = ym
    return [ym, (y, m - 1) if m > 1 else (y - 1, 12), (y, m + 1) if m < 12 else (y + 1, 1)]


def album_months(files: list[dict]) -> list[tuple[int, int]]:
    """The months the picked photos of an album are in, the one with most of them first."""
    count: dict[tuple[int, int], int] = {}
    for pick in files:
        month = _picked_month(pick.get("modified", ""))
        if month:
            count[month] = count.get(month, 0) + 1
    return sorted(count, key=lambda ym: -count[ym])


class Ahead:
    """Reads the phone folders of an album's months before the copy is asked for.

    The phone hands a folder's files over at about eight a second, and finding nine picked
    photos meant reading three whole months: three minutes of search for two seconds of copy
    (measured, Jan 2027). But a folder that was read once answers at once for as long as the
    phone stays plugged in, also to another thread. So the months of an album are read here,
    in the background, from the moment its names arrive, while the user is still choosing
    where to save. Only those months: the other folders of the phone are not touched.

    One folder at a time, as the phone answers no faster when asked for two."""

    def __init__(self):
        self._lock = threading.Lock()
        self._todo: list[tuple[int, int]] = []
        self._asked: set[tuple[int, int]] = set()
        self._thread: threading.Thread | None = None
        self._halt = False
        self.reading = ""  # the month being read now, in words for the screen; "" when idle
        self.timings: list[str] = []  # for the log: folder names, counts and seconds

    def add(self, months: list[tuple[int, int]]) -> None:
        """Read these months too, if they were not asked for yet."""
        with self._lock:
            new = [ym for ym in months if ym not in self._asked]
            self._asked.update(new)
            self._todo.extend(new)
            self._halt = False
            if new and self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()

    def halt(self) -> None:
        """Read no further folder. The one being read cannot be cut short: *reading* says when it is over."""
        with self._lock:
            self._halt = True
            self._todo.clear()

    def busy(self) -> bool:
        return self._thread is not None

    def _next(self) -> tuple[int, int] | None:
        with self._lock:
            if self._halt or not self._todo:
                self._thread = None  # decided under the lock, so an add() right now starts a new reader
                return None
            return self._todo.pop(0)

    def _run(self) -> None:
        import time

        try:
            phone = _phone(_shell())
            if phone is None or not is_apple(phone.Name):
                raise PhoneError("no iPhone on the cable yet")
            by_month: dict[tuple[int, int], list] = {}
            for f in _month_folders(phone):
                m = _as_month(f.Name)
                if m.year:
                    by_month.setdefault((m.year, m.month), []).append(f)
            while (ym := self._next()) is not None:
                for folder in by_month.get(ym, []):
                    if self._halt:
                        break
                    self.reading = _as_month(folder.Name).label
                    began = time.perf_counter()
                    count = folder.GetFolder.Items().Count  # asking how many makes the phone read them all
                    self.timings.append(f"read ahead {folder.Name}: {count} files in {time.perf_counter() - began:.1f}s")
                self.reading = ""
        except Exception:  # no phone, locked, unplugged: the import itself reads what it needs and says why it cannot
            with self._lock:
                self._asked.clear()  # so the next album that arrives tries again
                self._todo.clear()
                self._thread = None
        finally:
            self.reading = ""


def import_albums(albums: list[tuple[str, list[dict]]], dest: Path,
                  progress=lambda text, done, total: None, cancelled=lambda: False,
                  delete_after: bool = False) -> Result:
    """Copy the photos the phone's picker named, one folder per album under *dest*.

    *albums* is [(title, [{"name": "IMG_6528.jpeg", "modified": ISO date}, ...])].
    The picker converts photos and renames their extension, so a pick is matched
    by its number inside the folder of its month, and every file of that shot
    (original, Live Photo clip, edit, sidecar) is copied in original quality.
    delete_after makes it a move, with the same rule as import_months: a shot
    leaves the phone only when every file of it is on the computer."""
    import pywintypes

    import time

    dest = Path(dest)
    result = Result()
    started = time.perf_counter()
    phone = _phone(_shell())
    if phone is None:
        raise PhoneError(T("التليفون مش متوصل بالكابل. الأسماء وصلت، بس النسخ نفسه بييجي من الكابل: وصّله وافتح قفل الشاشة."))
    by_month: dict[tuple[int, int], list] = {}
    for f in _month_folders(phone):
        m = _as_month(f.Name)
        if m.year:
            by_month.setdefault((m.year, m.month), []).append(f)

    result.timings.append(f"list of the phone's folders: {time.perf_counter() - started:.1f}s, "
                          f"{sum(len(v) for v in by_month.values())} month folders")

    index: dict[str, dict[str, list]] = {}  # phone folder -> shot key -> [(item, name)]
    todo = []
    total = sum(len(files) for _title, files in albums)
    done = 0
    spent = {"folders": 0.0, "details": 0.0}

    def shots_of(folder) -> dict[str, list]:
        """Every file of a phone folder by its shot. The phone hands a folder's files over one
        at a time, so this is the slow step: it is done once a folder, and the screen says which."""
        if folder.Name not in index:
            progress(T("بقرا صور {0} من التليفون…").format(_as_month(folder.Name).label), done, total)
            began = time.perf_counter()
            found: dict[str, list] = {}
            items = folder.GetFolder.Items()
            count = items.Count
            for i in range(count):
                it = items.Item(i)
                if not it.IsFolder:
                    name = it.Name
                    found.setdefault(_shot_key("", name)[1], []).append((it, name))
            index[folder.Name] = found
            took = time.perf_counter() - began
            spent["folders"] += took
            result.timings.append(f"read {folder.Name}: {count} files in {took:.1f}s")
        return index[folder.Name]

    try:
        for title, files in albums:
            target = dest / folder_name_for(title)
            seen = set()
            for pick in files:
                if cancelled():
                    result.stopped = T("اتوقف بطلبك.")
                    return result
                progress(T("بدوّر على صور الألبوم على التليفون…"), done, total)
                done += 1
                key = _shot_key("", pick["name"])[1]
                month = _picked_month(pick.get("modified", ""))
                match = None
                for ym in (_near_months(month) if month else []):
                    for folder in by_month.get(ym, []):
                        if key in shots_of(folder):
                            match = folder
                            break
                    if match:
                        break
                if match is None:
                    result.unmatched.append((title, pick["name"]))
                    continue
                if (match.Name, key) in seen:
                    continue
                seen.add((match.Name, key))
                began = time.perf_counter()
                for it, name in index[match.Name][key]:  # the same item objects every time, so a move can tell repeats apart
                    todo.append((match.Name, it, name, it.ExtendedProperty("System.Size"),
                                 it.ExtendedProperty("System.DateCreated"), target))
                spent["details"] += time.perf_counter() - began
    except pywintypes.com_error:
        result.stopped = T("الاتصال بالتليفون اتقطع وهو بيدوّر على الصور. اتأكد من الكابل وإن الشاشة مفتوحة، وجرّب تاني.")
        return result
    progress(T("بدوّر على صور الألبوم على التليفون…"), total, total)
    result.timings.append(
        f"search: {total} picked, {total - len(result.unmatched)} found, {len(todo)} files to copy; "
        f"{len(index)} folders read in {spent['folders']:.1f}s, size and date of the files in {spent['details']:.1f}s, "
        f"all of the search {time.perf_counter() - started:.1f}s")
    for folder in {entry[5] for entry in todo}:
        folder.mkdir(parents=True, exist_ok=True)
    return _copy_all(todo, result, progress, cancelled, delete_after)


def list_files(progress=lambda text, done, total: None, cancelled=lambda: False) -> list[tuple[str, str, int | None]] | None:
    """(folder, file name, size) of every photo and video file on the phone; None if cancelled.
    Reading the lists is slow the first time: the phone answers one file at a time."""
    import pywintypes

    phone = _phone(_shell())
    if phone is None:
        raise PhoneError(T("التليفون مش متوصل. وصّله بالكابل وافتح قفل الشاشة."))
    folders = _month_folders(phone)
    out = []
    try:
        for n, folder in enumerate(folders):
            if cancelled():
                return None
            progress(T("بقرا قايمة ملفات التليفون ({0})…").format(_as_month(folder.Name).label), n, len(folders))
            items = folder.GetFolder.Items()
            for i in range(items.Count):
                it = items.Item(i)
                if not it.IsFolder:
                    size = it.ExtendedProperty("System.Size")
                    out.append((folder.Name, it.Name, int(size) if size else None))
    except pywintypes.com_error:
        raise PhoneError(T("الاتصال بالتليفون اتقطع وهو بيقرا قايمة الملفات. اتأكد من الكابل وإن الشاشة مفتوحة، وجرّب تاني."))
    progress(T("بقرا قايمة ملفات التليفون…"), len(folders), len(folders))
    return out

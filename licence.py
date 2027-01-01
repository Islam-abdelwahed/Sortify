"""What this copy of the program is allowed to do: the full trial, a paid plan, or the free part.

The licence server decides; this file only asks it and remembers the answer. The answer is a
*permit*: a few facts (this device, the plan, when it ends) signed by the server. It is kept on
disk and trusted while its signature holds, so the program works without a connection, and is
asked for again every so often.

What goes to the server, and nothing else: a number standing for this computer, the licence key
when there is one, and the program's version. No photo, no file name, no folder.

The server's side of it (JSON over HTTPS, POST):

    /v1/check     {device, key?, version}   -> {ok, permit, sig}       the first call of a device starts its trial
    /v1/activate  {device, key, version}    -> {ok, permit, sig}       ties the key to this device
    /v1/release   {device, key}             -> {ok, permit, sig}       frees the key's place on this device
    on refusal                              -> {ok: false, error}      one of the codes in PROBLEMS

    permit = base64 of JSON {device, plan, until, issued, check_by}    times are seconds since 1970
    sig    = base64 of the Ed25519 signature of the permit's bytes
"""
from __future__ import annotations

from lang import T

import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from organizer.faces import CACHE_DIR

VERSION = "1.0"
SERVER = ""  # https://…  Empty: no licence server yet, so nothing is locked.
PUBLIC_KEY = ""  # base64 of the server's Ed25519 public key
BUY_URL = ""  # the page that sells the plans; its link is hidden while this is empty
FILE = CACHE_DIR / "licence.json"
TIMEOUT = 8  # seconds
TRIAL_DAYS = 7  # what the server gives a new device; said in the welcome window before it answers
DEVICES = 2  # devices one key works on, as the server enforces it
RECHECK_AFTER = 24 * 3600  # ask the server again once the permit is this old
CLOCK_SLACK = 24 * 3600  # a clock may be this far off before it counts as turned back

TRIAL, YEARLY, LIFETIME, FREE = "trial", "yearly", "lifetime", "free"
PAID = (TRIAL, YEARLY, LIFETIME)
# what only the full version does, and what each is called where it is locked
FEATURES = {
    "faces": T("التعرف على الأشخاص"),
    "words": T("البحث بالكلام"),
    "smart": T("تجميع الخروجات بالوقت والشبه"),
    "auto": T("البرنامج يختار الإعدادات"),
    "backup": T("فحص النسخة الاحتياطية"),
}
PROBLEMS = {
    "unknown_key": T("المفتاح ده مش موجود. راجع الحروف والأرقام وجرّب تاني."),
    "too_many_devices": T("المفتاح ده متفعّل على أقصى عدد أجهزة. شيل التفعيل من جهاز قديم الأول."),
    "expired": T("اشتراك المفتاح ده خلص. جدّده وبعدها فعّله تاني."),
    "revoked": T("المفتاح ده اتوقف. كلّمنا لو شايف إن ده غلط."),
    "offline": T("مفيش اتصال بسيرفر التفعيل. اتأكد من النت وجرّب تاني."),
    "bad_answer": T("سيرفر التفعيل ردّ برد مش مفهوم. جرّب تاني بعد شوية."),
}


class LicenceError(Exception):
    """The server refused or could not be reached. *code* is a key of PROBLEMS."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code if code in PROBLEMS else "bad_answer"

    def __str__(self) -> str:
        return PROBLEMS[self.code]


@dataclass
class State:
    plan: str = FREE  # what applies right now
    until: float | None = None  # when the plan ends; None when it does not
    key: str = ""  # the licence key saved on this computer
    known: bool = False  # False until the server has answered once
    stale: bool = False  # a paid permit the server must confirm again before it counts
    ended: str = ""  # the plan that just ran out: TRIAL or YEARLY

    @property
    def full(self) -> bool:
        return self.plan in PAID

    @property
    def days_left(self) -> int | None:
        if self.until is None or not self.full:
            return None
        return max(0, int((self.until - time.time() + 86399) // 86400))


_device = ""

# A preview for whoever builds the program: SORTIFY_DEMO=trial | ended | yearly | lifetime shows
# it as that version would look, with no server. It is read only while there is no licence
# server, so in a released program, which has one, it opens nothing.
DEMO = "" if SERVER else os.environ.get("SORTIFY_DEMO", "").strip().lower()
if DEMO not in ("trial", "ended", "yearly", "lifetime"):
    DEMO = ""


def _demo_state() -> State:
    day = 86400
    if DEMO == "trial":
        return State(plan=TRIAL, until=time.time() + (TRIAL_DAYS - 2) * day - 60, known=True)
    if DEMO == "yearly":
        return State(plan=YEARLY, until=time.time() + 200 * day, known=True, key="DEMO-DEMO-DEMO-DEMO")
    if DEMO == "lifetime":
        return State(plan=LIFETIME, known=True, key="DEMO-DEMO-DEMO-DEMO")
    return State(plan=FREE, known=True, ended=TRIAL)


def enabled() -> bool:
    return bool(DEMO or (SERVER and PUBLIC_KEY))


def allows(feature: str) -> bool:
    """Whether a feature of FEATURES may be used now."""
    return not enabled() or state().full


def device_id() -> str:
    """A number for this computer that stays the same when the program's data is deleted.
    It is a hash, so the server never sees what Windows calls the machine."""
    global _device
    if _device:
        return _device
    raw = ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            raw = str(winreg.QueryValueEx(key, "MachineGuid")[0])
    except (ImportError, OSError):
        pass
    if not raw:  # not Windows, or the value is hidden: a number kept with the data
        raw = _read().get("device") or uuid.uuid4().hex
        _write(device=raw)
    _device = hashlib.sha256(("sortify:" + raw).encode()).hexdigest()[:32]
    return _device


def state() -> State:
    """What applies now, from the permit on disk. Never touches the network."""
    if DEMO:
        return _demo_state()
    saved = _read()
    out = State(key=saved.get("key", ""))
    permit = _verified(saved.get("permit", ""), saved.get("sig", ""))
    if permit is None:
        return out
    now = time.time()
    seen = float(saved.get("seen") or 0)
    if now > seen + 3600:
        _write(seen=now)
    out.known = True
    plan, until = permit.get("plan", FREE), permit.get("until")
    if plan not in PAID:
        return out
    if until is not None and now >= float(until):
        out.ended = plan
        return out
    if now > float(permit.get("check_by") or 0) or now < seen - CLOCK_SLACK:
        out.stale = True  # too old to trust, or the clock went backwards
        return out
    out.plan, out.until = plan, until
    return out


def due() -> bool:
    """True when the server should be asked again."""
    if DEMO or not enabled():
        return False
    saved = _read()
    permit = _verified(saved.get("permit", ""), saved.get("sig", ""))
    return permit is None or time.time() - float(permit.get("issued") or 0) > RECHECK_AFTER \
        or not state().full


def check() -> State:
    """Ask the server what applies to this computer (and the saved key) and remember it."""
    return _ask("check", _read().get("key", ""))


def activate(key: str) -> State:
    key = "".join(key.split()).upper()
    if not key:
        raise LicenceError("unknown_key")
    found = _ask("activate", key)
    _write(key=key)
    found.key = key
    return found


def release() -> State:
    """Take the key off this computer, so it can be used on another."""
    key = _read().get("key", "")
    if key:
        _ask("release", key)  # when this fails the key stays: the server still counts this computer
    _write(key="")
    return state()


def describe(found: State | None = None) -> tuple[str, str]:
    """(a headline, a line under it) for the current state, in the user's words."""
    found = found or state()
    if not enabled():
        return T("النسخة الكاملة"), T("كل المميزات مفتوحة.")
    if found.plan == LIFETIME:
        return T("النسخة الكاملة: شراء دائم"), T("كل المميزات مفتوحة، من غير تاريخ انتهاء.")
    if found.plan == YEARLY:
        return T("النسخة الكاملة: اشتراك سنوي"), T("شغّال لحد {0}. باقي {1}.").format(_day(found.until), days_text(found.days_left))
    if found.plan == TRIAL:
        return T("تجربة كاملة: باقي {0}").format(days_text(found.days_left)), \
            T("كل المميزات مفتوحة دلوقتي. بعد التجربة، المميزات اللي تحت بتتقفل والباقي يفضل شغال.")
    if found.stale:
        return T("محتاج اتصال بالنت"), T("البرنامج محتاج يتأكد من اشتراكك مرة. لحد ما يتصل، مميزات النسخة الكاملة مقفولة.")
    if not found.known:
        return T("التجربة لسه ما بدأتش"), T("اتصل بالنت مرة واحدة عشان التجربة الكاملة تبدأ. الترتيب والتنضيف شغالين من غير نت.")
    if found.key and not found.ended:  # the server no longer honours the saved key
        return T("المفتاح المحفوظ مش شغّال"), T("اشتراكه خلص أو اتوقف. جدّده أو فعّل مفتاح تاني عشان مميزات النسخة الكاملة ترجع.")
    if found.ended == YEARLY:
        return T("الاشتراك السنوي خلص"), T("جدّده عشان مميزات النسخة الكاملة ترجع. الترتيب والتنضيف لسه شغالين.")
    return T("النسخة المجانية"), T("التجربة خلصت. الترتيب والتنضيف والاستيراد شغالين، والمميزات اللي تحت محتاجة النسخة الكاملة.")


def _day(when: float | None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(when)) if when else ""


def days_text(count: int | None) -> str:
    count = count or 0
    return T("يوم واحد") if count == 1 else T("يومين") if count == 2 else T("{0} أيام").format(count) if count <= 10 else T("{0} يوم").format(count)


# ------------------------------------------------------------------ the server
def _ask(what: str, key: str) -> State:
    if DEMO:
        raise LicenceError("offline")  # a preview has no server to ask
    body = {"device": device_id(), "version": VERSION}
    if key:
        body["key"] = key
    request = urllib.request.Request(f"{SERVER.rstrip('/')}/v1/{what}", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "User-Agent": "Sortify/" + VERSION})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
            raw = reply.read(65536)
    except urllib.error.HTTPError as error:  # a refusal comes with its reason in the body
        raw = error.read(65536)
    except (OSError, ValueError):
        raise LicenceError("offline") from None
    try:
        answer = json.loads(raw)
    except ValueError:
        raise LicenceError("bad_answer") from None
    if not isinstance(answer, dict):
        raise LicenceError("bad_answer")
    if not answer.get("ok"):
        raise LicenceError(str(answer.get("error") or "bad_answer"))
    permit, sig = str(answer.get("permit") or ""), str(answer.get("sig") or "")
    if _verified(permit, sig) is None:
        raise LicenceError("bad_answer")  # not signed by our server, or for another computer
    _write(permit=permit, sig=sig, seen=time.time())
    return state()


def _verified(permit: str, sig: str) -> dict | None:
    """The permit's facts when the server signed them for this computer, else None."""
    if not permit or not sig or not PUBLIC_KEY:
        return None
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        raw = base64.b64decode(permit, validate=True)
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY)).verify(base64.b64decode(sig), raw)
        except InvalidSignature:
            return None
        facts = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(facts, dict) or facts.get("device") != device_id():
        return None
    return facts


# ------------------------------------------------------------------ the file
def _read() -> dict:
    try:
        saved = json.loads(Path(FILE).read_text("utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(**changes) -> None:
    saved = _read()
    saved.update(changes)
    try:
        path = Path(FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(saved), "utf-8")
        tmp.replace(path)
    except OSError:
        pass

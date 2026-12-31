"""Count the people in a photo by detecting faces (OpenCV YuNet, runs on CPU).

Raw detections are cached on disk, so re-running an analysis, or changing
the thresholds, does not decode the photos again. Photos are only read.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ffmpeg prints AAC warnings for some phone videos. They are not useful here.
os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")

import cv2
import numpy as np

if hasattr(cv2, "setLogLevel"):
    cv2.setLogLevel(0)
from PIL import Image, ImageOps

from . import scan as _scan  # also registers the HEIC opener
from app_paths import app_root

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
CACHE_DIR = app_root()
THUMB_DIR = CACHE_DIR / "thumbs"
CACHE_FILE = CACHE_DIR / "faces.json"
CACHE_VERSION = 4
REC_MODEL = Path(__file__).parent / "models" / "face_recognition_sface_2021dec.onnx"
ME_FILE = CACHE_DIR / "me.json"
ME_PICTURE = CACHE_DIR / "me.jpg"  # the face the user picked, shown back to them

DETECT_SIDE = 1280  # longest side fed to the detector
THUMB_SIDE = 256
SCORE_MIN = 0.85  # detector confidence
# Night shots and harsh flash often land a little under the strict score.
# Those faces still count when the strict pass found nobody, or as a companion
# next to a clear face.
SCORE_SOFT = 0.70
# A face counts as a "person in the photo" if it is big enough on its own and
# not tiny next to the main face (which filters strangers in the background).
MIN_FACE_FRAC = 0.035  # face height / image short side
MIN_FACE_SOFT = 0.03
MIN_REL_TO_LARGEST = 0.35
MAX_PRINTS = 6  # face prints kept per photo (largest faces first)
# Two SFace prints of the same person usually have cosine similarity above
# ~0.36. Matching against an average of many prints is more stable, so the
# bar there can sit a little higher.
SAME_PERSON = 0.36
IS_ME = 0.40

_local = threading.local()


def _detector():
    det = getattr(_local, "det", None)
    if det is None:
        det = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), 0.6, 0.3, 5000)
        _local.det = det
    return det


def _recognizer():
    rec = getattr(_local, "rec", None)
    if rec is None:
        rec = cv2.FaceRecognizerSF.create(str(REC_MODEL), "")
        _local.rec = rec
    return rec


def file_id(path: Path) -> str:
    st = path.stat()
    raw = f"{path.resolve()}|{st.st_size}|{int(st.st_mtime)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def thumb_path(path: Path) -> Path:
    return THUMB_DIR / f"{file_id(path)}.jpg"


FACE_DIR = THUMB_DIR / "faces"


def face_crop_path(path: Path, n: int) -> Path:
    """Small picture of the n-th face (largest first) found in a photo."""
    return FACE_DIR / f"{file_id(path)}_{n}.jpg"


def detect(path: Path) -> list[list] | None:
    """Return faces as [height_frac, score, print] rows, largest first, or
    None if unreadable. *print* is a 128-number face signature used to tell
    people apart; it is only present for the larger, confident faces."""
    try:
        if path.suffix.lower() in _scan.VIDEO_EXTS:
            im = _video_frame(path)
            if im is None:
                return None
        else:
            with Image.open(path) as src:
                src.draft("RGB", (DETECT_SIDE, DETECT_SIDE))  # fast path for JPEG
                im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((DETECT_SIDE, DETECT_SIDE))
        rgb = np.ascontiguousarray(np.asarray(im))
        thumb = im.copy()
        thumb.thumbnail((THUMB_SIDE, THUMB_SIDE))
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        thumb.save(thumb_path(path), "JPEG", quality=80)
    except Exception:
        return None

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    faces = _faces_in(bgr, path)
    if count_people(faces) == 0:
        boosted = _brighter(bgr)
        again = _faces_in(boosted, path)
        if count_people(again) > count_people(faces):
            faces = again
    return faces


def _brighter(bgr: np.ndarray) -> np.ndarray:
    """Lift dark faces so a night photo can still be read."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    light = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(light)
    return cv2.cvtColor(cv2.merge((light, a, b)), cv2.COLOR_LAB2BGR)


def _faces_in(bgr: np.ndarray, path: Path) -> list[list]:
    h, w = bgr.shape[:2]
    det = _detector()
    det.setInputSize((w, h))
    _, found = det.detect(bgr)
    short = min(w, h)
    faces = []
    if found is not None:
        rows = sorted(found, key=lambda r: -float(r[3]))
        for n, row in enumerate(rows):
            face = [round(float(row[3]) / short, 4), round(float(row[14]), 3)]
            if n < MAX_PRINTS and face[1] >= SCORE_SOFT and face[0] >= MIN_FACE_SOFT:
                try:
                    rec = _recognizer()
                    crop = rec.alignCrop(bgr, row)
                    vec = rec.feature(crop).flatten()
                    vec = vec / (float(np.linalg.norm(vec)) or 1.0)
                    face.append([round(float(x), 4) for x in vec])
                    FACE_DIR.mkdir(parents=True, exist_ok=True)
                    cv2.imencode(".jpg", crop)[1].tofile(str(face_crop_path(path, n)))
                except (cv2.error, OSError):
                    pass
            faces.append(face)
    return faces


def _video_frame(path: Path) -> Image.Image | None:
    """One frame from about a third of the way into the clip."""
    cap = cv2.VideoCapture(str(path))
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total > 3:
            cap.set(cv2.CAP_PROP_POS_FRAMES, total // 3)
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok:
            return None
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    finally:
        cap.release()


def counted_rows(faces: list[list] | None) -> list[list]:
    """Faces that count as people in the photo, largest first."""
    if not faces:
        return []
    usable = [f for f in faces if len(f) >= 2 and f[1] >= SCORE_SOFT and f[0] >= MIN_FACE_SOFT]
    if not usable:
        return []
    strict = [f for f in usable if f[1] >= SCORE_MIN and f[0] >= MIN_FACE_FRAC]
    if strict:
        biggest_strict = max(f[0] for f in strict)
        pool = [f for f in usable
                if (f[1] >= SCORE_MIN and f[0] >= MIN_FACE_FRAC)
                or f[0] >= biggest_strict * MIN_REL_TO_LARGEST]
    else:
        pool = usable
    biggest = max(f[0] for f in pool)
    return [f for f in pool if f[0] >= biggest * MIN_REL_TO_LARGEST]


def count_people(faces: list[list[float]] | None) -> int:
    return len(counted_rows(faces))


# ------------------------------------------------------------ who is "me"

def main_print(faces: list[list] | None) -> np.ndarray | None:
    """Face print of the main (largest counted) person in a photo."""
    for f in counted_rows(faces):  # rows are stored largest first
        return np.asarray(f[2], dtype=np.float32) if len(f) > 2 else None
    return None


def _unit(v: np.ndarray) -> np.ndarray:
    return v / (float(np.linalg.norm(v)) or 1.0)


def guess_owner(prints: list[np.ndarray]) -> np.ndarray | None:
    """The person who appears most often alone is taken to be the owner.
    Returns an averaged face print, or None when there is too little to go on."""
    if len(prints) < 5:
        return None
    m = np.stack(prints)
    sim = m @ m.T
    seed = int(np.argmax((sim >= SAME_PERSON).sum(axis=1)))
    centre = _unit(m[sim[seed] >= SAME_PERSON].mean(axis=0))
    for _ in range(3):  # settle on the middle of that person's photos
        near = m[m @ centre >= IS_ME]
        if len(near) < 3:
            break
        centre = _unit(near.mean(axis=0))
    return centre


def is_me(print_: np.ndarray | None, me: np.ndarray | None) -> bool:
    return print_ is not None and me is not None and float(print_ @ me) >= IS_ME


def face_from_photo(path: Path) -> tuple[np.ndarray, np.ndarray] | None:
    """(face print, cropped face picture) of the biggest face in a photo the
    user says is of themselves, or None if no clear face is found."""
    try:
        with Image.open(path) as src:
            im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((DETECT_SIDE, DETECT_SIDE))
        bgr = cv2.cvtColor(np.ascontiguousarray(np.asarray(im)), cv2.COLOR_RGB2BGR)
        det = _detector()
        det.setInputSize((bgr.shape[1], bgr.shape[0]))
        _, found = det.detect(bgr)
        if found is None:
            return None
        rows = [r for r in found if float(r[14]) >= SCORE_MIN]
        if not rows:
            return None
        row = max(rows, key=lambda r: float(r[3]))
        rec = _recognizer()
        crop = rec.alignCrop(bgr, row)
        return _unit(rec.feature(crop).flatten().astype(np.float32)), crop
    except Exception:
        return None


def set_me_from_photos(paths: list[Path]) -> dict:
    """Make the given photos the definition of "me".

    Returns {"used": n, "no_face": [paths], "odd": [paths]} where *odd* are
    photos whose face does not look like the others (probably someone else,
    or a photo with a second person closer to the camera); they are left out."""
    got, no_face = [], []
    for p in paths:
        r = face_from_photo(Path(p))
        if r is None:
            no_face.append(Path(p))
        else:
            got.append((Path(p), r[0], r[1]))
    odd = []
    if len(got) >= 3:  # keep the faces that agree with most of the others
        m = np.stack([g[1] for g in got])
        agree = ((m @ m.T) >= SAME_PERSON).sum(axis=1) - 1
        keep = agree >= (len(got) - 1) / 2
        odd = [g[0] for g, k in zip(got, keep) if not k]
        got = [g for g, k in zip(got, keep) if k]
    elif len(got) == 2 and float(got[0][1] @ got[1][1]) < SAME_PERSON:
        return {"used": 0, "no_face": no_face, "odd": [g[0] for g in got]}
    if got:
        save_me_refs([g[1] for g in got])
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cv2.imencode(".jpg", got[0][2])[1].tofile(str(ME_PICTURE))
    return {"used": len(got), "no_face": no_face, "odd": odd}


def clear_me() -> None:
    save_me_refs([])
    ME_PICTURE.unlink(missing_ok=True)


def load_me_refs() -> list[np.ndarray]:
    try:
        return [np.asarray(v, dtype=np.float32) for v in json.loads(ME_FILE.read_text("utf-8"))]
    except (OSError, ValueError):
        return []


def save_me_refs(refs: list[np.ndarray]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ME_FILE.write_text(json.dumps([[round(float(x), 4) for x in r] for r in refs]), "utf-8")


def owner_print(prints: list[np.ndarray]) -> np.ndarray | None:
    """Reference photos picked by the user win; otherwise guess."""
    refs = load_me_refs()
    if not refs:
        return guess_owner(prints)
    centre = _unit(np.stack(refs).mean(axis=0))
    if prints:  # widen from the few picked photos to that person's whole set
        m = np.stack(prints)
        near = m[m @ centre >= IS_ME]
        if len(near) >= 3:
            centre = _unit(np.concatenate([near, np.stack(refs)]).mean(axis=0))
    return centre


class FaceCache:
    def __init__(self, file: Path = CACHE_FILE):
        self.file = file
        self.data: dict[str, list | None] = {}
        try:
            blob = json.loads(file.read_text("utf-8"))
            if blob.get("version") == CACHE_VERSION:
                self.data = blob["faces"]
        except (OSError, ValueError, KeyError):
            pass

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": CACHE_VERSION, "faces": self.data}), "utf-8")
        os.replace(tmp, self.file)


def detect_many(paths: list[Path], progress=None, cancelled=None, refresh: bool = False) -> dict[Path, list | None]:
    """Detect faces in many photos, using and updating the cache.

    *refresh* reads the photos again even when a previous result is cached,
    so a new scan is not stuck with an old miss.
    """
    cache = FaceCache()
    ids = {p: file_id(p) for p in paths}
    out = {} if refresh else {
        p: cache.data[i] for p, i in ids.items() if i in cache.data and thumb_path(p).exists()
    }
    todo = [p for p in paths if p not in out]
    done = len(out)
    if progress:
        progress(done, len(paths))
    if todo:
        workers = max(1, min(6, (os.cpu_count() or 2) - 1))
        with ThreadPoolExecutor(workers) as pool:
            for n, (p, faces) in enumerate(zip(todo, pool.map(detect, todo)), 1):
                out[p] = faces
                cache.data[ids[p]] = faces
                done += 1
                if progress:
                    progress(done, len(paths))
                if n % 200 == 0:
                    cache.save()
                if cancelled and cancelled():
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
        cache.save()
    return out

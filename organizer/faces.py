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

import cv2

# OpenCV 5 warns, once per model, that it ignores the "target" its own face classes ask for
# (the processor, which is what is used anyway). Real failures are still raised as errors.
cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
import numpy as np
from PIL import Image, ImageOps

from . import scan as _scan  # also registers the HEIC opener

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
CACHE_DIR = Path.home() / ".sortify"
THUMB_DIR = CACHE_DIR / "thumbs"
CACHE_FILE = CACHE_DIR / "faces.json"
CACHE_VERSION = 3
REC_MODEL = Path(__file__).parent / "models" / "face_recognition_sface_2021dec.onnx"
ME_FILE = CACHE_DIR / "me.json"
ME_PICTURE = CACHE_DIR / "me.jpg"  # the face the user picked, shown back to them

DETECT_SIDE = 1280  # longest side fed to the detector
THUMB_SIDE = 256
SCORE_MIN = 0.85  # detector confidence
# A face counts as a "person in the photo" if it is big enough on its own and
# not tiny next to the main face (which filters strangers in the background).
MIN_FACE_FRAC = 0.035  # face height / image short side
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


def _picture(path: Path):
    """The photo (or a frame of the video) at the size faces are looked for in. Read the same
    way every time, so the faces found in it come in the same order."""
    if path.suffix.lower() in _scan.VIDEO_EXTS:
        im = _video_frame(path)
        if im is None:
            return None
    else:
        with Image.open(path) as src:
            src.draft("RGB", (DETECT_SIDE, DETECT_SIDE))  # fast path for JPEG
            im = ImageOps.exif_transpose(src).convert("RGB")
    im.thumbnail((DETECT_SIDE, DETECT_SIDE))
    return im


def _face_rows(bgr):
    """The faces in a picture, largest first."""
    det = _detector()
    det.setInputSize((bgr.shape[1], bgr.shape[0]))
    _, found = det.detect(bgr)
    return [] if found is None else sorted(found, key=lambda r: -float(r[3]))


def make_face_crop(path: Path, n: int) -> Path | None:
    """Cut face *n* of a photo out (numbered as detect() numbers them) and keep the picture.
    Reading faces keeps no pictures of them: one is cut when a person needs a face to be
    shown by, which is one per person and not one per face per photo."""
    try:
        dest = face_crop_path(path, n)
        if dest.is_file():
            return dest
        im = _picture(path)
        if im is None:
            return None
        bgr = cv2.cvtColor(np.ascontiguousarray(np.asarray(im)), cv2.COLOR_RGB2BGR)
        rows = _face_rows(bgr)
        if n >= len(rows):
            return None
        crop = _recognizer().alignCrop(bgr, rows[n])
        FACE_DIR.mkdir(parents=True, exist_ok=True)
        cv2.imencode(".jpg", crop)[1].tofile(str(dest))
        return dest
    except Exception:
        return None


def detect(path: Path) -> list[list] | None:
    """Return faces as [height_frac, score, print] rows, largest first, or
    None if unreadable. *print* is a 128-number face signature used to tell
    people apart; it is only present for the larger, confident faces."""
    try:
        im = _picture(path)
        if im is None:
            return None
        rgb = np.ascontiguousarray(np.asarray(im))
        thumb = im.copy()
        thumb.thumbnail((THUMB_SIDE, THUMB_SIDE))
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        thumb.save(thumb_path(path), "JPEG", quality=80)
    except Exception:
        return None

    h, w = rgb.shape[:2]
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    short = min(w, h)
    faces = []
    for n, row in enumerate(_face_rows(bgr)):
        face = [round(float(row[3]) / short, 4), round(float(row[14]), 3)]
        if n < MAX_PRINTS and face[1] >= SCORE_MIN and face[0] >= MIN_FACE_FRAC:
            try:
                rec = _recognizer()
                crop = rec.alignCrop(bgr, row)
                vec = rec.feature(crop).flatten()
                vec = vec / (float(np.linalg.norm(vec)) or 1.0)
                face.append([round(float(x), 4) for x in vec])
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
    """The faces that count as people in the photo (clear, and not tiny next to the main one)."""
    good = [f for f in faces or [] if f[1] >= SCORE_MIN and f[0] >= MIN_FACE_FRAC]
    if not good:
        return []
    biggest = max(f[0] for f in good)
    return [f for f in good if f[0] >= biggest * MIN_REL_TO_LARGEST]


def count_people(faces: list[list[float]] | None) -> int:
    return len(counted_rows(faces))


# ------------------------------------------------------------ who is "me"

def main_print(faces: list[list] | None) -> np.ndarray | None:
    """Face print of the main (largest counted) person in a photo."""
    for f in faces or []:  # rows are stored largest first
        if f[1] >= SCORE_MIN and f[0] >= MIN_FACE_FRAC:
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


def detect_many(paths: list[Path], progress=None, cancelled=None) -> dict[Path, list | None]:
    """Detect faces in many photos, using and updating the cache."""
    cache = FaceCache()
    ids = {p: file_id(p) for p in paths}
    out = {p: cache.data[i] for p, i in ids.items() if i in cache.data and thumb_path(p).exists()}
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

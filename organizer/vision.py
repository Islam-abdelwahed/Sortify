"""Understanding what is in a photo, and matching photos to words.

One model (SigLIP 2, base, 256 px, Apache 2.0) turns a photo into a list of
numbers and a sentence into a list of numbers of the same kind; a photo and a
sentence that mean the same thing end up close together. It runs on this
computer with ONNX Runtime. Arabic and English are both understood.

The model is big, so it is not shipped with the program: it is downloaded
once into the user's cache folder, in two parts. The *image* part is enough
to recognise scenery when sorting; the *text* part is needed for searching
by typed words.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import faces

MODEL_DIR = faces.CACHE_DIR / "models" / "siglip2-base-256"
SOURCE = "https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/resolve/main/"
# part -> [(file name, address under SOURCE, size in bytes, sha256)]
PARTS = {
    "images": [
        ("vision_model_fp16.onnx", "onnx/vision_model_fp16.onnx", 186131676,
         "fe9ad8020a6d3d98d394c9be8f07064066135fc2f87ec11692de0b677c0ac4db"),
    ],
    "text": [
        ("text_model_fp16.onnx", "onnx/text_model_fp16.onnx", 564862230,
         "80954edffdc689599e5d5bc6a1738380bc9e8139a18e5c8892485f248b6b4890"),
        ("tokenizer.json", "tokenizer.json", 34363039,
         "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322"),
    ],
}
SIDE = 256
WORDS = 64  # the model reads this many word pieces at most
SIZE = 768  # numbers per photo / per sentence

VEC_FILE = faces.CACHE_DIR / "vision.npy"
IDS_FILE = faces.CACHE_DIR / "vision.json"
CACHE_VERSION = 1

_lock = threading.Lock()
_sessions: dict[str, object] = {}
_tokenizer = None
_text_cache: dict[str, np.ndarray] = {}


class ModelMissing(RuntimeError):
    """The part of the model that is needed has not been downloaded yet."""


# ------------------------------------------------------------- the files
def _files(parts) -> list[tuple]:
    return [f for part in parts for f in PARTS[part]]


def ready(*parts: str) -> bool:
    """True if every file of these parts (default: all) is in place."""
    for name, _addr, size, _sha in _files(parts or PARTS):
        try:
            if (MODEL_DIR / name).stat().st_size != size:
                return False
        except OSError:
            return False
    return True


def missing_bytes(*parts: str) -> int:
    """How much is left to download for these parts (default: all)."""
    left = 0
    for name, _addr, size, _sha in _files(parts or PARTS):
        try:
            have = (MODEL_DIR / name).stat().st_size
        except OSError:
            have = 0
        if have != size:
            try:
                have = (MODEL_DIR / (name + ".part")).stat().st_size
            except OSError:
                have = 0
            left += max(size - have, 0)
    return left


TRIES = 8  # a dropped connection is retried this many times in a row, each time from where it stopped


def download(parts=None, progress=None, cancelled=None) -> bool:
    """Fetch the missing files. A download that was cut off, now or in an
    earlier run, carries on from where it stopped. Returns False if it was
    cancelled; raises OSError if the connection keeps failing."""
    todo = [f for f in _files(parts or PARTS) if not ready_file(f)]
    total = sum(f[2] for f in todo)
    done = 0
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name, addr, size, sha in todo:
        part = MODEL_DIR / (name + ".part")
        failures = 0
        while True:
            have = part.stat().st_size if part.exists() else 0
            if have > size:
                part.unlink()
                have = 0
            if have == size:
                break
            try:
                got = _fetch(SOURCE + addr, part, have, lambda n: progress and progress(done + n, total), cancelled)
            except (OSError, http.client.HTTPException) as err:  # URLError and timeouts are OSErrors
                got = part.stat().st_size if part.exists() else 0
                failures = 0 if got > have else failures + 1  # it moved forward: not stuck
                if failures >= TRIES:
                    raise OSError(f"Could not download {name}: the connection kept dropping ({err}). "
                                  "Check the internet and try again; it will carry on from where it stopped.") from err
                time.sleep(min(2 * failures, 10))
                continue
            if got is None:
                return False
        if _sha256(part) != sha:
            part.unlink()
            raise OSError(f"The downloaded file {name} arrived damaged. Try again.")
        os.replace(part, MODEL_DIR / name)
        done += size
        if progress:
            progress(done, total)
    return True


def _fetch(url: str, part: Path, have: int, moved, cancelled) -> int | None:
    """Append to *part* from byte *have* on. Returns the size reached, or None if cancelled."""
    req = urllib.request.Request(url, headers={"User-Agent": "photo-organizer"})
    if have:
        req.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(req, timeout=60) as resp:
        if have and resp.status != 206:  # the server sent the whole file again
            have = 0
        with open(part, "ab" if have else "wb") as out:
            while True:
                if cancelled and cancelled():
                    return None
                block = resp.read(1 << 18)
                if not block:
                    return have
                out.write(block)
                have += len(block)
                moved(have)


def ready_file(f: tuple) -> bool:
    try:
        return (MODEL_DIR / f[0]).stat().st_size == f[2]
    except OSError:
        return False


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _session(name: str, part: str):
    with _lock:
        if name not in _sessions:
            if not ready(part):
                raise ModelMissing(part)
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.log_severity_level = 3
            _sessions[name] = ort.InferenceSession(str(MODEL_DIR / name), opts, providers=["CPUExecutionProvider"])
        return _sessions[name]


def unload() -> None:
    """Give the memory back (the models take a few hundred MB while loaded)."""
    global _tokenizer
    with _lock:
        _sessions.clear()
        _tokenizer = None


# ----------------------------------------------------------------- text
def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float32)
    return v / (float(np.linalg.norm(v)) or 1.0)


def _word_ids(text: str) -> list[int]:
    global _tokenizer
    with _lock:
        if _tokenizer is None:
            if not ready("text"):
                raise ModelMissing("text")
            from tokenizers import Tokenizer

            tok = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
            _tokenizer = tok.compile() if hasattr(tok, "compile") else tok
        tok = _tokenizer
    pad = tok.token_to_id("<pad>") or 0
    got = tok.encode(text.lower(), add_special_tokens=True)  # the model was trained on lower-case text
    ids = [int(i) for i in getattr(got, "ids", got) if i != pad][:WORDS]
    return ids + [pad] * (WORDS - len(ids))


def embed_text(text: str) -> np.ndarray:
    """The numbers for a word or a sentence (length 1)."""
    text = " ".join(text.split())
    if text not in _text_cache:
        sess = _session("text_model_fp16.onnx", "text")
        out = sess.run(["pooler_output"], {"input_ids": np.array([_word_ids(text)], np.int64)})[0][0]
        _text_cache[text] = _unit(out)
    return _text_cache[text]


# --------------------------------------------------------------- photos
def ensure_thumb(path: Path) -> Path | None:
    """The small copy of a photo the program keeps; made now if it is not there."""
    thumb = faces.thumb_path(path)
    if thumb.exists():
        return thumb
    try:
        with Image.open(path) as src:
            src.draft("RGB", (faces.THUMB_SIDE * 2, faces.THUMB_SIDE * 2))
            im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((faces.THUMB_SIDE, faces.THUMB_SIDE))
        thumb.parent.mkdir(parents=True, exist_ok=True)
        im.save(thumb, "JPEG", quality=80)
        return thumb
    except Exception:
        return None


def _pixels(thumb: Path) -> np.ndarray | None:
    try:
        with Image.open(thumb) as im:
            im = im.convert("RGB").resize((SIDE, SIDE), Image.BILINEAR)
    except Exception:
        return None
    return ((np.asarray(im, np.float32) / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)


class _Store:
    """Photo numbers kept on disk: one row per photo, found by the photo's id."""

    def __init__(self):
        self.rows: dict[str, int] = {}
        self.data = np.zeros((0, SIZE), np.float16)
        try:
            blob = json.loads(IDS_FILE.read_text("utf-8"))
            data = np.load(VEC_FILE)
            if blob.get("version") == CACHE_VERSION and data.shape == (len(blob["ids"]), SIZE):
                self.rows = {fid: n for n, fid in enumerate(blob["ids"])}
                self.data = data
        except (OSError, ValueError, KeyError):
            pass
        self.fresh: list[tuple[str, np.ndarray]] = []

    def get(self, fid: str) -> np.ndarray | None:
        n = self.rows.get(fid)
        return None if n is None else self.data[n].astype(np.float32)

    def add(self, fid: str, vec: np.ndarray) -> None:
        self.fresh.append((fid, vec.astype(np.float16)))

    def save(self) -> None:
        if not self.fresh:
            return
        self.data = np.concatenate([self.data, np.stack([v for _f, v in self.fresh])])
        for fid, _v in self.fresh:
            self.rows[fid] = len(self.rows)
        self.fresh = []
        VEC_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = VEC_FILE.with_suffix(".tmp.npy")
        np.save(tmp, self.data)
        os.replace(tmp, VEC_FILE)
        ids = sorted(self.rows, key=self.rows.get)
        tmp = IDS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": CACHE_VERSION, "ids": ids}), "utf-8")
        os.replace(tmp, IDS_FILE)


def embed_images(paths: list[Path], progress=None, cancelled=None, batch: int = 8) -> dict[Path, np.ndarray | None]:
    """The numbers for each photo (length 1), using and updating the cache.
    Photos that cannot be read map to None."""
    store = _Store()
    out: dict[Path, np.ndarray | None] = {}
    todo: list[tuple[Path, str]] = []
    for p in paths:
        try:
            fid = faces.file_id(p)
        except OSError:
            out[p] = None
            continue
        vec = store.get(fid)
        if vec is None:
            todo.append((p, fid))
        else:
            out[p] = vec
    done = len(paths) - len(todo)
    if progress:
        progress(done, len(paths))
    if not todo:
        return out
    sess = _session("vision_model_fp16.onnx", "images")
    for start in range(0, len(todo), batch):
        if cancelled and cancelled():
            break
        chunk = todo[start:start + batch]
        good, pixels = [], []
        for p, fid in chunk:
            thumb = ensure_thumb(p)
            px = _pixels(thumb) if thumb else None
            if px is None:
                out[p] = None
            else:
                good.append((p, fid))
                pixels.append(px)
        if good:
            vecs = sess.run(["pooler_output"], {"pixel_values": np.stack(pixels)})[0]
            for (p, fid), v in zip(good, vecs):
                v = _unit(v)
                out[p] = v
                store.add(fid, v)
        done += len(chunk)
        if progress:
            progress(done, len(paths))
        if (start // batch) % 25 == 24:
            store.save()
    store.save()
    return out

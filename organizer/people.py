"""Group the faces found in a folder into people, and search photos by them.

Everything stays on this computer: face prints and the names the user gives
are kept in ~/.sortify.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import faces

NAMES_FILE = faces.CACHE_DIR / "people.json"
JOIN = 0.45  # a face joins a person when this similar to their average face
MERGE = 0.55  # two groups this similar are the same person


@dataclass
class Face:
    path: Path
    n: int  # index of the face inside its photo (largest first)
    vec: np.ndarray
    size: float  # face height / photo short side

    @property
    def crop(self) -> Path:
        return faces.face_crop_path(self.path, self.n)

    def has_crop(self) -> bool:
        """Whether this face's picture is there (it is not, too, when the photo itself is gone)."""
        try:
            return self.crop.is_file()
        except OSError:
            return False


@dataclass
class Person:
    faces: list[Face]
    centre: np.ndarray
    name: str = ""
    cover: Face | None = None
    photos: set[Path] = field(default_factory=set)


def _unit(v: np.ndarray) -> np.ndarray:
    return v / (float(np.linalg.norm(v)) or 1.0)


def collect(face_data: dict[Path, list | None]) -> list[Face]:
    out = []
    for path, rows in face_data.items():
        for n, row in enumerate(rows or []):
            if len(row) > 2:
                out.append(Face(path, n, np.asarray(row[2], dtype=np.float32), row[0]))
    return out


def load_names() -> list[tuple[str, np.ndarray]]:
    try:
        return [(d["name"], np.asarray(d["print"], dtype=np.float32))
                for d in json.loads(NAMES_FILE.read_text("utf-8"))]
    except (OSError, ValueError, KeyError):
        return []


def save_name(name: str, centre: np.ndarray) -> None:
    """Remember that the face *centre* is called *name* ("" forgets it)."""
    known = [(n, v) for n, v in load_names() if float(v @ centre) < MERGE]
    if name:
        known.append((name, centre))
    faces.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    NAMES_FILE.write_text(json.dumps(
        [{"name": n, "print": [round(float(x), 4) for x in v]} for n, v in known], ensure_ascii=False), "utf-8")


def forget_name(name: str) -> None:
    """Drop every face saved under *name*."""
    known = [(n, v) for n, v in load_names() if n != name]
    NAMES_FILE.write_text(json.dumps(
        [{"name": n, "print": [round(float(x), 4) for x in v]} for n, v in known], ensure_ascii=False), "utf-8")


def make_covers(persons: list[Person], least: int = 1, progress=None, cancelled=None) -> int:
    """Cut the face each person is shown by, for the people seen in at least *least* photos
    and the named ones, where it is not there yet. Returns how many were cut."""
    todo = [p for p in persons if p.cover is not None and (p.name or len(p.photos) >= least)
            and not p.cover.has_crop()]
    made = 0
    for n, person in enumerate(todo, 1):
        if cancelled and cancelled():
            break
        made += faces.make_face_crop(person.cover.path, person.cover.n) is not None
        if progress:
            progress(n, len(todo))
    return made


def cluster(all_faces: list[Face]) -> list[Person]:
    """People, most photographed first."""
    if not all_faces:
        return []
    m = np.stack([f.vec for f in all_faces])
    # Start from the clearest (largest) faces so each person's average is
    # built on good shots, then let every face settle on its closest person.
    order = np.argsort([-f.size for f in all_faces])
    centres: list[np.ndarray] = []
    sums: list[np.ndarray] = []
    label = np.full(len(all_faces), -1)
    for i in order:
        if centres:
            sims = np.stack(centres) @ m[i]
            j = int(np.argmax(sims))
            if sims[j] >= JOIN:
                label[i] = j
                sums[j] = sums[j] + m[i]
                centres[j] = _unit(sums[j])
                continue
        label[i] = len(centres)
        centres.append(m[i].copy())
        sums.append(m[i].copy())

    for _ in range(3):
        c = np.stack(centres)
        # merge groups that turned out to be the same person
        parent = list(range(len(c)))

        def root(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        close = np.argwhere(np.triu(c @ c.T >= MERGE, 1))
        for a, b in close:
            parent[root(int(a))] = root(int(b))
        label = np.array([root(int(k)) for k in label])
        ids = sorted(set(label.tolist()))
        centres = [_unit(m[label == k].mean(axis=0)) for k in ids]
        c = np.stack(centres)
        sims = m @ c.T
        best = sims.argmax(axis=1)
        strong = sims[np.arange(len(m)), best] >= JOIN
        remap = {k: n for n, k in enumerate(ids)}
        label = np.array([best[i] if strong[i] else remap[int(label[i])] for i in range(len(m))])
        ids = sorted(set(label.tolist()))
        centres = [_unit(m[label == k].mean(axis=0)) for k in ids]
        label = np.array([ids.index(int(k)) for k in label])

    people = []
    for k, centre in enumerate(centres):
        members = [all_faces[i] for i in np.nonzero(label == k)[0]]
        if not members:
            continue
        sizes = sorted(f.size for f in members)
        decent = [f for f in members if f.size >= sizes[len(sizes) // 2]]
        cover = max(decent, key=lambda f: float(f.vec @ centre))
        people.append(Person(members, centre, cover=cover, photos={f.path for f in members}))

    # names given before; people given the same name are one person
    known = load_names()
    me = faces.load_me_refs()
    if me:
        known.append(("أنا", _unit(np.stack(me).mean(axis=0))))
    named: dict[str, Person] = {}
    out = []
    for p in people:
        for name, vec in known:
            if float(vec @ p.centre) >= MERGE:
                p.name = name
                break
        if p.name and p.name in named:
            q = named[p.name]
            q.faces += p.faces
            q.photos |= p.photos
            q.centre = _unit(np.stack([f.vec for f in q.faces]).mean(axis=0))
            continue
        if p.name:
            named[p.name] = p
        out.append(p)
    out.sort(key=lambda p: -len(p.photos))
    return out


def search(chosen: list[Person], together: bool, face_data: dict[Path, list | None],
           nobody_else: bool = False) -> list[Path]:
    """Photos showing all of *chosen* (together) or any of them."""
    if not chosen:
        return []
    sets = [p.photos for p in chosen]
    found = set.intersection(*sets) if together else set.union(*sets)
    if nobody_else:
        found = {p for p in found if faces.count_people(face_data.get(p)) <= len(chosen)}
    return sorted(found)

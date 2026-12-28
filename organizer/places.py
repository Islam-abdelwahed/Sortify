"""Offline place names: the nearest city to a GPS point.

Uses the city list bundled with the geonamescache package (GeoNames data,
CC BY 4.0). Nothing is sent anywhere."""

from __future__ import annotations

import math
import unicodedata

import numpy as np

MAX_KM = 40.0  # further than this from any listed city: no name
BIG_CITY_KM = 20.0  # within this of a bigger city, the bigger one names the place (a district of Cairo is "Cairo")

_cities: tuple[np.ndarray, np.ndarray, list[str], np.ndarray] | None = None


def _plain(name: str) -> str:
    """Latin letters without accents, so the name is easy to type and search for."""
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c) and c not in "‘’ʻʿʾ")


def _load():
    global _cities
    if _cities is None:
        try:
            import geonamescache

            rows = list(geonamescache.GeonamesCache().get_cities().values())
        except Exception:  # the list is optional: without it outings keep their date-only names
            rows = []
        lat = np.radians(np.array([float(r["latitude"]) for r in rows], dtype=np.float64))
        lon = np.radians(np.array([float(r["longitude"]) for r in rows], dtype=np.float64))
        people = np.array([float(r.get("population") or 0) for r in rows], dtype=np.float64)
        _cities = (lat, lon, [_plain(r["name"]) for r in rows], people)
    return _cities


def nearest_city(lat: float, lon: float) -> str | None:
    lats, lons, names, people = _load()
    if not names:
        return None
    la, lo = math.radians(lat), math.radians(lon)
    h = np.sin((lats - la) / 2) ** 2 + math.cos(la) * np.cos(lats) * np.sin((lons - lo) / 2) ** 2
    km = 6371.0 * 2 * np.arcsin(np.minimum(1.0, np.sqrt(h)))
    near = np.flatnonzero(km <= BIG_CITY_KM)
    if len(near):
        return names[int(near[np.argmax(people[near])])]
    i = int(np.argmin(km))
    return names[i] if km[i] <= MAX_KM else None


def place_of(points: list[tuple[float, float]]) -> str | None:
    """The city a set of shots was taken in: the one most of them are nearest to."""
    if not points:
        return None
    votes: dict[str, int] = {}
    for lat, lon in points:
        city = nearest_city(lat, lon)
        if city:
            votes[city] = votes.get(city, 0) + 1
    if not votes:
        return None
    city, n = max(votes.items(), key=lambda kv: kv[1])
    return city if n * 2 >= len(points) else None

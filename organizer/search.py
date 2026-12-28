"""Find photos by typed words ("cat", "قطة", "birthday cake").

The words and the photos are turned into numbers by the same model (see
vision.py); the photos whose numbers sit closest to the words come first.

The model reads English and standard Arabic well but stumbles on everyday
Egyptian words, so those are swapped for their standard form first.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from . import vision

# everyday Egyptian word or phrase -> standard Arabic the model knows
EGYPTIAN = {
    "بيسين": "حمام سباحة", "اوضة": "غرفة", "اوضه": "غرفة", "عيل": "طفل", "عيال": "أطفال", "بيبي": "طفل رضيع",
    "بلاج": "شاطئ", "سكرين شوت": "لقطة شاشة", "سكرينشوت": "لقطة شاشة", "عربية": "سيارة", "عربيه": "سيارة",
    "عربيات": "سيارات", "ترابيزة": "طاولة", "ترابيزه": "طاولة", "فرح": "حفل زفاف", "جامع": "مسجد",
    "كورة": "كرة قدم", "كوره": "كرة قدم", "ماتش": "مباراة", "تورتة": "كعكة", "تورته": "كعكة", "جاتوه": "حلويات",
    "كوباية": "كوب", "كوبايه": "كوب", "فلوس": "نقود", "ناس كتير": "مجموعة من الناس", "ناس": "أشخاص",
    "شجر": "أشجار", "ورد": "زهور", "اكل": "طعام", "عمارة": "مبنى", "عماره": "مبنى", "برج": "برج",
    "لابتوب": "حاسوب محمول", "لاب توب": "حاسوب محمول", "موبايل": "هاتف محمول", "تليفون": "هاتف",
    "شنطة": "حقيبة", "شنطه": "حقيبة", "جزمة": "حذاء", "جزمه": "حذاء", "كوتشي": "حذاء رياضي", "هدوم": "ملابس",
    "نضارة": "نظارة", "نضاره": "نظارة", "عجلة": "دراجة", "عجله": "دراجة", "موتوسيكل": "دراجة نارية",
    "اتوبيس": "حافلة", "قطر": "قطار", "مركب": "قارب", "طيارة": "طائرة", "طياره": "طائرة", "شباك": "نافذة",
    "كنبة": "أريكة", "كنبه": "أريكة", "جنينة": "حديقة", "جنينه": "حديقة", "بالليل": "في الليل",
    "الصبح": "في الصباح", "شتا": "مطر", "تلج": "ثلج", "كارت": "بطاقة", "شغل": "عمل", "جيم": "صالة رياضية",
    "مطعم": "مطعم", "كافيه": "مقهى", "قهوة": "قهوة", "عيش": "خبز", "فراخ": "دجاج", "لحمة": "لحم", "لحمه": "لحم",
    "سمك": "سمك", "بيتزا": "بيتزا", "حلويات": "حلويات", "ايس كريم": "آيس كريم", "عصير": "عصير",
    "كلاب": "كلاب", "قطط": "قطط", "حصان": "حصان", "جمل": "جمل", "عصفورة": "عصفور", "عصفوره": "عصفور",
    "سيلفي": "صورة سيلفي", "ورقة": "ورقة", "ورقه": "ورقة", "روشتة": "وصفة طبية", "روشته": "وصفة طبية",
    "وصل": "إيصال", "شهادة": "شهادة", "شهاده": "شهادة", "بطاقة": "بطاقة هوية", "بطاقه": "بطاقة هوية",
    "باسبور": "جواز سفر", "باسبورت": "جواز سفر", "لعبة": "لعبة", "لعبه": "لعبة", "لعب": "ألعاب",
    "بحر": "البحر", "نيل": "نهر النيل", "صحرا": "صحراء", "جبل": "جبل", "غروب": "غروب الشمس", "الغروب": "غروب الشمس",
    "شروق": "شروق الشمس", "قمر": "القمر", "نجوم": "نجوم", "سما": "السماء", "سحاب": "سحاب", "واحد": "شخص",
}
_MARKS = re.compile("[\u064b-\u0652\u0640]")  # vowel marks and the stretching dash
_WORDS = re.compile(r"(?<!\S)(?:ال)?(" + "|".join(re.escape(k) for k in sorted(EGYPTIAN, key=len, reverse=True)) + r")(?!\S)")

WEAK = 0.07  # best photo this little above the typical photo: probably nothing matches
MAX_RESULTS = 1500


def _plain(text: str) -> str:
    text = _MARKS.sub("", text)
    return text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


def tidy(query: str) -> str:
    """The query as the model should read it."""
    query = _MARKS.sub("", " ".join(query.split()))
    out, last = [], 0
    for m in _WORDS.finditer(_plain(query)):  # same length as *query*, so the positions line up
        out += [query[last:m.start()], EGYPTIAN[m.group(1)]]
        last = m.end()
    return "".join(out) + query[last:]


class Index:
    """The photos of a folder, ready to be searched."""

    def __init__(self, vecs: dict[Path, np.ndarray | None]):
        self.paths = [p for p, v in vecs.items() if v is not None]
        self.unreadable = len(vecs) - len(self.paths)
        self.data = np.stack([vecs[p] for p in self.paths]) if self.paths else np.zeros((0, vision.SIZE), np.float32)

    def scores(self, query: str) -> np.ndarray:
        return self.data @ vision.embed_text(tidy(query))


def pick(paths: list[Path], scores: np.ndarray, strict: float = 0.6) -> tuple[list[tuple[Path, float]], bool]:
    """The photos worth showing, best first, and whether the match looks weak.

    A photo is kept if its score is at least *strict* of the way from the
    typical photo of the folder up to the best one: 2 cats among 1000 photos
    give 2 results, 200 sunsets give about 200."""
    if not len(scores):
        return [], True
    typical = float(np.median(scores))
    top = float(scores.max())
    floor = typical + strict * (top - typical)
    order = np.argsort(-scores)
    keep = [(paths[i], float(scores[i])) for i in order[:MAX_RESULTS] if scores[i] >= floor]
    return keep, (top - typical) < WEAK

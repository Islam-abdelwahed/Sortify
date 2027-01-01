"""The language of the interface.

The texts are written in Arabic in the code, each inside T(...). In Arabic, T gives the text
back as it is; in English it looks it up in lang_en.EN. A text with values in it is a template:
T("اتنقل {0} ملف").format(count). A text that has no translation yet shows in Arabic.

The language is read once, when the program starts, so changing it takes a restart.

    python lang.py      lists the texts that have no translation, or whose {0} {1} do not match
"""
from __future__ import annotations

import json
import os
from pathlib import Path

LANGS = {"ar": "العربية", "en": "English"}
SETTINGS = Path.home() / ".sortify" / "ui" / "settings.json"  # the same file ui/store.py keeps


def _windows_language() -> str:
    """Arabic when Windows itself is shown in Arabic, English for every other language."""
    try:
        import ctypes

        return "ar" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x01 else "en"
    except (AttributeError, OSError):
        return "en"


def _chosen() -> str:
    forced = os.environ.get("SORTIFY_LANG", "")
    if forced in LANGS:
        return forced
    try:
        saved = json.loads(SETTINGS.read_text("utf-8")).get("lang")
    except (OSError, ValueError, AttributeError):
        saved = None
    return saved if saved in LANGS else _windows_language()


current = _chosen()
RTL = current == "ar"

if current == "en":
    from lang_en import EN
else:
    EN = {}


def T(text: str) -> str:
    """The text in the language of the interface."""
    return EN.get(text, text) if EN else text


def _texts() -> dict[str, str]:
    """Every text given to T in the program's code -> where it is."""
    import ast
    import glob

    here = Path(__file__).parent
    found = {}
    folders = (here, here / "pages", here / "ui", here / "organizer")
    for name in sorted(path for folder in folders for path in glob.glob(str(folder / "*.py"))):
        for node in ast.walk(ast.parse(Path(name).read_text("utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "T" \
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                found.setdefault(node.args[0].value, f"{Path(name).name}:{node.lineno}")
    return found


if __name__ == "__main__":
    import re
    import sys

    from lang_en import EN as english

    sys.stdout.reconfigure(encoding="utf-8")
    fields = re.compile(r"\{(\d+)[^{}]*\}")
    texts = _texts()
    missing = [(where, text) for text, where in texts.items() if text not in english]
    uneven = [(where, text) for text, where in texts.items()
              if text in english and sorted(fields.findall(text)) != sorted(fields.findall(english[text]))]
    unused = [text for text in english if text not in texts]
    for title, rows in (("no translation", missing), ("values do not match", uneven)):
        for where, text in rows:
            print(f"{title}: {where}  {text!r}")
    print(f"{len(texts)} texts, {len(missing)} without a translation, {len(uneven)} with values that do not match, "
          f"{len(unused)} translations no longer used")
    sys.exit(1 if missing or uneven else 0)

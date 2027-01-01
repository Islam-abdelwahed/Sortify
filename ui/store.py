"""Where the interface keeps what it remembers between runs: the theme, sizes, answers."""
from __future__ import annotations

import json
from pathlib import Path

UI_DIR = Path.home() / ".sortify" / "ui"

SETTINGS = UI_DIR / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_setting(key: str, value) -> None:
    data = load_settings()
    data[key] = value
    UI_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(data), "utf-8")

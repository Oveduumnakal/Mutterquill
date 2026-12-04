"""Save the user's choices as JSON in the user data folder. Nothing heard is ever stored.

Mute and the audio switches are not saved: the app always starts unmuted with audio off.
"""

import dataclasses
import json
import pathlib

from mutterquill import engine, views
from mutterquill.matcher import CATEGORY_ORDER

THEMES = ("dark", "light", "high_contrast", "colorblind")
LAYOUTS = ("focus", "stacked", "grid", "compact", "ticker")
SPEECH_MODELS = ("tiny.en", "base.en", "small.en")
FOCUS_RULES = (engine.TAKE_AFTER_DELAY, engine.TAKE_UNLESS_PINNED, engine.FLASH)
_NUMBERS = {
    "sensitivity": (0.0, 1.0), "focus_delay": (0, 600), "cooldown": (0, 3600), "max_open": (1, 12),
    "tray_shown": (1, 30), "fade_after": (30, 7200),
}
_SETS = ("categories", "ignored", "identified")


@dataclasses.dataclass
class Appearance:
    """Choices that only affect the screen."""

    theme: str = "dark"
    text_scale: int = 100
    on_top: bool = False
    layout: str = "focus"
    speech_model: str = ""
    setup_done: bool = False
    check_updates: bool = True


def load(path):
    """(engine Settings, Appearance). A missing, damaged or out of range value falls back to its default."""
    try:
        saved = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    settings = engine.Settings()
    for name, (low, high) in _NUMBERS.items():
        value = saved.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
            setattr(settings, name, type(getattr(settings, name))(value))
    for name in _SETS:
        value = saved.get(name)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            setattr(settings, name, set(value))
    settings.categories &= set(CATEGORY_ORDER)
    if saved.get("mode") in (views.DM, views.PLAYER):
        settings.mode = saved["mode"]
    if saved.get("focus_rule") in FOCUS_RULES:
        settings.focus_rule = saved["focus_rule"]
    appearance = Appearance()
    if saved.get("theme") in THEMES:
        appearance.theme = saved["theme"]
    if isinstance(saved.get("text_scale"), int) and 80 <= saved["text_scale"] <= 160:
        appearance.text_scale = saved["text_scale"]
    appearance.on_top = saved.get("on_top") is True
    if saved.get("layout") in LAYOUTS:
        appearance.layout = saved["layout"]
    if saved.get("speech_model") in SPEECH_MODELS:
        appearance.speech_model = saved["speech_model"]
    appearance.setup_done = saved.get("setup_done") is True
    appearance.check_updates = saved.get("check_updates") is not False
    return settings, appearance


def save(path, settings, appearance, granted=()):
    """granted are item ids unlocked by packs or the user's own characters. Those remember them, so they are not
    saved here; only items marked identified by hand are."""
    data = dataclasses.asdict(appearance)
    for name in (*_NUMBERS, "mode", "focus_rule"):
        data[name] = getattr(settings, name)
    for name in _SETS:
        data[name] = sorted(getattr(settings, name))
    data["identified"] = sorted(settings.identified - set(granted))
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + ".new")
    staging.write_text(json.dumps(data, indent=2), encoding="utf-8")
    staging.replace(path)

"""Where things live. Bundled files may be read only; models and user data sit next to the program."""

import os
import pathlib
import sys


def _resources():
    """Cards, icons and fonts: inside the bundle when packaged, otherwise the source folder."""
    bundle = getattr(sys, "_MEIPASS", None)
    return pathlib.Path(bundle) if bundle else pathlib.Path(__file__).resolve().parent.parent


def _home():
    """The portable folder that holds models/ and userdata/."""
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return pathlib.Path(appimage).resolve().parent
    if getattr(sys, "frozen", False):
        folder = pathlib.Path(sys.executable).resolve().parent
        # The Windows folder keeps the program apart from models and user data, so updates replace only the program.
        return folder.parent if folder.name == "program" else folder
    return _resources()


RESOURCES = _resources()
HOME = _home()
CARDS = RESOURCES / "data" / "srd" / "cards.json"
ASSETS = RESOURCES / "assets"
MODELS = HOME / "models"
USER_DATA = HOME / "userdata"

"""Render the window off screen to a picture, for review without a display. Captures only the app.

Usage: .venv/bin/python tools/screenshot.py OUTPUT.png [--player] [--width N] [--height N] sentence ...
"""

import argparse
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import editing, views  # noqa: E402
from mutterquill.ui import app as ui  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output")
    parser.add_argument("sentences", nargs="*")
    parser.add_argument("--player", action="store_true")
    parser.add_argument("--theme", default="dark")
    parser.add_argument("--layout", default="focus")
    parser.add_argument("--expand", action="store_true", help="ticker layout: open the focused card")
    parser.add_argument("--text", type=int, default=100)
    parser.add_argument("--settings", action="store_true", help="picture the settings window instead")
    parser.add_argument("--editor", metavar="CARD_ID", help="picture the editor for a copy of this card")
    parser.add_argument("--width", type=int, default=1200)
    parser.add_argument("--height", type=int, default=760)
    options = parser.parse_args()
    application = ui.application(sys.argv[:1])
    clock = [0.0]
    mode = views.PLAYER if options.player else views.DM
    folder = tempfile.TemporaryDirectory()
    window = ui.build_window(folder.name, mode, clock=lambda: clock[0])
    window.preferences_path = None
    window.appearance.theme = options.theme
    window.appearance.text_scale = options.text
    window.appearance.layout = options.layout
    window.resize(options.width, options.height)
    window.apply_appearance()
    window.show()
    for sentence in options.sentences:
        window.hear(sentence)
        clock[0] += 25
    if options.layout == "ticker":
        if options.expand and window.engine.focus:
            window.view.toggle(window.engine.focus.cards)
        window.resize(options.width, window.height())
    for _ in range(5):
        application.processEvents()
    target = window
    if options.settings:
        target = window.settings_dialog()
        target.show()
        application.processEvents()
    if options.editor:
        card = editing.copy_of(window.engine.show(options.editor), folder.name)
        target = window.editor_for(card, "personal", False)
        target.sentence.setText("I want to grapple the goblin")
        target.run_test()
        target.show()
        application.processEvents()
    target.grab().save(options.output)
    folder.cleanup()


if __name__ == "__main__":
    main()

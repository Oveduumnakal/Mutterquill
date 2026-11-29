"""Mute or unmute the running app. Bind this to a desktop keyboard shortcut.

Usage: /path/to/.venv/bin/python /path/to/tools/toggle_mute.py
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from mutterquill.ui.app import send_command  # noqa: E402


def main():
    app = QCoreApplication(sys.argv)
    sent = send_command("mute")
    del app
    sys.exit(0 if sent else "Mutterquill is not running.")


if __name__ == "__main__":
    main()

"""Start the window. Usage: python -m mutterquill [--download] [--type] [--demo] [--on-top] [--toggle-mute]"""

import argparse
import json
import os
import pathlib
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from mutterquill import library, views
from mutterquill.engine import CardEngine, Settings
from mutterquill.matcher import Matcher
from mutterquill.ui import theme
from mutterquill.ui.audio import AudioController
from mutterquill.ui.window import MainWindow

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTROL_NAME = "mutterquill-control"


def build_window(user_data, mode=views.DM, audio=None, type_box=False, clock=None):
    data = json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8"))
    layers, unlocked = library.load_layers(user_data)
    cards = library.combine(data["cards"], layers, mode)
    table = CardEngine(cards, Matcher.from_data(data, cards), Settings(mode=mode, identified=unlocked))
    extra = {"clock": clock} if clock else {}
    return MainWindow(data, table, layers, audio, type_box, **extra)


def application(argv):
    """Create the Qt application. Linux uses XWayland, because Wayland has no way to ask to stay on top."""
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("Mutterquill")
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "icons" / "mutterquill.ico")))
    theme.load_fonts(ROOT / "assets")
    app.setStyleSheet(theme.style_sheet())
    return app


def send_command(command):
    """Tell a running copy to do something. Returns False if none is running."""
    socket = QLocalSocket()
    socket.connectToServer(CONTROL_NAME)
    if not socket.waitForConnected(500):
        return False
    socket.write(command.encode())
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def listen_for_commands(window, name=CONTROL_NAME):
    """Accept "mute" from this user, so a desktop keyboard shortcut can mute even while another app has focus."""
    server = QLocalServer(window)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    QLocalServer.removeServer(name)
    server.listen(name)

    def accept():
        socket = server.nextPendingConnection()

        def read():
            if bytes(socket.readAll()) == b"mute":
                window.toggle_mute()

        socket.readyRead.connect(read)

    server.newConnection.connect(accept)
    return server


def main():
    parser = argparse.ArgumentParser(prog="mutterquill", description="Reference cards for the table.")
    parser.add_argument("--download", action="store_true", help="allow the one-time speech model download")
    parser.add_argument("--type", action="store_true", help="add a box for typing what was said (testing)")
    parser.add_argument("--demo", action="store_true", help="play a typed sample session")
    parser.add_argument("--player", action="store_true", help="start in player mode")
    parser.add_argument("--on-top", action="store_true", help="keep the window above other windows")
    parser.add_argument("--toggle-mute", action="store_true", help="mute or unmute the running copy, then exit")
    options = parser.parse_args()

    app = application(sys.argv)
    if options.toggle_mute:
        sys.exit(0 if send_command("mute") else "Mutterquill is not running.")
    audio = AudioController(ROOT / "models", options.download)
    mode = views.PLAYER if options.player else views.DM
    window = build_window(ROOT / "userdata", mode, audio, options.type)
    listen_for_commands(window)
    if options.on_top:
        window.setWindowFlag(Qt.WindowStaysOnTopHint)
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1200, screen.width() - 20), min(760, screen.height() - 50))
    window.show()
    if options.demo:
        lines = (ROOT / "tests" / "transcripts" / "session.tsv").read_text(encoding="utf-8").splitlines()
        said = [line.partition("\t")[2] for line in lines if line and not line.startswith("#")]
        for index, sentence in enumerate(said):
            QTimer.singleShot(2000 + index * 3000, lambda sentence=sentence: window.hear(sentence))
    sys.exit(app.exec())

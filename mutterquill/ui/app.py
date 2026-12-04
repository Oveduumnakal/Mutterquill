"""Start the window. Usage: python -m mutterquill [--download] [--type] [--demo] [--on-top] [--toggle-mute]"""

import argparse
import importlib.util
import json
import os
import pathlib
import sys

from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from mutterquill import paths, preferences, views
from mutterquill.assemble import assemble
from mutterquill.engine import CardEngine
from mutterquill.ui import layouts, theme
from mutterquill.ui.audio import AudioController
from mutterquill.ui.window import MainWindow

ROOT = paths.RESOURCES
CONTROL_NAME = "mutterquill-control"


def build_window(user_data, mode=None, audio=None, type_box=False, clock=None):
    """mode None keeps the saved mode."""
    data = json.loads(paths.CARDS.read_text(encoding="utf-8"))
    path = pathlib.Path(user_data) / "settings.json"
    settings, appearance = preferences.load(path)
    settings.mode = mode or settings.mode
    layers, cards, matcher, found = assemble(data, user_data, settings.mode)
    settings.party = found.ids
    own_identified = set(settings.identified)
    settings.identified |= found.identified
    table = CardEngine(cards, matcher, settings)
    extra = {"clock": clock} if clock else {}
    if getattr(sys, "frozen", False):
        mute_command = f'"{os.environ.get("APPIMAGE") or sys.executable}" --toggle-mute'
    else:
        mute_command = f'"{sys.executable}" "{ROOT / "tools" / "toggle_mute.py"}"'
    return MainWindow(
        data, table, layers, audio, type_box, appearance=appearance, preferences_path=path,
        mute_command=mute_command, own_identified=own_identified, user_data=pathlib.Path(user_data),
        holders=found.holders, **extra,
    )


def application(argv):
    """Create the Qt application. Linux uses XWayland, because Wayland has no way to ask to stay on top."""
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("Mutterquill")
    app.setWindowIcon(QIcon(str(paths.ASSETS / "icons" / "mutterquill.ico")))
    theme.load_fonts(paths.ASSETS)
    return app


def send_command(command):
    """Tell a running copy to do something. Returns True once it answers, False if none does.

    The sender waits for the answer before hanging up, because on Windows a command can be lost otherwise.
    """
    socket = QLocalSocket()
    socket.connectToServer(CONTROL_NAME)
    if not socket.waitForConnected(500):
        return False
    socket.write(command.encode())
    socket.waitForBytesWritten(500)
    answered = socket.waitForReadyRead(2000) and bytes(socket.readAll()) == b"ok"
    socket.disconnectFromServer()
    return answered


def listen_for_commands(window, name=CONTROL_NAME):
    """Accept "mute" from this user, so a desktop keyboard shortcut can mute even while another app has focus."""
    server = QLocalServer(window)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    QLocalServer.removeServer(name)
    server.listen(name)

    def accept():
        socket = server.nextPendingConnection()
        received = bytearray()
        done = []

        def read():
            received.extend(bytes(socket.readAll()))
            if received == b"mute" and not done:
                done.append(True)
                window.toggle_mute()
                socket.write(b"ok")
                socket.flush()

        socket.readyRead.connect(read)
        read()

    server.newConnection.connect(accept)
    return server


def check_bundle():
    """Load the parts a packaged build can easily leave out. Returns a description of what is wrong, or ""."""
    try:
        import ctranslate2  # noqa: F401
        from faster_whisper.vad import get_vad_model

        get_vad_model()
        found = importlib.util.find_spec("soundcard")
        header = "mediafoundation.py.h" if sys.platform == "win32" else "pulseaudio.py.h"
        if found is None or not (pathlib.Path(found.submodule_search_locations[0]) / header).is_file():
            if not getattr(sys, "frozen", False) or not (paths.RESOURCES / "soundcard" / header).is_file():
                return "the audio capture files are missing"
        if not paths.CARDS.is_file():
            return "the cards are missing"
    except Exception as error:  # noqa: BLE001 - reported in the smoke test log
        return f"{type(error).__name__}: {error}"
    return ""


def _transcribe_noise(model):
    """The same call the app makes on real speech, including silence detection and word timing."""
    import dataclasses

    import numpy

    from mutterquill.speech import engine

    speech = engine.FasterWhisperEngine(paths.MODELS, dataclasses.replace(engine.detect_hardware(), model=model))
    rng = numpy.random.default_rng(1)
    speech.transcribe(rng.normal(0, 0.1, engine.SAMPLE_RATE * 3).astype(numpy.float32))


def check_speech(download=False):
    """If a model is already next to the app, load it and run it once, proving the bundled engine works.

    With download, fetch the smallest model first, proving a packaged copy can reach the download server.
    """
    from mutterquill.speech.setup_checks import SIZES_MB, SpeechSetup

    setup = SpeechSetup(paths.MODELS)
    if download:
        try:
            setup.download("tiny.en")
        except Exception as error:  # noqa: BLE001 - reported in the smoke test log
            return f"model download failed: {type(error).__name__}: {error}", ""
    for model in SIZES_MB:
        if setup.is_downloaded(model):
            try:
                _transcribe_noise(model)
                return "", f"{model} ran in {setup.benchmark(model):.2f} s"
            except Exception as error:  # noqa: BLE001 - reported in the smoke test log
                return f"{type(error).__name__}: {error}", ""
    return "", "no speech model present, engine not run"


def smoke_test(app, window, download=False):
    """Used on a fresh build: show a card, load the bundled speech parts, write the result and exit."""
    window.preferences_path = None
    window.hear("I cast fireball")
    problem = check_bundle() or ("" if window.engine.open else "no card appeared")
    note = ""
    if not problem:
        problem, note = check_speech(download)
    (paths.HOME / "smoke-test.log").write_text(f"{problem or 'ok'}\n{note}\n", encoding="utf-8")
    app.exit(1 if problem else 0)


def main():
    parser = argparse.ArgumentParser(prog="mutterquill", description="Reference cards for the table.")
    parser.add_argument("--download", action="store_true", help="allow the one-time speech model download")
    parser.add_argument("--type", action="store_true", help="add a box for typing what was said (testing)")
    parser.add_argument("--demo", action="store_true", help="play a typed sample session")
    parser.add_argument("--player", action="store_true", help="start in player mode")
    parser.add_argument("--on-top", action="store_true", help="keep the window above other windows")
    parser.add_argument("--toggle-mute", action="store_true", help="mute or unmute the running copy, then exit")
    parser.add_argument("--smoke-test", action="store_true", help="open the window, close it and exit (for builds)")
    parser.add_argument("--smoke-download", action="store_true", help="with --smoke-test, also download a model")
    options = parser.parse_args()

    app = application(sys.argv)
    if options.toggle_mute:
        sys.exit(0 if send_command("mute") else "Mutterquill is not running.")
    audio = AudioController(paths.MODELS, options.download)
    mode = views.PLAYER if options.player else None
    window = build_window(paths.USER_DATA, mode, audio, options.type)
    listen_for_commands(window)
    if options.on_top:
        window.appearance.on_top = True
        window.apply_appearance()
    screen = app.primaryScreen().availableGeometry()
    if window.appearance.layout not in layouts.SMALL:
        window.resize(min(1200, screen.width() - 20), min(760, screen.height() - 50))
    window.show()
    if options.smoke_test:
        QTimer.singleShot(0, lambda: smoke_test(app, window, options.smoke_download))
    else:
        if not window.appearance.setup_done:
            QTimer.singleShot(0, window.run_setup)
        elif window.appearance.check_updates:
            QTimer.singleShot(1500, lambda: window.updater.look(quiet=True))
    if options.demo:
        lines = (ROOT / "tests" / "transcripts" / "session.tsv").read_text(encoding="utf-8").splitlines()
        said = [line.partition("\t")[2] for line in lines if line and not line.startswith("#")]
        for index, sentence in enumerate(said):
            QTimer.singleShot(2000 + index * 3000, lambda sentence=sentence: window.hear(sentence))
    code = app.exec()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    sys.exit(code)

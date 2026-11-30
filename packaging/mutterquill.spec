# PyInstaller folder build. Run from the project folder: pyinstaller --noconfirm packaging/mutterquill.spec
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

root = os.path.dirname(SPECPATH)


def source(*parts):
    return os.path.join(root, *parts)


datas = [
    (source("data", "srd", "cards.json"), "data/srd"),
    (source("data", "srd", "ATTRIBUTION.md"), "data/srd"),
    (source("assets", "icons"), "assets/icons"),
    (source("assets", "fonts"), "assets/fonts"),
    (source("LICENSE"), "."),
]
datas += collect_data_files("faster_whisper") + collect_data_files("soundcard")

analysis = Analysis(
    [source("packaging", "run.py")],
    pathex=[root],
    datas=datas,
    binaries=collect_dynamic_libs("ctranslate2"),
    hiddenimports=["soundcard.mediafoundation" if sys.platform == "win32" else "soundcard.pulseaudio"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtPdf"],
)
# Linux: use the system's font libraries. Older bundled copies cannot read newer font settings.
if sys.platform.startswith("linux"):
    analysis.binaries = [
        item for item in analysis.binaries
        if not os.path.basename(item[0]).startswith(("libfontconfig.so", "libfreetype.so"))
    ]
program = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="Mutterquill",
    console=False,
    icon=source("assets", "icons", "mutterquill.ico"),
)
COLLECT(program, analysis.binaries, analysis.datas, name="Mutterquill")

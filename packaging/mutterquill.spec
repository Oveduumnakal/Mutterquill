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
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtPdf", "av"],
    runtime_hooks=[source("packaging", "hook_no_av.py")],
)
# Linux: use the system's font libraries. Older bundled copies cannot read newer font settings.
if sys.platform.startswith("linux"):
    analysis.binaries = [
        item for item in analysis.binaries
        if not os.path.basename(item[0]).startswith(("libfontconfig.so", "libfreetype.so"))
    ]
# The window is English only and Qt makes no network connections here.
UNUSED = ("PySide6/Qt/translations", "PySide6/translations", "plugins/tls", "plugins/networkinformation")
analysis.datas = [item for item in analysis.datas if not any(part in item[0].replace("\\", "/") for part in UNUSED)]
analysis.binaries = [
    item for item in analysis.binaries if not any(part in item[0].replace("\\", "/") for part in UNUSED)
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

# PyInstaller folder build. Run from the project folder: pyinstaller --noconfirm packaging/mutterquill.spec
import os
import shutil
import subprocess
import sys

from PyInstaller.utils.hooks import collect_data_files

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
datas += collect_data_files("soundcard")
# Written from the installed libraries at build time; the build stops if any license text is missing.
notices = source("build", "THIRD_PARTY_NOTICES.txt")
subprocess.run([sys.executable, source("tools", "third_party_notices.py"), notices], check=True)
datas.append((notices, "."))

# The speech engine: whisper.cpp libraries from packaging/whispercpp (build.sh on Linux, build.ps1 on Windows).
whispercpp_libs = os.environ.get("MUTTERQUILL_WHISPERCPP_LIBS") or source("build", "whispercpp-libs")
if not os.path.isdir(whispercpp_libs):
    raise SystemExit(f"no whisper.cpp libraries in {whispercpp_libs}: build them first (see packaging/whispercpp)")
whispercpp = [(os.path.join(whispercpp_libs, name), "whispercpp") for name in sorted(os.listdir(whispercpp_libs))]

analysis = Analysis(
    [source("packaging", "run.py")],
    pathex=[root],
    datas=datas,
    binaries=whispercpp,
    hiddenimports=["soundcard.mediafoundation" if sys.platform == "win32" else "soundcard.pulseaudio"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtPdf"],
)
# Linux: use the system's font libraries. Older bundled copies cannot read newer font settings.
if sys.platform.startswith("linux"):
    analysis.binaries = [
        item for item in analysis.binaries
        if not os.path.basename(item[0]).startswith(("libfontconfig.so", "libfreetype.so"))
    ]
# The Vulkan loader belongs to the computer's graphics driver; a bundled copy could not find its drivers.
analysis.binaries = [
    item for item in analysis.binaries
    if not os.path.basename(item[0]).lower().startswith(("libvulkan.so", "vulkan-1.dll"))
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
folder = COLLECT(program, analysis.binaries, analysis.datas, name="Mutterquill")
# Also put the license files where a person looking in the folder will see them.
for path in (source("LICENSE"), notices):
    shutil.copy2(path, os.path.join(DISTPATH, "Mutterquill"))

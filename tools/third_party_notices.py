"""Write the license notices for everything a packaged build carries.

Usage: python3 tools/third_party_notices.py OUTPUT.txt
Reads the installed libraries, so it matches the build. It fails if any library has no license text.
"""

import importlib.metadata
import pathlib
import re
import sys
import sysconfig

from packaging.requirements import Requirement

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAVED = ROOT / "packaging" / "licenses"
NOT_BUNDLED = {"pyinstaller"}
LICENSE_FILE = re.compile(r"(?i)(licen[sc]e|copying|notice)[^/\\]*$")
INTRODUCTION = """THIRD PARTY NOTICES

Mutterquill is licensed under the GNU General Public License, version 3 or later (see LICENSE). Its source code is
at https://github.com/Oveduumnakal/Mutterquill. The packaged builds also contain the software and material below,
each under its own license.

Qt and PySide6 are used under the GNU GPL version 3, which they offer alongside the LGPL. Qt source code is
available from https://download.qt.io/official_releases/ and PySide source from https://code.qt.io/.

The Whisper speech models are not included. They are downloaded by the user (MIT license, OpenAI; converted to
whisper.cpp's format by the ggml authors).

The graphics driver and its Vulkan loader are not included; the computer's own are used.

The build tools also copy system libraries (for example the C and C++ runtimes, OpenSSL and ICU) into the build.
Those keep their own licenses and are not reproduced here.
"""


def key(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def bundled_libraries():
    """The runtime requirements and everything they need, as {name: distribution}."""
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    todo = [Requirement(line) for line in lines if line.strip() and not line.startswith("#")]
    found = {}
    while todo:
        requirement = todo.pop()
        name = key(requirement.name)
        if name in found or name in NOT_BUNDLED:
            continue
        distribution = importlib.metadata.distribution(requirement.name)
        found[name] = distribution
        for raw in distribution.requires or []:
            needed = Requirement(raw)
            if needed.marker is None or needed.marker.evaluate({"extra": ""}):
                todo.append(needed)
    return dict(sorted(found.items()))


def license_name(distribution):
    meta = distribution.metadata
    classifiers = [line.split("::")[-1].strip() for line in meta.get_all("Classifier", []) if line.startswith("License")]
    stated = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0].strip()
    return stated[:80] or "; ".join(classifiers) or "see the text below"


def license_texts(name, distribution):
    texts = []
    for file in distribution.files or []:
        if LICENSE_FILE.search(str(file)) and not str(file).endswith((".py", ".pyc")):
            path = pathlib.Path(distribution.locate_file(file))
            if path.is_file():
                texts.append((str(file), path.read_text(encoding="utf-8", errors="replace")))
    saved = SAVED / f"{name}.txt"
    if saved.is_file():
        texts.append((saved.name, saved.read_text(encoding="utf-8")))
    return texts


def python_license():
    for path in (pathlib.Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt",
                 pathlib.Path(sys.base_prefix) / "LICENSE.txt", pathlib.Path(sys.base_prefix) / "LICENSE"):
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    raise SystemExit("the Python license file was not found")


def section(title, text):
    return f"\n{'=' * 100}\n{title}\n{'=' * 100}\n{text.strip()}\n"


def build():
    parts = [INTRODUCTION]
    for name, distribution in bundled_libraries().items():
        title = f"{distribution.metadata['Name']} {distribution.version} ({license_name(distribution)})"
        if name in ("pyside6-essentials", "shiboken6"):
            parts.append(section(title, "Used under the GNU GPL version 3. The full text is in LICENSE."))
            continue
        texts = license_texts(name, distribution)
        if not texts:
            raise SystemExit(f"no license text for {name}: add packaging/licenses/{name}.txt")
        parts.append(section(title, "\n\n".join(f"--- {file} ---\n{text}" for file, text in texts)))
    parts.append(section("Python (PSF license)", python_license()))
    parts.append(section("whisper.cpp and ggml (MIT)", (SAVED / "whisper.cpp.txt").read_text(encoding="utf-8")))
    for font in ("spectral", "inter"):
        text = (ROOT / "assets" / "fonts" / f"OFL-{font}.txt").read_text(encoding="utf-8")
        parts.append(section(f"{font.title()} font (SIL Open Font License)", text))
    parts.append(section("System Reference Document 5.1 (CC-BY 4.0)",
                         (ROOT / "data" / "srd" / "ATTRIBUTION.md").read_text(encoding="utf-8")))
    return "".join(parts)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    target = pathlib.Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build(), encoding="utf-8")
    print(f"{target}: {len(bundled_libraries())} libraries")


if __name__ == "__main__":
    main()

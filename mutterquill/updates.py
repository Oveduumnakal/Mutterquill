"""Find, verify and put in place a newer packaged version.

A release carries update.json and update.json.sig. The signature is checked with the public key built into the app
before anything in update.json is trusted, and each download must match the size and SHA-256 listed there.
"""

import hashlib
import json
import os
import pathlib
import shutil
import ssl
import sys
import urllib.request
import zipfile
from dataclasses import dataclass

from mutterquill import __version__
from mutterquill.update_key import PUBLIC_KEY

FEED = "https://api.github.com/repos/Oveduumnakal/Mutterquill/releases/latest"
DOWNLOADS = "https://github.com/Oveduumnakal/Mutterquill/releases/download/"
MANIFEST = "update.json"
SIGNATURE = "update.json.sig"
MAXIMUM_BYTES = 800 * 1024 * 1024
TIMEOUT = 30
_CERTIFICATES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem")


class UpdateError(Exception):
    """The update cannot be trusted or applied."""


@dataclass(frozen=True)
class Update:
    """A newer version for this system, already verified."""

    version: str
    name: str
    url: str
    sha256: str
    size: int


def configured(public_key=None):
    return bool(PUBLIC_KEY if public_key is None else public_key)


def system_name():
    return "windows" if sys.platform == "win32" else "linux"


def can_install(home):
    """True for a packaged copy that knows how to replace itself."""
    if os.environ.get("APPIMAGE"):
        return True
    return bool(getattr(sys, "frozen", False)) and pathlib.Path(sys.executable).parent.name == "program"


def open_url(url):
    """Open a web address, using the computer's certificates even from inside an AppImage."""
    context = ssl.create_default_context()
    for path in _CERTIFICATES:
        if os.path.isfile(path):
            context.load_verify_locations(path)
    request = urllib.request.Request(url, headers={"User-Agent": "Mutterquill-updater"})
    return urllib.request.urlopen(request, timeout=TIMEOUT, context=context)


def _read(url, limit=1024 * 1024):
    with open_url(url) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("the answer was too large")
    return data


def version_key(version):
    try:
        parts = [int(part) for part in str(version).split(".")]
    except ValueError as error:
        raise UpdateError(f"bad version {version!r}") from error
    return tuple(parts + [0] * (4 - len(parts)))


def verify(manifest, signature, public_key):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(signature, manifest)
    except (InvalidSignature, ValueError) as error:
        raise UpdateError("the update is not signed by the Mutterquill release key") from error


def check(read=_read, current=__version__, public_key=None, system=None):
    """The newer Update, or None when up to date. Makes no request when no key is configured."""
    public_key = PUBLIC_KEY if public_key is None else public_key
    if not public_key:
        return None
    try:
        release = json.loads(read(FEED))
        assets = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
        for url in assets.values():
            if not url.startswith(DOWNLOADS):
                raise UpdateError("a download points somewhere unexpected")
        manifest = read(assets[MANIFEST])
        verify(manifest, read(assets[SIGNATURE]), public_key)
        data = json.loads(manifest)
        if version_key(data["version"]) <= version_key(current):
            return None
        entry = data["files"].get(system or system_name())
        if entry is None:
            return None
        return Update(data["version"], entry["name"], assets[entry["name"]], entry["sha256"], int(entry["size"]))
    except UpdateError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise UpdateError(f"could not check for updates: {error}") from error


def download(update, folder, opener=open_url):
    """Save the file and confirm it is exactly what was signed. A wrong file is deleted."""
    if not 0 < update.size <= MAXIMUM_BYTES:
        raise UpdateError("the update has an unreasonable size")
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "download.part"
    digest = hashlib.sha256()
    received = 0
    try:
        with opener(update.url) as response, open(target, "wb") as out:
            while block := response.read(1024 * 1024):
                received += len(block)
                if received > update.size:
                    break
                digest.update(block)
                out.write(block)
    except OSError as error:
        target.unlink(missing_ok=True)
        raise UpdateError(f"the download failed: {error}") from error
    if received != update.size or digest.hexdigest() != update.sha256:
        target.unlink(missing_ok=True)
        raise UpdateError("the downloaded file does not match the signed release")
    return target


def stage_windows(archive, home):
    """Unpack the new program folder to update/program. The launcher swaps it in at the next start."""
    update = pathlib.Path(home) / "update"
    target = update / "program"
    (update / "ready").unlink(missing_ok=True)
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    root = target.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            destination = (target / entry.filename).resolve()
            if destination != root and root not in destination.parents:
                shutil.rmtree(target, ignore_errors=True)
                raise UpdateError("the update archive holds a file outside its folder")
        bundle.extractall(target)
    if not (target / "Mutterquill.exe").is_file():
        shutil.rmtree(target, ignore_errors=True)
        raise UpdateError("the update archive does not hold the program")
    (update / "ready").write_text("ok", encoding="utf-8")


def replace_appimage(new_file, appimage):
    """Swap the AppImage in one step. The running copy keeps working until it exits."""
    os.chmod(new_file, 0o755)
    os.replace(new_file, appimage)


def install(file, home):
    """Put a verified download in place. Returns a sentence for the user."""
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        staging = pathlib.Path(appimage).with_name("Mutterquill.new")
        shutil.move(file, staging)
        replace_appimage(staging, appimage)
    else:
        stage_windows(file, home)
        pathlib.Path(file).unlink(missing_ok=True)
    return "The update is ready. Restart Mutterquill to use it."

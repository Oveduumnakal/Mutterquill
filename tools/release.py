"""The owner's release tool. Keep the private key somewhere safe and outside this project.

    python3 tools/release.py keygen --private ~/mutterquill-release.key
    python3 tools/release.py sign --private ~/mutterquill-release.key --version 0.2.0 \\
        --windows Mutterquill-windows-program.zip --linux Mutterquill-x86_64.AppImage --out release/
"""

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import zipfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEY_MODULE = ROOT / "mutterquill" / "update_key.py"
_VERSION = re.compile(r"\d+(\.\d+){0,3}")


def keygen(private_path, key_module=KEY_MODULE):
    """Write a new private key and put the public half into the app. Never overwrites a key."""
    private_path = pathlib.Path(private_path).expanduser().resolve()
    if ROOT in private_path.parents:
        raise SystemExit("keep the private key outside the project folder, so it can never be committed")
    if private_path.exists():
        raise SystemExit(f"{private_path} already exists; it was not touched")
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    descriptor = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(pem)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    text = pathlib.Path(key_module).read_text(encoding="utf-8")
    start = text.index("PUBLIC_KEY = ")
    pathlib.Path(key_module).write_text(text[:start] + f'PUBLIC_KEY = "{public}"\n', encoding="utf-8")
    return public


def sign(private_path, version, files, out):
    """files maps "windows"/"linux" to a built file. Writes update.json and update.json.sig."""
    if not _VERSION.fullmatch(version):
        raise SystemExit(f"version must look like 1.2.0 (no leading v): {version!r}")
    if "windows" in files:
        with zipfile.ZipFile(files["windows"]) as bundle:
            if "Mutterquill.exe" not in bundle.namelist():
                raise SystemExit("the Windows zip must hold the contents of the program folder, "
                                 "with Mutterquill.exe at its top level")
    key = serialization.load_pem_private_key(pathlib.Path(private_path).expanduser().read_bytes(), password=None)
    entries = {}
    for system, path in files.items():
        path = pathlib.Path(path)
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            while block := handle.read(1024 * 1024):
                digest.update(block)
        entries[system] = {"name": path.name, "sha256": digest.hexdigest(), "size": path.stat().st_size}
    manifest = json.dumps({"version": version, "files": entries}, indent=2).encode()
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "update.json").write_bytes(manifest)
    (out / "update.json.sig").write_bytes(key.sign(manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("keygen")
    make.add_argument("--private", required=True)
    signing = commands.add_parser("sign")
    for name in ("--private", "--version", "--out"):
        signing.add_argument(name, required=True)
    signing.add_argument("--windows")
    signing.add_argument("--linux")
    options = parser.parse_args()
    if options.command == "keygen":
        print("public key:", keygen(options.private))
        print(f"Private key written to {options.private}. Back it up; commit mutterquill/update_key.py.")
        return
    files = {name: getattr(options, name) for name in ("windows", "linux") if getattr(options, name)}
    if not files:
        sys.exit("give at least one of --windows or --linux")
    sign(options.private, options.version, files, options.out)
    print(f"Wrote update.json and update.json.sig to {options.out}")


if __name__ == "__main__":
    main()

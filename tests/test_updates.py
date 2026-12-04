"""Updates: signature and checksum checks, safe unpacking, and the Windows launcher swap."""

import io
import json
import os
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from mutterquill import updates

ROOT = pathlib.Path(__file__).resolve().parent.parent

try:
    import cryptography  # noqa: F401
except ImportError:
    cryptography = None


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)


class UnpackTest(Folder):
    def archive(self, **files):
        path = self.root / "new.zip"
        with zipfile.ZipFile(path, "w") as bundle:
            for name, data in files.items():
                bundle.writestr(name.replace("_dot_", ".").replace("_up_", "../"), data)
        return path

    def test_a_good_archive_is_staged_for_the_launcher(self):
        updates.stage_windows(self.archive(Mutterquill_dot_exe="new"), self.root)
        self.assertEqual("new", (self.root / "update" / "program" / "Mutterquill.exe").read_text())
        self.assertTrue((self.root / "update" / "ready").is_file())

    def test_escaping_paths_and_missing_program_are_refused(self):
        for files in ({"Mutterquill_dot_exe": "x", "_up__up_evil": "x"}, {"readme": "x"}):
            with self.assertRaises(updates.UpdateError):
                updates.stage_windows(self.archive(**files), self.root)
            self.assertFalse((self.root / "update" / "ready").exists())
        self.assertFalse((self.root.parent / "evil").exists())


@unittest.skipIf(cryptography is None, "cryptography is not installed")
class SignedReleaseTest(Folder):
    def setUp(self):
        super().setUp()
        self.release = runpy.run_path(str(ROOT / "tools" / "release.py"), run_name="release")
        module = self.root / "key.py"
        module.write_text('PUBLIC_KEY = ""\n', encoding="utf-8")
        self.private = self.root / "private.key"
        self.public = self.release["keygen"](self.private, module)
        self.assertIn(self.public, module.read_text())
        self.program = self.root / "app.AppImage"
        self.program.write_bytes(b"new program" * 100)
        self.release["sign"](self.private, "2.0.0", {"linux": self.program}, self.root / "out")
        self.served = {
            "update.json": (self.root / "out" / "update.json").read_bytes(),
            "update.json.sig": (self.root / "out" / "update.json.sig").read_bytes(),
        }

    def read(self, url):
        if url == updates.FEED:
            names = [*self.served, "app.AppImage"]
            return json.dumps({"assets": [
                {"name": name, "browser_download_url": f"{updates.DOWNLOADS}v2/{name}"} for name in names]}).encode()
        return self.served[url.rsplit("/", 1)[1]]

    def check(self, current="1.0.0", key=None):
        return updates.check(self.read, current, key or self.public, "linux")

    def test_newer_signed_version_is_offered_and_older_is_not(self):
        self.assertEqual("2.0.0", self.check().version)
        for current in ("2.0.0", "3.0"):
            self.assertIsNone(self.check(current))

    def test_a_release_without_a_file_for_this_system_is_not_an_error(self):
        self.assertIsNone(updates.check(self.read, "1.0.0", self.public, "windows"))

    def test_signing_refuses_a_bad_version_or_the_wrong_windows_zip(self):
        whole = self.root / "whole.zip"
        with zipfile.ZipFile(whole, "w") as archive:
            archive.writestr("program/Mutterquill.exe", b"x")
        for version, files in (("v2.0.0", {"linux": self.program}), ("2.0.0", {"windows": whole})):
            with self.assertRaises(SystemExit, msg=version):
                self.release["sign"](self.private, version, files, self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_a_changed_manifest_or_another_key_is_refused(self):
        other = self.release["keygen"](self.root / "other.key", self.root / "key.py")
        with self.assertRaisesRegex(updates.UpdateError, "not signed"):
            self.check(key=other)
        self.served["update.json"] = self.served["update.json"].replace(b"2.0.0", b"9.0.0")
        with self.assertRaisesRegex(updates.UpdateError, "not signed"):
            self.check()

    def test_download_must_match_what_was_signed(self):
        update = self.check()
        good = updates.download(update, self.root / "dl", lambda _: io.BytesIO(self.program.read_bytes()))
        self.assertEqual(self.program.read_bytes(), good.read_bytes())
        for wrong in (b"x" * update.size, self.program.read_bytes() + b"extra", b"short"):
            with self.assertRaisesRegex(updates.UpdateError, "does not match"):
                updates.download(update, self.root / "dl", lambda _: io.BytesIO(wrong))
            self.assertFalse((self.root / "dl" / "download.part").exists())

    def test_keys_are_never_overwritten_or_kept_in_the_project(self):
        for path in (self.private, ROOT / "release.key"):
            with self.assertRaises(SystemExit):
                self.release["keygen"](path, self.root / "key.py")
        self.assertFalse((ROOT / "release.key").exists())


class NoKeyTest(unittest.TestCase):
    def test_without_a_key_nothing_is_requested(self):
        def read(url):
            raise AssertionError("a request was made")

        self.assertIsNone(updates.check(read, "1.0", ""))


if sys.platform == "win32":

    class LauncherTest(Folder):
        """Runs the real launcher script. It is only defined on Windows, where it can run."""

        def run_launcher(self):
            shutil.copy(ROOT / "packaging" / "Start Mutterquill.cmd", self.root)
            subprocess.run(
                ["cmd", "/c", str(self.root / "Start Mutterquill.cmd")], check=True, timeout=60,
                env=dict(os.environ, MUTTERQUILL_NO_START="1"))

        def make(self, *parts):
            path = self.root.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
            return path

        def test_a_ready_update_replaces_only_the_program(self):
            self.make("program", "old.txt")
            self.make("userdata", "mine.txt")
            self.make("update", "program", "Mutterquill.exe")
            self.make("update", "ready")
            self.run_launcher()
            self.assertTrue((self.root / "program" / "Mutterquill.exe").is_file())
            self.assertFalse((self.root / "program" / "old.txt").exists())
            self.assertTrue((self.root / "userdata" / "mine.txt").is_file())
            self.assertFalse((self.root / "update").exists())
            self.assertFalse((self.root / "program.old").exists())

        def test_an_unfinished_update_is_left_alone(self):
            self.make("program", "old.txt")
            self.make("update", "program", "Mutterquill.exe")
            self.run_launcher()
            self.assertTrue((self.root / "program" / "old.txt").is_file())


if __name__ == "__main__":
    unittest.main()

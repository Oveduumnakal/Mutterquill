"""Pack screens and their logic, driven off screen. Skipped when PySide6 is not installed."""

import os
import pathlib
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import library, packs, sharing, views
from mutterquill.custom import CustomCard
from mutterquill.packs import Manifest, Pack

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel

    from mutterquill.ui import app as ui
    from mutterquill.ui import packs_dialog
    from tests.qt_support import destroy_widgets
except ImportError:
    Qt = None


def card(uid, **extra):
    values = {"uid": uid, "title": uid.title()}
    values.update(extra)
    return CustomCard(**values)


def pack(pack_id="loot", version="1", *cards):
    return Pack(Manifest(pack_id, version, pack_id.title()), {made.uid: made for made in cards or [card("inn")]})


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)

    def file(self, made):
        path = self.root / f"{made.manifest.id}-{made.manifest.version}.zip"
        packs.write_pack(made, path)
        return path


class SharingTest(Folder):
    def test_order_enable_and_remove(self):
        for name in ("alpha", "beta"):
            sharing.install(self.root, pack(name))
        sharing.move(self.root, "beta", -1)
        sharing.set_enabled(self.root, "alpha", False)
        self.assertEqual(
            [("beta", True), ("alpha", False)], [(row["id"], row["enabled"]) for row in sharing.installed(self.root)]
        )
        sharing.remove(self.root, "beta")
        self.assertEqual(["alpha"], [row["id"] for row in sharing.installed(self.root)])

    def test_next_version(self):
        self.assertEqual(("2", "1.3"), (sharing.next_version("1"), sharing.next_version("1.2")))


@unittest.skipIf(Qt is None, "PySide6 is not installed")
class PackScreenTest(Folder):
    @classmethod
    def setUpClass(cls):
        cls.application = ui.application([])

    def setUp(self):
        super().setUp()
        self.window = ui.build_window(self.root / "user")
        self.addCleanup(destroy_widgets)
        self.data = self.root / "user"
        self.dialog = self.window.packs_dialog()
        self.asked = []

    def open(self, made, agree=True, cards=None, fields=None):
        def confirm(text):
            self.asked.append(text)
            return agree

        def ask_cards(rows):
            self.asked.append(rows)
            return cards

        def ask_fields(conflicts, titles):
            self.asked.append(conflicts)
            return fields

        return self.dialog.open_pack(self.file(made), confirm, ask_cards, ask_fields)

    def titles(self):
        return {uid: made.title for uid, made in sharing.load_for_export(self.data, "loot").cards.items()}

    def test_install_shows_a_summary_and_can_be_declined(self):
        made = pack("loot", "1", card("spy", visibility="dm"))
        self.assertFalse(self.open(made, agree=False))
        self.assertIn("Contains DM-only material: yes", self.asked[0])
        self.assertEqual([], sharing.installed(self.data))
        self.assertTrue(self.open(made))
        self.assertIn("note:loot/spy", self.window.engine.cards)

    def test_a_bad_file_is_reported_not_raised(self):
        path = self.root / "bad.zip"
        path.write_text("nope")
        self.assertFalse(self.dialog.open_pack(path, lambda _: True, None, None))
        self.assertIn("not a usable pack", self.dialog.status.text())

    def edit_installed(self, **changes):
        self.open(pack("loot", "1", card("inn", body="Old.")))
        current, original = packs.load_installed(self.data / "packs", "loot")
        current.cards["inn"] = card("inn", **{"body": "Old.", **changes})
        packs.save_installed(self.data / "packs", current, original)
        self.asked = []

    def test_update_asks_per_card_then_per_field(self):
        self.edit_installed(body="Mine.")
        newer = pack("loot", "2", card("inn", body="Theirs."))
        self.assertTrue(self.open(newer, cards={"inn": packs.MERGE}, fields={("inn", "body"): packs.NEW}))
        self.assertEqual([("inn", "Inn", True, False)], self.asked[1])
        self.assertEqual([("inn", "body")], self.asked[2])
        self.assertEqual("Theirs.", sharing.load_for_export(self.data, "loot").cards["inn"].body)

    def test_cancelling_an_update_changes_nothing(self):
        self.edit_installed(body="Mine.")
        self.assertFalse(self.open(pack("loot", "2", card("inn", body="Theirs.")), cards=None))
        self.assertEqual("Mine.", sharing.load_for_export(self.data, "loot").cards["inn"].body)

    def test_update_dialog_bulk_buttons_and_player_masking(self):
        rows = [("a", "Secret lair", True, True), ("b", "Gone", False, False)]
        dialog = packs_dialog.UpdateDialog(rows, views.PLAYER)
        dialog.set_all(packs.MERGE)
        self.assertEqual({"a": packs.MERGE, "b": packs.LOCAL}, dialog.result_choices())
        dialog.set_all(packs.NEW)
        self.assertEqual({"a": packs.NEW, "b": packs.NEW}, dialog.result_choices())
        self.assertNotIn("Secret lair", " ".join(item.text() for item in dialog.findChildren(QLabel)))

    def own_cards(self):
        for made in (card("town", dm_notes="Secret."), card("vampire", visibility="dm"),
                     card("diary", visibility="private"), card("ring", type="item")):
            library.save_card(self.data / "cards", made)

    def test_export_for_players_then_full(self):
        self.own_cards()
        dialog = packs_dialog.ExportDialog(self.data, views.DM)
        for row in range(dialog.unlocks.count()):
            dialog.unlocks.item(row).setCheckState(Qt.Checked)
        shared = dialog.write(self.root / "out.zip")
        self.assertEqual({"town", "ring"}, set(shared.cards))
        self.assertEqual(["ring"], shared.manifest.identified)
        self.assertIn("Left out: 1 dm only, 1 private", dialog.report_text)
        self.assertEqual(shared, packs.read_pack(self.root / "out.zip"))
        dialog.full.setChecked(True)
        dialog.private.setChecked(True)
        self.assertEqual(4, len(dialog.write(self.root / "full.zip").cards))

    def test_player_export_never_lists_dm_cards_or_offers_full(self):
        self.own_cards()
        dialog = packs_dialog.ExportDialog(self.data, views.PLAYER)
        listed = [dialog.cards.item(row).text() for row in range(dialog.cards.count())]
        self.assertNotIn("Vampire", listed)
        self.assertFalse(dialog.full.isVisibleTo(dialog))

    def test_toggling_a_pack_off_removes_its_cards(self):
        self.open(pack())
        self.dialog.list.item(0).setCheckState(Qt.Unchecked)
        self.assertNotIn("note:loot/inn", self.window.engine.cards)


if __name__ == "__main__":
    unittest.main()

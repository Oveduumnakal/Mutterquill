"""Custom cards, priority and overrides, pack files, updates and exports."""

import dataclasses
import pathlib
import tempfile
import unittest
import zipfile

from mutterquill import library, packs, sharing, views
from mutterquill.custom import CardError, CustomCard, duplicate, from_markdown, to_markdown
from mutterquill.engine import CardEngine, Settings
from mutterquill.matcher import Matcher
from mutterquill.packs import Manifest, Pack, PackError

GRAPPLE = {
    "id": "rule:grappling", "name": "Grappling", "category": "rule", "aliases": ["grapple"], "see_also": [],
    "facts": [], "body": [{"heading": "", "text": "SRD grappling.", "visibility": "player"}],
}
PRONE = {
    "id": "condition:prone", "name": "Prone", "category": "condition", "aliases": [], "facts": [], "body": [],
    "see_also": ["rule:grappling"],
}


def house_rule(**extra):
    values = {"uid": "house-grapple", "title": "House grapple", "type": "rule", "body": "Ours."}
    values.update(extra)
    return CustomCard(**values)


def campaign(version="1", **cards):
    return Pack(Manifest("our-campaign", version, "Our campaign"), {card.uid: card for card in cards.values()})


def card(uid, **extra):
    values = {"uid": uid, "title": uid.title()}
    values.update(extra)
    return CustomCard(**values)


def table(layers, mode=views.DM):
    cards = library.combine([GRAPPLE, PRONE], layers, mode)
    return CardEngine(cards, Matcher(cards), Settings(mode=mode)), {item["id"]: item for item in cards}


class CardFileTest(unittest.TestCase):
    def test_markdown_round_trip(self):
        made = house_rule(triggers=["wrestle"], facts={"Type": "x"}, dm_notes="Secret.", always_auto=True)
        self.assertEqual(made, from_markdown(to_markdown(made)))

    def test_bad_values_are_refused(self):
        for values in ({"uid": "../x"}, {"uid": "x", "type": "script"}, {"uid": "x", "triggers": "fire"}):
            with self.assertRaises(CardError):
                CustomCard(**{"title": "T", **values})

    def test_duplicate_keeps_dm_text_in_dm_notes(self):
        monster = {
            "id": "monster:owlbear", "name": "Owlbear", "category": "monster", "facts": [],
            "body": [{"heading": "Actions", "text": "Beak.", "visibility": "dm"}],
        }
        made = duplicate(monster, "my-owlbear")
        self.assertEqual(("", "monster:owlbear"), (made.body, made.overrides))
        self.assertIn("Beak.", made.dm_notes)


class LibraryTest(unittest.TestCase):
    def test_override_takes_the_triggers_and_links_the_original(self):
        engine, cards = table([("personal", [house_rule(overrides="rule:grappling")])])
        engine.hear("I grapple him", 0)
        self.assertEqual(("rule:personal/house-grapple",), engine.open[0].cards)
        self.assertEqual(["rule:grappling"], cards["rule:personal/house-grapple"]["see_also"])

    def test_suppressing_removes_the_original_and_redirects_links(self):
        engine, cards = table([("personal", [house_rule(overrides="rule:grappling", suppress_base=True)])])
        self.assertNotIn("rule:grappling", cards)
        self.assertEqual(["rule:personal/house-grapple"], cards["condition:prone"]["see_also"])

    def test_dm_only_override_leaves_players_the_original(self):
        rule = house_rule(overrides="rule:grappling", suppress_base=True, visibility="dm")
        engine, cards = table([("personal", [rule])], views.PLAYER)
        engine.hear("I grapple him", 0)
        self.assertEqual(("rule:grappling",), engine.open[0].cards)

    def test_shared_trigger_lists_personal_then_pack_then_srd(self):
        layers = [("personal", [house_rule(triggers=["grapple"])]),
                  ("our-campaign", [card("pack-grapple", type="rule", triggers=["grapple"])])]
        engine, _ = table(layers)
        engine.hear("grapple", 0)
        self.assertEqual(
            ("rule:personal/house-grapple", "rule:our-campaign/pack-grapple", "rule:grappling"), engine.open[0].cards
        )

    def test_links_follow_cards_into_a_pack_and_never_name_hidden_cards(self):
        cards = [card("town", see_also=["npc:personal/vampire", "inn", "spell:nothing"]), card("inn"),
                 card("vampire", type="npc", visibility="dm")]
        for mode, expected in ((views.DM, ["npc:pack/vampire", "note:pack/inn"]), (views.PLAYER, ["note:pack/inn"])):
            _, made = table([("pack", cards)], mode)
            self.assertEqual(expected, made["note:pack/town"]["see_also"], mode)

    def test_clashes_are_reported(self):
        cards = [GRAPPLE, PRONE]
        self.assertEqual(["rule:grappling"], library.find_clashes(house_rule(triggers=["grapple"]), cards))
        self.assertEqual([], library.find_clashes(house_rule(overrides="rule:grappling", triggers=["grapple"]), cards))

    def test_test_box_explains_without_changing_anything(self):
        engine, _ = table([])
        result = engine.assess("roll a save against the grapple")[0]
        self.assertEqual((True, "popup", []), (result.cue, result.decision, engine.open))


class PackFileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)

    def test_write_then_read(self):
        made = campaign(a=card("baron", type="npc", visibility="dm", image="baron.png"))
        made.media["baron.png"] = b"picture"
        packs.write_pack(made, self.root / "p.zip")
        loaded = packs.read_pack(self.root / "p.zip")
        self.assertEqual(made, loaded)
        self.assertEqual((1, True, False), tuple(loaded.summary()[k] for k in ("cards", "has_dm_only", "has_licensed")))

    def test_code_and_escaping_paths_are_refused(self):
        for name in ("run.py", "../evil.md", "cards/../../x.md", "media/x.exe"):
            with zipfile.ZipFile(self.root / "bad.zip", "w") as archive:
                archive.writestr("manifest.json", '{"id": "x", "version": "1", "name": "X"}')
                archive.writestr(name, "data")
            with self.assertRaises(PackError, msg=name):
                packs.read_pack(self.root / "bad.zip")

    def test_unlock_lists_must_hold_text(self):
        with zipfile.ZipFile(self.root / "bad.zip", "w") as archive:
            archive.writestr("manifest.json", '{"id": "x", "version": "1", "name": "X", "identified": [7]}')
        with self.assertRaises(PackError):
            packs.read_pack(self.root / "bad.zip")

    def test_pack_id_cannot_leave_the_packs_folder(self):
        with self.assertRaises(PackError):
            Manifest("../up", "1", "X")

    def install_then_edit(self, **changes):
        first = campaign(a=card("baron", body="Old.", page="1"), b=card("inn", body="Inn."))
        packs.install(self.root, first)
        current, original = packs.load_installed(self.root, "our-campaign")
        current.cards["baron"] = dataclasses.replace(current.cards["baron"], **changes)
        packs.save_installed(self.root, current, original)

    def installed(self):
        return packs.load_installed(self.root, "our-campaign")[0].cards

    def test_update_asks_about_edited_cards_and_writes_nothing(self):
        self.install_then_edit(body="Mine.")
        newer = campaign("2", a=card("baron", body="Theirs.", page="1"))
        with self.assertRaises(packs.NeedsDecision) as raised:
            packs.update(self.root, newer)
        self.assertEqual([("baron", None)], raised.exception.conflicts)
        self.assertEqual({"baron", "inn"}, set(self.installed()))

    def test_override_all_takes_the_new_version(self):
        self.install_then_edit(body="Mine.")
        packs.update(self.root, campaign("2", a=card("baron", body="Theirs.")), default=packs.NEW)
        self.assertEqual(["Theirs."], [item.body for item in self.installed().values()])

    def test_merge_keeps_edits_and_takes_untouched_fields(self):
        self.install_then_edit(body="Mine.")
        packs.update(self.root, campaign("2", a=card("baron", body="Old.", page="9")), default=packs.MERGE)
        self.assertEqual(("Mine.", "9"), (self.installed()["baron"].body, self.installed()["baron"].page))

    def test_merge_asks_when_both_changed_a_field(self):
        self.install_then_edit(body="Mine.")
        newer = campaign("2", a=card("baron", body="Theirs.", page="1"))
        with self.assertRaises(packs.NeedsDecision) as raised:
            packs.update(self.root, newer, default=packs.MERGE)
        self.assertEqual([("baron", "body")], raised.exception.conflicts)
        packs.update(self.root, newer, default=packs.MERGE, field_choices={("baron", "body"): packs.NEW})
        self.assertEqual("Theirs.", self.installed()["baron"].body)

    def test_pack_unlocks_name_its_own_items(self):
        made = Pack(Manifest("loot", "1", "Loot", identified=["ring"]), {"ring": card("ring", type="item")})
        packs.install(self.root / "packs", made)
        self.assertEqual({"magic_item:loot/ring"}, library.load_layers(self.root)[1])

    def test_older_version_is_refused(self):
        packs.install(self.root, campaign("2", a=card("baron")))
        with self.assertRaises(PackError):
            packs.update(self.root, campaign("1.9", a=card("baron")))

    def test_a_damaged_pack_or_card_file_is_skipped_instead_of_stopping_the_app(self):
        library.save_card(self.root / "cards", house_rule())
        (self.root / "cards" / "broken.md").write_text("---\nuid: \"brok", encoding="utf-8")
        for name in ("alpha", "beta"):
            packs.install(self.root / "packs", Pack(Manifest(name, "1", name), {"x": card("x")}))
        (self.root / "packs" / "alpha" / "current.zip").write_bytes(b"cut off")
        layers = library.load_layers(self.root)[0]
        self.assertEqual(["personal", "beta"], [name for name, _ in layers])
        self.assertEqual([house_rule().uid], [made.uid for made in layers[0][1]])
        rows = sharing.installed(self.root)
        self.assertEqual(["alpha (damaged: remove it)", "beta"], [row["name"] for row in rows])
        sharing.remove(self.root, "alpha")
        self.assertEqual(["beta"], [row["id"] for row in sharing.installed(self.root)])

    def test_layers_follow_order_and_skip_disabled_packs(self):
        library.save_card(self.root / "cards", house_rule())
        for name in ("alpha", "beta"):
            packs.install(self.root / "packs", Pack(Manifest(name, "1", name), {"x": card("x")}))
        library.save_pack_list(self.root, ["beta", "alpha"])
        self.assertEqual(["personal", "beta", "alpha"], [name for name, _ in library.load_layers(self.root)[0]])
        library.save_pack_list(self.root, ["beta", "alpha"], ["beta"])
        self.assertEqual(["personal", "alpha"], [name for name, _ in library.load_layers(self.root)[0]])


class ExportTest(unittest.TestCase):
    PACK = campaign(
        a=card("town", dm_notes="The mayor is a vampire.", see_also=["npc:personal/vampire"]),
        b=card("vampire", visibility="dm"),
        c=card("diary", visibility="private"),
        d=card("book-monster", licensed=True),
        e=card("brute", type="monster", facts={"Size": "Large", "Armor class": "15"}),
    )

    def test_export_for_players_removes_dm_material_everywhere(self):
        shared, report = packs.export(self.PACK)
        self.assertEqual({"town", "brute"}, set(shared.cards))
        self.assertEqual(("", []), (shared.cards["town"].dm_notes, shared.cards["town"].see_also))
        self.assertEqual({"Size": "Large"}, shared.cards["brute"].facts)
        self.assertEqual({"vampire": "dm only", "diary": "private", "book-monster": "licensed"}, report.left_out)
        self.assertEqual([packs.COPYRIGHT_WARNING], report.warnings)

    def test_full_export_still_needs_both_confirmations(self):
        shared, report = packs.export(self.PACK, full=True)
        self.assertEqual({"diary": "private", "book-monster": "licensed"}, report.left_out)
        self.assertTrue(shared.cards["town"].dm_notes)
        shared, report = packs.export(self.PACK, full=True, confirm_private=True, confirm_licensed=True)
        self.assertEqual((5, {}), (len(shared.cards), report.left_out))
        self.assertEqual([packs.COPYRIGHT_WARNING], report.warnings)


if __name__ == "__main__":
    unittest.main()

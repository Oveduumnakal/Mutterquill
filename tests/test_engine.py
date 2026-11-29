"""Scoring, popup and tray decisions, focus rules and player-mode filtering."""

import unittest

from mutterquill import engine, scoring, views
from mutterquill.engine import CardEngine, Settings
from mutterquill.matcher import Matcher
from mutterquill.text import tokenize


def card(identifier, name, **extra):
    return {"id": identifier, "name": name, "category": identifier.split(":")[0], "aliases": [], **extra}


CARDS = [
    card("spell:fireball", "Fireball"),
    card("spell:shield", "Shield"),
    card("spell:counterspell", "Counterspell"),
    card("monster:owlbear", "Owlbear"),
    card("monster:troll", "Troll"),
    card("monster:goblin", "Goblin"),
    card("rule:grappling", "Grappling"),
]
FIREBALL = ("spell:fireball",)
SHIELD = ("spell:shield",)
OWLBEAR = ("monster:owlbear",)


def build(cards=CARDS, **settings):
    return CardEngine(cards, Matcher(cards, ["shield", "troll"]), Settings(**settings))


def popped(table):
    return [item.cards for item in table.open]


def chips(table):
    return [item.cards for item in table.tray]


class ScoringTest(unittest.TestCase):
    def test_cue_must_be_close_and_fit_the_category(self):
        tokens = tokenize("I cast the shield")
        self.assertTrue(scoring.has_cue(tokens, 3, 4, {"spell"}))
        self.assertFalse(scoring.has_cue(tokens, 3, 4, {"monster"}))
        far = tokenize("cast one two three four five six shield")
        self.assertFalse(scoring.has_cue(far, 7, 8, {"spell"}))

    def test_slider_moves_both_thresholds(self):
        self.assertEqual((0.65, 0.3), scoring.thresholds(0.5))
        self.assertEqual((0.5, 0.15), scoring.thresholds(1.0))


class PopupTest(unittest.TestCase):
    def test_distinctive_term_pops_up(self):
        table = build()
        table.hear("fireball", 0)
        self.assertEqual([FIREBALL], popped(table))

    def test_common_word_waits_in_the_tray_without_a_cue(self):
        table = build()
        table.hear("grab your shield", 0)
        self.assertEqual(([], [SHIELD]), (popped(table), chips(table)))

    def test_common_word_with_a_cue_pops_and_leaves_the_tray(self):
        table = build()
        table.hear("shield", 0)
        table.hear("I cast shield", 5)
        self.assertEqual(([SHIELD], []), (popped(table), chips(table)))

    def test_party_member_spell_pops_without_a_cue(self):
        table = build(party={"spell:shield"})
        table.hear("shield", 0)
        self.assertEqual([SHIELD], popped(table))

    def test_high_sensitivity_never_pops_a_bare_common_word(self):
        table = build(sensitivity=1.0)
        table.hear("shield", 0)
        table.hear("shield", 1)
        self.assertEqual([], popped(table))

    def test_fuzzy_hit_waits_in_the_tray_until_a_cue_backs_it(self):
        table = build()
        table.hear("fierball", 0)
        self.assertEqual([FIREBALL], chips(table))
        table.hear("I cast fierball", 1)
        self.assertEqual([FIREBALL], popped(table))

    def test_unsure_speech_lowers_the_score(self):
        table = build()
        table.hear("a fireball", 0, certainties=[1.0, 0.2])
        self.assertEqual([FIREBALL], chips(table))

    def test_cooldown_blocks_a_repeat_popup(self):
        table = build()
        table.hear("fireball", 0)
        table.dismiss(FIREBALL, 1)
        table.hear("fireball", 60)
        self.assertEqual([], popped(table))
        table.hear("fireball", 121)
        self.assertEqual([FIREBALL], popped(table))

    def test_mute_ignore_and_category_settings(self):
        for settings in ({"muted": True}, {"ignored": {"spell:fireball"}}, {"categories": {"monster"}}):
            table = build(**settings)
            table.hear("fireball", 0)
            self.assertEqual([], popped(table), settings)

    def test_always_auto_card_pops_without_a_cue(self):
        cards = [card("spell:shield", "Shield", always_auto=True)]
        table = build(cards)
        table.hear("shield", 0)
        self.assertEqual([SHIELD], popped(table))

    def test_dm_only_card_never_reaches_a_player(self):
        cards = [card("monster:troll", "Troll", visibility="dm")]
        table = build(cards, mode=views.PLAYER)
        table.hear("troll", 0)
        self.assertEqual(([], []), (popped(table), chips(table)))


class TieAndNoiseTest(unittest.TestCase):
    CARDS = [card("spell:fireball", "Fireball"), card("spell:fire-bolt", "Fire Bolt"), card("rule:search", "Search"),
             card("equipment:cart", "Cart")]

    def build(self, **settings):
        matcher = Matcher(self.CARDS, ["search", "cart"], ["search"])
        return CardEngine(self.CARDS, matcher, Settings(**settings))

    def test_a_tie_never_pops_and_offers_both(self):
        table = self.build()
        table.hear("I cast fireboll", 0)
        self.assertEqual([], popped(table))
        self.assertEqual({FIREBALL, ("spell:fire-bolt",)}, set(chips(table)))

    def test_the_party_profile_breaks_a_tie(self):
        table = self.build(party={"spell:fire-bolt"})
        table.hear("I cast fireboll", 0)
        self.assertEqual([("spell:fire-bolt",)], popped(table))

    def test_table_talk_words_are_dropped_until_a_cue_backs_them(self):
        table = self.build()
        table.hear("search behind the cart", 0)
        self.assertEqual(([], []), (popped(table), chips(table)))
        table.hear("I use search", 1)
        self.assertEqual([("rule:search",)], popped(table))


class FocusTest(unittest.TestCase):
    def focus_after_second_card(self, rule, delay, pinned=False):
        table = build(focus_rule=rule)
        table.hear("fireball", 0)
        if pinned:
            table.pin(FIREBALL)
        table.hear("owlbear", delay)
        return table.focus.cards

    def test_flash_keeps_focus(self):
        self.assertEqual(FIREBALL, self.focus_after_second_card(engine.FLASH, 60))

    def test_take_unless_pinned(self):
        self.assertEqual(OWLBEAR, self.focus_after_second_card(engine.TAKE_UNLESS_PINNED, 1))
        self.assertEqual(FIREBALL, self.focus_after_second_card(engine.TAKE_UNLESS_PINNED, 1, pinned=True))

    def test_take_after_delay(self):
        self.assertEqual(FIREBALL, self.focus_after_second_card(engine.TAKE_AFTER_DELAY, 10))
        self.assertEqual(OWLBEAR, self.focus_after_second_card(engine.TAKE_AFTER_DELAY, 20))

    def test_open_cards_are_capped_and_pinned_ones_survive(self):
        table = build(max_open=2)
        table.hear("fireball", 0)
        table.pin(FIREBALL)
        table.hear("owlbear", 1)
        table.hear("goblin", 2)
        self.assertEqual([FIREBALL, ("monster:goblin",)], popped(table))
        self.assertEqual([OWLBEAR], table.history)

    def test_old_cards_fade_but_the_focused_one_stays(self):
        table = build(focus_rule=engine.FLASH)
        table.hear("fireball", 0)
        table.hear("owlbear", 1)
        table.tick(1000)
        self.assertEqual([FIREBALL], popped(table))


class ControlTest(unittest.TestCase):
    def test_tap_opens_a_suggestion_and_next_tab_cycles(self):
        table = build()
        table.hear("fireball", 0)
        table.hear("shield", 1)
        table.tap(SHIELD, 2)
        self.assertEqual((SHIELD, []), (table.focus.cards, chips(table)))
        table.next_tab(3)
        self.assertEqual(FIREBALL, table.focus.cards)

    def test_dismissing_the_focused_card_moves_focus(self):
        table = build()
        table.hear("fireball", 0)
        table.hear("owlbear", 30)
        table.dismiss(OWLBEAR, 31)
        self.assertEqual((FIREBALL, [OWLBEAR]), (table.focus.cards, table.history))


class ReloadTest(unittest.TestCase):
    def test_switching_to_player_mode_removes_dm_only_cards_everywhere(self):
        cards = [card("spell:fireball", "Fireball"), card("monster:troll", "Troll", visibility="dm")]
        table = build(cards)
        table.hear("fireball", 0)
        table.hear("troll", 30)
        table.tap(("monster:troll",), 31)
        table.dismiss(("monster:troll",), 32)
        table.tap(("monster:troll",), 33)
        table.settings.mode = views.PLAYER
        table.reload(cards, table.matcher, 34)
        self.assertEqual(([FIREBALL], FIREBALL, [], []), (popped(table), table.focus.cards, table.history, chips(table)))


class ViewTest(unittest.TestCase):
    MONSTER = {
        "id": "monster:owlbear", "name": "Owlbear", "category": "monster", "see_also": ["spell:polymorph"],
        "facts": [
            {"label": "Size", "value": "Large", "visibility": "player"},
            {"label": "Armor class", "value": "13", "visibility": "dm"},
        ],
        "body": [{"heading": "Actions", "text": "Beak.", "visibility": "dm"}],
    }

    def test_player_view_leaves_out_dm_data_and_its_links(self):
        shown = views.view(self.MONSTER, views.PLAYER)
        self.assertEqual(["Size"], [item["label"] for item in shown["facts"]])
        self.assertEqual(([], []), (shown["body"], shown["see_also"]))

    def test_dm_view_has_everything(self):
        shown = views.view(self.MONSTER, views.DM)
        self.assertEqual((2, 1, 1), (len(shown["facts"]), len(shown["body"]), len(shown["see_also"])))


if __name__ == "__main__":
    unittest.main()

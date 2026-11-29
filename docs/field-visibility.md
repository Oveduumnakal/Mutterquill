# Player and DM field visibility

**Status: approved 2026-11-29.** `tools/prepare_srd.py` applies it to `data/srd/cards.json`.

Each fact and body section carries one of three tags:

- `player`: shown in both modes
- `dm`: shown in DM mode only
- `identified`: shown in DM mode, and in player mode once the item is marked identified

| Card type | `player` | `dm` | `identified` |
|---|---|---|---|
| Spell | everything | none | none |
| Condition, rule, class feature, racial trait | everything | none | none |
| Equipment | everything | none | none |
| Monster | name, size, creature type, movement types | AC, hit points, speeds, abilities, challenge and XP, alignment, senses, languages, damage defenses, condition immunities, traits, actions, reactions, legendary actions | none |
| Magic item | name, item type | none | rarity, attunement, description |
| Trap | name | full description | none |

## Choices made

1. **Traps:** player mode shows only the name. The SRD writes DCs and damage inside one block of text, so hiding
   just the DCs means splitting each of the 8 traps by hand.
2. **Magic item rarity:** hidden until identified, because rarity hints at what an item does.
3. **Monster alignment:** hidden from players.
4. **Monsters used as NPCs** (Acolyte, Bandit, Noble and so on): treated like any other monster.

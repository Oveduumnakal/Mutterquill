![Mutterquill: rules at the speed of the table](assets/icons/mutterquill-lockup.png)

# Mutterquill

A local app that listens to your D&D table and pops up SRD 5.1 reference cards when it hears matching terms,
so the DM can stop looking things up mid-game.

> **Status:** early development. There is no download yet; you run it from source. The main window works with
> typed text. Listening to live audio is written but not yet tested.

## Planned features

- **Listens for rules terms** such as "fireball", "grapple" or "smite", from your microphone and from Discord or
  computer audio.
- **Shows reference cards:** sure matches pop up on their own, uncertain ones wait in a suggestion tray.
- **Player and DM modes,** so players are not shown DM-only details.
- **Custom cards** for house rules, NPCs and homebrew, shareable as packs.
- **Portable:** unzip and run on Windows or the Steam Deck (Desktop Mode), with no installer.

## What works so far

- Reference cards built from SRD 5.1, with player and DM views
- Matching, confidence scoring, popups and the suggestion tray
- Custom cards with an editor (pictures, DM notes, test box)
- Party characters entered by hand: their spells are matched more readily and cards say who has them
- Packs for sharing cards: install, update without losing your edits, reorder, and export for players or in full
- Main window with five layouts (focus + tabs, stacked, grid, compact overlay, bottom ticker), suggestion tray,
  search, history, DM and player modes
- Settings: four themes, text size, focus rules, card type filters and an ignore list, saved between runs
- First-run setup: speech model download with a speed check, and microphone and computer audio tests
- Speech-to-text with whisper.cpp, on the graphics chip through Vulkan (AMD, Intel, NVIDIA, Steam Deck) or the
  processor: tested on recorded table audio on a Steam Deck, not yet live or on a Windows graphics card
- The tests run on Linux and Windows for every change. The app itself has not been tried by hand on Windows.

## Try it from source

Tested with Python 3.13 on a Steam Deck.

The window, with a box for typing what was said:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m mutterquill --type
```

Without any extra libraries:

```bash
python3 tools/try_matcher.py "I cast fire ball at the owlbear"
python3 tools/replay.py            # plays a typed session; add --player for the player view
python3 -m unittest -q
```

For speech, build the speech engine once (about 10 minutes; needs cmake, a C++ compiler and the
[Vulkan SDK](https://vulkan.lunarg.com/sdk/home)):

```bash
packaging/whispercpp/build.sh                       # Linux; on Windows: packaging\whispercpp\build.ps1
```

It goes into `build/whispercpp-libs/`, where the app finds it. First-run setup then downloads a speech model into
`models/`. Use the Mic and Discord audio buttons, which are off until you click them. Setup can be run again from
Settings.

## Builds

GitHub Actions builds a Windows folder and a Steam Deck AppImage. They are unsigned test builds, not releases:
Windows SmartScreen will warn about them. On Windows, run `Start Mutterquill.cmd`.

Packaged copies can update themselves from signed releases. This is off until a release key exists; see
[packaging/RELEASING.md](packaging/RELEASING.md).

## Privacy

Mutterquill is being designed to run speech recognition on your own computer. Audio and transcripts will never
be saved or uploaded.

## Offline

After setup, everything is meant to run without an internet connection, including any optional add-ons you download.
The network is planned for downloads only: the speech model, app updates (the check can be switched off) and those
add-ons.

## Fonts

Spectral and Inter are included under the SIL Open Font License; see `assets/fonts/`.

## Game content

Reference cards are built from the System Reference Document 5.1 by Wizards of the Coast LLC, licensed CC-BY 4.0.
See [data/srd/ATTRIBUTION.md](data/srd/ATTRIBUTION.md).

## License

Copyright (C) 2026 Oveduumnakal

Mutterquill is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any
later version. It is distributed without any warranty. See [LICENSE](LICENSE) for the full text.

Mutterquill is an independent project. It is not affiliated with or endorsed by Wizards of the Coast, D&D Beyond,
Roll20 or Discord.

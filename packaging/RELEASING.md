# Releasing

Updates are only installed when they are signed with the release key.

## Once

1. `python3 tools/release.py keygen --private ~/mutterquill-release.key`
2. Back the key file up somewhere safe. Anyone holding it can send updates to every user; losing it means users
   must download the next version by hand.
3. Commit `mutterquill/update_key.py`.

## Each release

1. Raise `__version__` in `mutterquill/__init__.py`, commit and push.
2. Download the two artifacts from the Build workflow. Zip the contents of the Windows `program` folder as
   `Mutterquill-windows-program.zip`.
3. `python3 tools/release.py sign --private ~/mutterquill-release.key --version X.Y.Z
   --windows Mutterquill-windows-program.zip --linux Mutterquill-x86_64.AppImage --out release/`
4. Create a GitHub release tagged `vX.Y.Z` with `update.json`, `update.json.sig`, both files above, and a zip of the
   whole Windows folder for new users.

## Not done yet

Code signing for Windows (SignPath offers it free to open source projects) and a script that does steps 2 to 4.

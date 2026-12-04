"""Saving user files so that a crash or a full disk leaves the old copy whole instead of a cut-off one."""

import os
import pathlib


def write_text(path, text):
    """Write the text to a file beside the target, then swap it in with one rename."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + ".new")
    try:
        staging.write_text(text, encoding="utf-8")
        os.replace(staging, path)
    except OSError:
        staging.unlink(missing_ok=True)
        raise

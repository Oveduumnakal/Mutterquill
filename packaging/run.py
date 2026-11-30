"""Entry point of the packaged app."""

import multiprocessing
import os
import sys

# A windowed Windows program has no console. Libraries that print progress must still have somewhere to write.
for name in ("stdout", "stderr"):
    if getattr(sys, name) is None:
        setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))

from mutterquill.ui.app import main  # noqa: E402

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()

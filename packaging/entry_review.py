"""Frozen Windows entry point for wormspy-review.exe."""

import multiprocessing

from wormspy.app.review import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())

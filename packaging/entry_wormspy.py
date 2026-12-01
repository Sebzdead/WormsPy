"""Frozen Windows entry point for wormspy.exe."""

import multiprocessing

from wormspy.app.main import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())

"""Run the worker regressions offline (fixture credentials, loopback sockets only).

Usage: python ops/tests/run_offline.py [--temp-root PATH]
The same guard is imported by every worker test module (offline_guard.py), so a
plain "python -m unittest discover -s ops/tests" is equally offline; this runner
adds a --temp-root option. No Save Page Now requests or external Wiki/Git
requests can leave this process.
"""
import argparse
import tempfile
import unittest
from pathlib import Path

import offline_guard  # noqa: F401  installs the guard on import


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--temp-root", type=Path)
    args = parser.parse_args()
    if args.temp_root:
        args.temp_root.mkdir(parents=True, exist_ok=True)
        tempfile.tempdir = str(args.temp_root.resolve())
    suite = unittest.defaultTestLoader.discover(str(Path(__file__).parent))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())

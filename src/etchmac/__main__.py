from __future__ import annotations

import argparse

from .app import run


def main() -> int:
    parser = argparse.ArgumentParser(description="Control GRBL-compatible laser engravers from macOS.")
    parser.add_argument("--demo", action="store_true", help="Run with a simulated controller and no hardware.")
    parser.add_argument("--editor", action="store_true", help="Open the editor page on start.")
    arguments = parser.parse_args()
    return run(demo_mode=arguments.demo, open_editor=arguments.editor)


if __name__ == "__main__":
    raise SystemExit(main())

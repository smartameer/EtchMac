# Development

This guide covers setting up, running, testing, and building EtchMac for macOS from source.

## Requirements

- macOS 12 or newer
- Python 3.11 or newer
- Xcode Command Line Tools (for `iconutil` and `sips`, used by the icon build)

## Set up the environment

```bash
git clone https://github.com/smartameer/EtchMac.git
cd EtchMac

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Run the application

```bash
etchmac-macos            # installed entry point
etchmac-macos --demo     # simulated GRBL controller, no hardware
etchmac-macos --editor   # open the Editor page on start
```

Without installing the package:

```bash
PYTHONPATH=src python -m etchmac --demo
```

## Quality checks

Run all checks before opening a pull request. These match `.github/workflows/ci.yml`:

```bash
ruff format --check .
ruff check .
pytest
python -m compileall -q src
```

Tests are hardware-independent. To run them headless:

```bash
QT_QPA_PLATFORM=offscreen pytest -q
```

## Project structure

```text
src/etchmac/
├── __main__.py            # command-line entry point (--demo, --editor)
├── gcode.py               # G-code generation and parsing
├── grbl.py                # GRBL status parser, line framing, stream state machine
├── depth.py, depth_view.py  # 3D depth preview
├── appearance.py          # light and dark appearance handling
├── widgets.py             # shared Qt widgets
└── app/
    ├── window.py          # main window and control state
    ├── features/          # connection, job, machine, projects, artwork, preview actions
    └── ui/                # layout, editor page, project cards, dialogs, theme, SF Symbols

EtchMac.py                 # launcher that runs etchmac from src/
tests/                     # pytest suite
packaging/                 # PyInstaller spec and entry point
scripts/                   # asset, icon, and screenshot generation
docs/                      # safety, troubleshooting, and release guides
```

## Project storage

- Projects are stored in `~/Library/Application Support/EtchMac/Projects` by default.
- The location can be changed in Settings, under the Projects tab.
- Export Project writes a `.zip` containing `project.json` and artwork. Import Project accepts that zip.

## Build the `.app`

```bash
python -m pip install -e ".[build]"
python scripts/generate_assets.py
bash scripts/create_icns.sh
pyinstaller --noconfirm packaging/EtchMac-MacOS.spec
```

The spec writes the bundle to `dist/EtchMac.app`. Icon assets are written to `build/EtchMac.icns`.

## Release

Pushing a `v*` tag runs `.github/workflows/release.yml`. It builds the app, ad-hoc signs it, packages `EtchMac-for-macOS.zip` with a SHA-256 checksum, and publishes a GitHub release.

Before tagging, update the version in `pyproject.toml`, the bundle `version` in `packaging/EtchMac-MacOS.spec`, and `CHANGELOG.md`. Follow `docs/RELEASE_CHECKLIST.md`.

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for connection, GRBL, and preview issues. Read [docs/SAFETY.md](docs/SAFETY.md) before running hardware.

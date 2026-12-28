<p align="center">
  <img src="assets/app-icon-1024.png" alt="EtchMac icon" width="128">
</p>

# EtchMac for macOS

<p>
  <img alt="GRBL 1.1" src="https://img.shields.io/badge/GRBL%201.1-4c8fbd">
  <img alt="Safe Streaming" src="https://img.shields.io/badge/Safe%20Streaming-6ce5a5">
  <img alt="Image -> G-code" src="https://img.shields.io/badge/Image%20--%3E%20G--code-e56b2f">
  <img alt="Opensource" src="https://img.shields.io/badge/Opensource-555555">
</p>

A native macOS controller for GRBL-compatible laser engravers and CNC machines.

EtchMac heavily uses the code of the [alexkypraiou](https://github.com/alexkypraiou/LaserGRBL-MacOS-Controller) and is customised for macOS.

## Features

- **Connection:** USB serial discovery limited to `/dev/cu.*` devices (Bluetooth and debug ports are hidden), 115200 baud, GRBL status and state display.
- **Motion:** Jog X, Y, and Z with selectable step size, home, unlock, and set home (work zero).
- **Laser and feed:** Maximum power (`S` value), feed rate, passes, laser power in watts, spot size, guarded low-power test fire.
- **Air assist:** Toggle flood (`M8`) or mist (`M7`) output; off is `M9`.
- **Artwork:** Import an image and generate G-code in Etch (raster) or Cut (outline) mode. Path order: Serpentine, Unidirectional, or Nearest run (nearest-neighbour with 2-opt refinement). Width, height, resolution, and threshold are configurable.
- **Editor:** Draw shapes and text, then send the result to the Playground.
- **Job control:** Start, pause (feed hold), resume, and abort (feed hold plus soft reset). Lines are streamed one at a time, each waiting for GRBL's `ok`.
- **G-code:** Open, edit, and download as `.nc` with an EtchMac job header. Path preview in 2D, plus a 3D depth view.
- **Projects:** Save, Save As, and Open Playground projects. Export a project as a `.zip`, or import one from File > Import Project.
- **Settings:** Choose where projects are stored.
- **Demo mode:** `etchmac-macos --demo` runs a simulated controller with no hardware.

## Screenshots

### Playground

<p align="center">
  <img src="assets/app-playground.png" alt="EtchMac Playground page" width="100%">
</p>

### Editor

<p align="center">
  <img src="assets/app-editor.png" alt="EtchMac Editor page" width="100%">
</p>

Development setup, build steps, and release notes are in [DEVELOPMENT.md](DEVELOPMENT.md). Read the [Safety Guide](docs/SAFETY.md) before operating hardware.

# Changelog

All notable changes to WormsPy are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-01

WormsPy 2.0 is a complete rewrite of the control, acquisition, calibration, tracking, and review stack as a single-process desktop application, verified on the microscope rig.

### Added
- **Desktop Application (`wormspy`):** PySide6 + pyqtgraph UI (`MainWindow`) featuring dual native-aspect live feeds, log-scale exposure histograms, draggable display level handles, colour LUTs, **Auto levels**, saturation alerts (`>= 65500` for `uint16`, `255` for `uint8`), camera presets (`presets.json`), a non-resizing scrollable right-hand alarm checklist, and a 6-card control bar (`SESSION | STAGE POSITION | CAMERAS | TRACKING | RECORDING | FOCUS & CALIBRATION`).
- **Synchronised Dual-Camera Acquisition:** Exact 1:1 frame-paired acquisition (`hardware` GPIO trigger or frame-locked `software` pacer) supporting Teledyne FLIR Blackfly S (`BFS-U3-*`) and Gen1 Blackfly (`BFLY-U3-*`) cameras, with per-frame `pair_skew_ns` and drop accounting.
- **Self-Describing Open Recording Format:** Raw 16-bit BigTIFF fluorescence (`gcamp.tif`), lossless FFV1 8-bit behaviour video (`brightfield.mkv`), per-frame telemetry/event spine (`frames.csv`), tracking diagnostics (`tracking.csv`), and JSON metadata (`session.json`, `recording.json`), readable via `wormspy.reader` (`open_recording`, `open_session`).
- **Automated Stage Calibration & Inter-Camera Registration:** 6-move unidirectional anti-backlash phase-correlation routine solving per-camera `matrix_px_per_um` and cross-camera `origin_px` (`config/calibration.json`), enabling click-to-centre and cross-camera target overlays.
- **Closed-Loop Velocity-Servo Tracking & Gamepad Control:**
  - `dark_object` estimator (illumination-flattened automatic Otsu threshold with `dark`/`bright` polarity and live **Mask** overlay), `bright_worm` estimator (CLAHE + Otsu core + Canny edge-guided boundary growth), and `bright_marker` estimator.
  - Absolute plate-position velocity servo with feed-forward, deadband, acceleration limiting, plausibility gating, `Target lost` recovery, and instant joystick override.
  - **Hold Focus** (`SetFocus` / `ReturnToFocus`) and firmware-enforced `stage.safe_range_um` limits on Zaber XY/Z controllers.
- **Interactive Stage Position Grid (`StagePositionCard`):** XY motor range grid with dashed quadrant target lines, 1 Hz red-dot position readout, hover coordinates, and click-to-move stage navigation.
- **Session Review & Analysis Pipelines (`wormspy-review`):** Frame-synced dual-channel session browser and playback UI with world trajectory plots, clickable event markers, calcium stats (`median`, `p99.9`, `SNR`, `sat %`, `z-moved %`, `Over time` trace), and background pipeline execution (`World trajectory / Tierpsy`, `RIA-Segmentation export`, `Classical neuron segmentation`).
- **Simulated Rig (`--sim`):** Full closed-loop simulated hardware rig (synthetic crawling worm and calibration slide) for hardware-free testing and development across Windows, macOS, and Linux.
- **Windows Standalone Executables (`wormspy.exe`, `wormspy-review.exe`):** PyInstaller release bundle (`WormsPy-2.0.0-win64.zip`) with drop-in `PySpin` helper (`install-pyspin.bat`) and GitHub Actions release workflow.
- **Documentation & Test Suite:** Comprehensive [`docs/user-guide.md`](docs/user-guide.md), [`docs/recording-format.md`](docs/recording-format.md), [`docs/rework/rig-bringup.md`](docs/rework/rig-bringup.md), [`CONTEXT.md`](CONTEXT.md), ADRs (`docs/adr/`), and automated unit/UI tests (`pytest`, `ruff`).

### Changed
- Replaced the WormsPy 1.0 Flask + Angular web application and standalone `Tracker/` prototype scripts with the unified `wormspy` Python package (`pyproject.toml`, `uv`).
- Switched from independent camera loops and hand-measured FOV constants to paired frame acquisition and calibrated `px -> µm` transforms.

## [1.0.0] - 2026-09-10

Original Flask + Angular release of WormsPy as cited in Wittekindt et al., *Nature Communications* 17:4411 (2026). Preserved permanently on the `legacy-v1` branch and at the `v1-legacy` tag.

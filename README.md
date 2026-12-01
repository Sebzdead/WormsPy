<div align="center">

# WormsPy

**Open-source tracking epifluorescence microscope & acquisition suite for freely moving *C. elegans* and small organisms.**

[![Nature Communications](https://img.shields.io/badge/Nature%20Communications-10.1038%2Fs41467--026--72709--w-0065bd)](https://www.nature.com/articles/s41467-026-72709-w)
[![CI](https://github.com/Sebzdead/WormsPy/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Sebzdead/WormsPy/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/release-v2.0.0-1f883d)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776ab)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE.txt)
[![YouTube Demo](https://img.shields.io/badge/YouTube-Demo%20Video-ff0000?logo=youtube)](https://youtu.be/mhyYDpziSE8)

</div>

<!-- TODO(media): replace media/Wormspy.png with your refreshed WormsPy 2.0 composite PNG (updated desktop UI inset, "Tube Lens" label fix, light card background for GitHub Dark Mode). -->
<p align="center">
  <img src="media/Wormspy.png" alt="WormsPy dual-camera tracking epifluorescence microscope hardware and desktop UI overview" width="900">
</p>

**WormsPy** controls an open-source, dual-camera tracking epifluorescence microscope built to record neural calcium activity and naturalistic behaviour simultaneously in freely moving animals. Because both cameras share a single optical light path via a dual-band dichroic, every raw 16-bit fluorescence frame and lossless brightfield frame are paired 1:1 with the motorised stage coordinates, enabling exact offline reconstruction of world-coordinate trajectories, head posture, and cellular activity.

Originally published in [*Nature Communications* (2026)](https://www.nature.com/articles/s41467-026-72709-w) for *C. elegans* sensory and interneuron imaging, **WormsPy 2.0** is a ground-up single-process desktop rewrite featuring hardware-triggered acquisition, automated stage calibration, closed-loop velocity-servo tracking, an optional whole-plate **WormTraffic** overview window, and an integrated **`wormspy-review`** playback and analysis pipeline launcher.

---

## End-to-End Workflow

```mermaid
flowchart LR
    A["1. Calibrate<br/>(6-move phase corr +<br/>dual-cam registration)"] --> B["2. Locate<br/>(WormTraffic global view<br/>&amp; dual-stick gamepad)"]
    B --> C["3. Track &amp; Record<br/>(1:1 synced BigTIFF +<br/>FFV1 + frames.csv)"]
    C --> D["4. Review<br/>(wormspy-review synced<br/>playback &amp; calcium stats)"]
    D --> E["5. Analyze<br/>(wormspy.reader / Tierpsy /<br/>RIA-Segmentation)"]
```

---

## Try WormsPy 2.0 in 30 Seconds (No Hardware Needed)

WormsPy 2.0 ships with a full closed-loop **simulated rig** (`--sim`): synthetic brightfield + GCaMP cameras, a virtual Zaber stage, a simulated multi-worm **WormTraffic** overview plate, and an on-screen calibration bead slide so you can explore the entire workflow on Windows, macOS, or Linux:

- **Windows (no Python required):** download and unzip `WormsPy-2.0.0-win64.zip` from [GitHub Releases](../../releases), double-click `wormspy.exe`, and click **Launch in Simulator (--sim)** (or double-click `wormspy-review.exe` to browse recordings).
- **From source (`uv`):**

```bash
git clone https://github.com/Sebzdead/WormsPy.git
cd WormsPy
uv run wormspy --sim
```

> [!TIP]
> Don't have `uv` yet? Install it from [docs.astral.sh/uv](https://docs.astral.sh/uv/) — it manages Python 3.11+ and all dependencies automatically.

---

## Science in Action

Examples captured on the WormsPy hardware platform and analyzed with frame-synced stage trajectories. Watch the full hardware & tracking walkthrough on [YouTube](https://youtu.be/mhyYDpziSE8).

<table>
  <tr>
    <td align="center" width="50%">
      <img src="media/WormsPy3.webp" alt="Pansensory GCaMP worm tracked with WormsPy" width="100%">
      <br>
      <sub><b>Pansensory GCaMP tracking:</b> freely crawling <i>C. elegans</i> kept centred in both channels.</sub>
    </td>
    <td align="center" width="50%">
      <img src="media/RIA.webp" alt="RIA interneuron nrD and nrV calcium correlation with head bending" width="100%">
      <br>
      <sub><b>RIA compartmentalized activity:</b> head bending correlated with nrD and nrV calcium dynamics.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="media/VideoFigure.webp" alt="Frame-synced dual-channel recording with stage trajectory" width="100%">
      <br>
      <sub><b>Frame-synced trajectory reconstruction:</b> aligning stage coordinates with posture and neural fluorescence.</sub>
    </td>
    <td align="center" width="50%">
      <img src="media/drosophila.webp" alt="Drosophila larvae expressing jGCaMP8f in muscle tissue" width="100%">
      <br>
      <sub><b>Cross-organism versatility:</b> <i>Drosophila</i> larvae expressing jGCaMP8f in muscle tissue (courtesy of the Ohyama lab, McGill).</sub>
    </td>
  </tr>
</table>

---

## WormsPy 2.0 Capabilities

### 1. Synchronised Dual-Camera Acquisition & Live View

- **Exact 1:1 frame pairing:** The fluorescence camera acts as the acquisition clock and triggers the behaviour camera once per frame over GPIO (`trigger_mode = "hardware"`), or via a frame-locked software pacer (`trigger_mode = "software"`) when no GPIO cable is fitted.
- **Zero silent data loss:** Dropped frames never halt a recording. Missing frames become zero-filled placeholders flagged per frame in `frames.csv`, counted in the header, and surfaced in a non-intrusive right-hand alarm checklist.
- **Live inspection without altering raw data:** Side-by-side feeds at native sensor aspect ratio with log-scale intensity histograms (`0–65535` uint16 / `0–255` uint8), draggable display handles, colour LUTs, **Auto levels**, and real-time saturation warnings (`>= 65500` for `uint16`, `255` for `uint8`).
- **Camera presets:** Save and switch named combinations of frame rate, exposure, and gain from the **CAMERAS** card (`presets.json`), automatically locked during tracking, calibration, and recording.

> **Media slot — Live View & Recording (`media/ui-live-view.png` + MP4 embed):** Drop in `media/ui-live-view.png` and your GitHub-hosted `live-tracking-recording.mp4` link below, then uncomment.
<!--
![WormsPy 2.0 live view during synchronised tracking and recording](media/ui-live-view.png)
https://github.com/user-attachments/assets/<YOUR_LIVE_TRACKING_RECORDING_MP4_ID>
-->

---

### 2. Closed-Loop Tracking, Gamepad Control & Hold Focus

- **Two built-in target estimators:**
  - **Brightfield silhouette (`dark_object`):** Illumination-flattened contrast map with automatic per-frame Otsu thresholding (floored at `k_sigma` × noise), supporting both **Dark on bright** and **Bright on dark** polarity, with a live **Mask** overlay to verify segmentation.
  - **Fluorescent marker (`bright_marker`):** Adaptive `median + k_sigma × noise` detection tracking the brightest sub-pixel spot on a fluorescence channel.
- **Smooth velocity-servo tracking:** Computes an absolute plate setpoint from the stage position *at the exact frame exposure time* plus calibrated pixel error, driving the Zaber stage via velocity commands with feed-forward, deadband, and acceleration ramps.
- **Plausibility gate & automatic recovery:** Physically impossible jumps (debris, eggs, colliding worms) are rejected; after a brief miss window (`Target lost`), the stage ramps smoothly to rest and resumes automatically when the animal reappears.
- **Double-click-to-centre & instant joystick override:** Double-click any feature on either feed to centre it smoothly, or deflect the gamepad left stick at any moment to override tracking without stopping the recording.
- **Hold Focus (`Y` / `A`) & firmware-enforced Z limits:** Focus stays under operator control across shared optics (`Set focus` / `Return to focus`), while `stage.safe_range_um` is enforced both in software and directly inside the Zaber controller firmware (`limit.min` / `limit.max`) so the objective cannot contact the plate.

| Gamepad Control | Default Action | Notes |
|---|---|---|
| **Left stick** | Move XY (`µm/s`) | Proportional with deadzone & expo; overrides tracking while deflected |
| **Right stick (vertical)** | Move Z focus (`µm/s`) | Every Z change during recording is flagged (`z_moved`) in `frames.csv` |
| **X** | Toggle tracking | Starts / stops closed-loop tracking |
| **B** | Toggle recording | Starts / stops a `rec-NNN` span inside the open session |
| **Y** | Set focus | Stores the current Z plane |
| **A** | Return to focus | Moves Z smoothly back to the stored focus plane |

> **Media slot — Tracking, Override & Click-to-Centre (`media/ui-tracking.png` + MP4 embed):** Drop in `media/ui-tracking.png` and your GitHub-hosted `tracking-override-centre.mp4` link below, then uncomment.
<!--
![WormsPy 2.0 closed-loop tracking and mask overlay](media/ui-tracking.png)
https://github.com/user-attachments/assets/<YOUR_TRACKING_OVERRIDE_CENTRE_MP4_ID>
-->

---

### 3. Automated Stage Calibration & Inter-Camera Registration

Hand-measured field-of-view constants are gone. Clicking **Calibrate stage** runs an automated 6-move sequence (`100 µm` steps with a `50 µm` unidirectional anti-backlash approach and `0.8 s` settle) over a textured or fluorescent-bead slide, measures image shifts via phase correlation, and solves each camera's full 2×2 scale/rotation/mirroring matrix (`matrix_px_per_um`) along with inter-camera `origin_px` registration.

Results are written atomically to `config/calibration.json` and snapshotted into every session's `session.json`, powering closed-loop tracking, double-click-to-centre, cross-camera target overlays (green dot + green ring), and exact pixel-to-plate coordinate transforms.

---

### 4. Global Plate View (WormTraffic)

Configure an optional third FLIR overview camera under `[overview]` in `config/rig.toml` (or launch `--sim`) to open the **Global view (WormTraffic)** window from the header:

- **Live multi-worm tracking:** Background subtraction + Hungarian assignment tracks every worm across the whole agar plate in real time.
- **High-magnification FOV overlay:** Displays the objective's current field-of-view rectangle directly on the plate map.
- **Click-to-jump navigation:** Click any tracked worm (or plate coordinate) to slew the Zaber XY stage straight to that animal.
- **Interactive 4-point calibration & legacy import:** Map overview pixels to Zaber XY µm with a 4-point wizard or import an existing `camera_stage_calibration.yaml`.

> **Media slot — WormTraffic Global View (`media/ui-global-view.png`):** Drop in `media/ui-global-view.png` below, then uncomment.
<!--
![WormTraffic global plate overview window with live tracks and FOV box](media/ui-global-view.png)
-->

---

### 5. Session Review & Analysis Pipelines (`wormspy-review`)

Inspect recordings immediately after acquisition and batch-process them without leaving WormsPy:

```bash
uv run --no-sync wormspy-review                                        # opens rig.toml's data_root
uv run --no-sync wormspy-review path/to/WormsPy_data/2026-09-28_N2-3/rec-001
```

- **Session Browser:** Browse and filter all sessions and recordings by **Animal**, **Operator**, **Condition**, duration, and pipeline status.
- **Frame-Synced Playback:** Scrub (`¼×` to `8×`, Space / arrow keys / Page Up-Down for events) across both channels simultaneously with LUTs, level handles, tracked-point overlays, and dropped-frame flags.
- **World Trajectory & Event Markers:** Plots the animal's plate path in stage µm (upgrading automatically to reconstructed Tierpsy world coordinates once run), with clickable amber event markers.
- **Calcium Summary & Time Trace:** Displays `median`, `p99.9`, `SNR`, `sat %`, and `z-moved %`, plus an **Over time** trace synced to the playback cursor.
- **Built-in Pipeline Queue:** Check and configure **World trajectory / Tierpsy**, **RIA-Segmentation export**, or **Classical neuron segmentation** per recording and execute **Run this recording** or **Run all queued** in the background.

> **Media slot — Session Review & Pipelines (`media/ui-review.png`):** Drop in `media/ui-review.png` below, then uncomment.
<!--
![wormspy-review session browser, synced dual-channel playback, trajectory, and analysis pipelines](media/ui-review.png)
-->

---

### 6. Open Recording Format & Python Reader

Every session writes plain, self-describing files that open natively in **Fiji**, **Python**, **MATLAB**, and **Tierpsy** — no proprietary binary blobs:

```text
WormsPy_data/
└── 2026-09-28_N2-3/             # one animal on one plate
    ├── session.json             # metadata, camera settings, calibration snapshot
    └── rec-001/                 # one Record → Stop span
        ├── gcamp.tif            # raw 16-bit BigTIFF (fluorescence role)
        ├── brightfield.mkv      # lossless FFV1 8-bit video (behaviour role)
        ├── frames.csv           # spine: timestamps, stage X/Y/Z, drops, z_moved, events
        ├── tracking.csv         # per-evaluated-frame target, world setpoint, status
        └── recording.json       # summary, drop counts, preset, duration
```

Install the analysis extra (`uv sync --extra analysis`) to load recordings cleanly with `wormspy.reader`:

```python
from wormspy.reader import open_recording

with open_recording("WormsPy_data/2026-09-28_N2-3/rec-001") as rec:
    calcium = rec["gcamp"].array()                # (frames, H, W) uint16, memory-mapped
    valid = rec.valid.to_numpy()                  # False on dropped placeholder frames
    plate_xy = rec.plate_um_batch("brightfield", pts_px)  # vectorised px -> plate µm
    events = list(rec.events)                     # [(frame_index, label), ...]
```

For full schema details and offline CLI tools (`wormspy.analysis.trajectory`, `wormspy.analysis.ria_bridge`, `wormspy.analysis.segmentation`), see [`docs/recording-format.md`](docs/recording-format.md).

---

## Hardware Platform & Publication

| Subsystem | Reference Rig Hardware | Notes |
|---|---|---|
| **Cameras (×2)** | Teledyne FLIR Blackfly S (`BFS-U3-*`) or Gen1 Blackfly (`BFLY-U3-*`) | Dual-camera optical split (`gcamp` clock + `brightfield` follower); GPIO 1:1 trigger or software trigger |
| **Motorised Stages** | Zaber ASCII XY (`2× TSB60E` or `X-NA08A50-S`) + Z (`VSR20A` / `X-MCC1`) | Connected over USB-serial; firmware safe limits enforced at startup |
| **Overview Camera *(optional)*** | Third Teledyne FLIR camera | Enables whole-plate **WormTraffic** tracking & click-to-jump navigation |
| **Controller** | Dual-stick USB/Bluetooth gamepad (`pygame`) | Verified with Google Stadia Controller; axes/buttons configurable in `rig.toml` |
| **Mechanics** | Custom 3D-printed [`Tracking Scope Clamp.stl`](Tracking%20Scope%20Clamp.stl) + cage optics | Full parts list & optical alignment in the *Nature Communications* build guide |

### Publication & Citation

For the complete optical build guide, parts list, and biological validation, please see our paper:
- **Journal:** [*Nature Communications* 17, 4411 (2026)](https://www.nature.com/articles/s41467-026-72709-w)
- **Preprint:** [bioRxiv (2025)](https://www.biorxiv.org/content/10.1101/2025.03.21.644605v1)

If you use WormsPy or any derivative in your research, please cite:

```bibtex
@article{Wittekindt2026,
  author    = {Wittekindt, Sebastian N. and Owens, Hannah and Guisnet, Aur{\'e}lie and Wittekindt, Lennard and Hendricks, Michael},
  title     = {An epifluorescence microscope design for naturalistic behavior and cellular activity in freely moving {Caenorhabditis elegans}},
  journal   = {Nature Communications},
  year      = {2026},
  volume    = {17},
  pages     = {4411},
  doi       = {10.1038/s41467-026-72709-w},
  url       = {https://doi.org/10.1038/s41467-026-72709-w},
  publisher = {Springer Nature}
}
```

---

## Quick Start (Windows Standalone Release & Microscope Rig PC)

### Option A: Windows Standalone Release (No Python Required)

1. Download and unzip `WormsPy-2.0.0-win64.zip` from [GitHub Releases](../../releases).
2. Double-click **`wormspy-review.exe`** to browse and review recordings, or double-click **`wormspy.exe`** to launch acquisition (without hardware/config yet, click **Launch in Simulator (--sim)** in the startup dialog).
3. For microscope rig use:
   - Install the [Spinnaker SDK](https://www.teledynevisionsolutions.com/products/spinnaker-sdk/) (4.x for Python 3.12) from Teledyne FLIR, then drag `spinnaker_python-*-cp312-*-win_amd64.whl` onto **`install-pyspin.bat`** (populates `pyspin\PySpin\` next to `wormspy.exe`).
   - Copy `config\rig.example.toml` to `config\rig.toml` and fill in your camera serial numbers, trigger mode (`"hardware"` or `"software"`), Zaber COM ports, and `[stage.safe_range_um] z`.

### Option B: Running from Source (`uv`)

> **Platform support:** Windows (verified microscope rig) and macOS/Linux (development, offline review/analysis, and `--sim`). Requires **Python 3.11+**.

1. **Install prerequisites:** Install the [Spinnaker SDK](https://www.teledynevisionsolutions.com/products/spinnaker-sdk/) (4.x for Python 3.12) from Teledyne FLIR and [uv](https://docs.astral.sh/uv/).
2. **Create the environment & install Spinnaker's wheel:**
   ```bash
   git clone https://github.com/Sebzdead/WormsPy.git
   cd WormsPy
   uv sync --extra zaber --extra gamepad --extra analysis
   uv pip install spinnaker_python-<version>.whl
   ```
   *(The `spinnaker_python` wheel ships with the Spinnaker SDK and must match your Python version, e.g. `cp312`. Add `--extra tierpsy` if exporting Tierpsy `_skeletons.hdf5` files.)*
3. **Configure your rig:**
   Copy [`config/rig.example.toml`](config/rig.example.toml) to `config/rig.toml` and fill in your camera serial numbers, trigger mode (`"hardware"` or `"software"`), Zaber serial ports, and — critically — `[stage.safe_range_um] z` for your objective clearance.
4. **Launch WormsPy** (close SpinView and Zaber Launcher first):
   ```bash
   uv run --no-sync wormspy
   ```
   *(Pass `--no-sync` so `uv` keeps the manually installed `spinnaker_python` wheel and extras.)*

### Building the Windows `.exe` Bundle Locally

- **MIT-clean release zip (drop-in `pyspin/`):** `powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1`
- **Self-contained lab build (bundles `PySpin` from `.venv`):** `powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1 -BundlePySpin`

See the **[User Guide](docs/user-guide.md)** for full step-by-step operation and tuning, and the **[Rig Bring-Up Checklist](docs/rework/rig-bringup.md)** for hardware verification.

---

## What's New in WormsPy 2.0

| Area | WormsPy 1.0 (`legacy-v1`) | WormsPy 2.0 (`main`) |
|---|---|---|
| **Architecture** | Flask backend + Angular browser UI | Single-process PySide6 + pyqtgraph desktop application |
| **Camera Sync** | Independent acquisition loops | 1:1 hardware GPIO trigger (`hardware`) or frame-locked software trigger (`software`) with per-frame drop & skew accounting |
| **Calibration** | Hand-measured FOV constants | Automated 6-move anti-backlash phase-correlation + cross-camera registration (`calibration.json`) |
| **Tracking** | Relative stage steps | Absolute world-position velocity servo with feed-forward, Otsu silhouette / marker estimators, and instant joystick override |
| **Plate Overview** | Separate prototype script | Integrated **WormTraffic** Global View window with FOV overlay & click-to-jump stage control |
| **Post-Acquisition** | External scripts | Built-in `wormspy-review` player, `wormspy.reader` library, and queued Tierpsy / RIA / neuron pipelines |
| **Development & Testing** | Hardware required | Full closed-loop simulated rig (`--sim`) + automated unit/UI test suite |

The original Flask + Angular version cited in *Nature Communications* (2026) remains permanently preserved on the **`legacy-v1`** branch and at the **`v1-legacy`** tag. See [`CHANGELOG.md`](CHANGELOG.md) for full release notes.

---

## Architecture, Development & License

- **Source & tests:** Application code lives in [`src/wormspy/`](src/wormspy) and tests in [`tests/`](tests).
  ```bash
  uv run ruff check
  uv run pytest
  ```
- **Documentation:** Domain glossary in [`CONTEXT.md`](CONTEXT.md) and architecture decision records in [`docs/adr/`](docs/adr).
- **Hardware extensibility:** Cameras, stages, and gamepads sit behind clean interfaces (`Camera`, `Stage`, `Gamepad`) in [`src/wormspy/core/`](src/wormspy/core) and [`src/wormspy/hardware/`](src/wormspy/hardware) so alternative hardware can be adapted without touching acquisition, tracking, or UI code.

WormsPy was developed by Sebastian Wittekindt and Lennard Wittekindt at McGill University, funded by the Canadian Institutes of Health Research (CIHR). Released under the [MIT License](LICENSE.txt).

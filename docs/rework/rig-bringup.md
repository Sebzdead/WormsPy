# Rig bring-up checklist

The FLIR and Zaber adapters are tested against fakes of their SDKs. Anything that depends on
real devices is checked here, by hand, on the rig PC. Work top to bottom; each step assumes the
ones before it passed.

## 1. Install

- [x] Spinnaker SDK **4.x** (4.4.0.246) installed so a Python 3.12 (`cp312`) wheel is available, and SpinView sees both cameras.
- [x] `uv sync --extra zaber --extra gamepad --extra analysis`
- [x] `uv pip install spinnaker_python-4.4.0.246-cp312-cp312-win_amd64.whl`, using the wheel matching the venv's Python (`cp312-cp312-win_amd64`). `uv run --no-sync python -c "import PySpin"` works.
      *(Use `--no-sync` on `uv run` so `uv` does not uninstall `spinnaker_python` or optional extras.)*
- [x] `config/rig.toml` copied from `rig.example.toml`, with both camera serials (`26166376` clock, `22542341` follower) and both Zaber ports (`COM6` XY, `COM3` Z) filled in.
- [x] Close SpinView and Zaber Launcher before starting WormsPy. Each holds the devices exclusively.

## 2. Trigger wiring (ADR 0006)

The defaults follow FLIR's Blackfly S synchronisation app note: the clock camera outputs
ExposureActive on **Line2**, with its 3.3 V enabled, and the follower triggers on **Line3**
(or **Line0** on Gen1 Blackfly `BFLY-U3-*`), rising edge. While no GPIO cable is fitted,
`trigger_mode = "software"` paces the follower frame-locked from software (verified with
0 dropped frames in smoke tests and 60 s recordings).

- [ ] Start WormsPy (`uv run --no-sync wormspy`) with `trigger_mode = "hardware"` and press **Start live**. Both feeds update.
- [ ] Unplug the GPIO cable. The behaviour feed freezes while fluorescence keeps running, and
      the missing-frames alarm appears. Plug it back in and confirm the alarm clears.
- [ ] If the behaviour feed is frozen from the start, set `follower_trigger_line`
      / `clock_output_line` in rig.toml (`Line0` for Gen1 `BFLY-U3-*`) and restart.

## 3. Pairing and frame IDs

A 60 s tracked recording (`600/600` frames) passed with `0` dropped frames in `trigger_mode = "software"`. Run the full soak checks below once the GPIO trigger cable is fitted:

- [ ] Record for **10 minutes** at 10 Hz. There must be no frames-dropped alarm, and in
      `frames.csv` no row may have a `dropped` flag.
- [ ] `pair_skew_ns` in `frames.csv` stays within a few hundred µs, and does not grow over
      the recording.
- [ ] No `pairing_suspect` alarm. It fires if paired frames were captured more than half a
      frame apart, which would mean the two cameras' frame IDs are misaligned.
- [ ] Stop and restart the live view 5 times, recording a few seconds each time. The same
      three checks hold every time.

## 4. Pixel data

- [x] Fluorescence is `uint16` in the TIFF. Verified on `BFS-U3-70S7M` (`26166376`) in `Mono16`
      with `2×2` sum binning: saturated pixels clip around `65507` rather than `65535`.
      `wormspy.core.frames.saturation_ceiling` (`UINT16_SATURATION_CEILING = 65500`) now flags
      saturation across both `LiveView` and `compute_calcium_stats` (covering `65507`, `65520`,
      and `65535`), while keeping `0–65535` histogram bounds.
- [ ] The exposure and gain in the camera match rig.toml (SpinView, after closing WormsPy).

## 5. Stage (ADR 0005)

- [x] No "No stage" or unhomed-axis alarm at startup (home the axes in Zaber Launcher if
      warned).
- [x] In Windows Device Manager, set the FTDI USB-serial **Latency Timer** to **1 ms** on the
      Zaber COM ports (`COM6` verified at `1 ms` in the registry).
- [x] Zaber Launcher / startup safe limits configured equal to `stage.safe_range_um` (`x = [0, 50800]`, `y = [0, 50800]`, `z = [0, 20000]`).
- [ ] **Z safe range:** with the objective raised, drive Z toward each end of the range with
      the joystick. It stops at the configured limit, clear of the plate and holder.
- [x] The XY readout in the header changes by the expected distance for a known move.
- [ ] The **STAGE POSITION** grid red dot tracks XY moves at ~1 Hz, and clicking inside the grid slews the XY stage smoothly within `stage.safe_range_um`.

## 6. Gamepad

- [x] Left stick moves XY, right stick moves Z, both in the expected directions (Google Stadia Controller verified on default axes `0, 1, 3`).
- [x] X toggles tracking, B toggles recording, A returns to focus, Y sets focus (buttons `0, 1, 2, 3`).

## 7. Calibration and tracking

- [x] With the calibration slide under the objective, **Calibrate stage** completes and writes
      `config/calibration.json` atomically (`gcamp` residual `1.96 px`, `brightfield` residual
      `3.19 px`, `registered = True`). Uses unidirectional anti-backlash approach (`50 µm`
      backoff, `300 µm/s`, `600 µm/s²`, `0.8 s` settle) and `max_residual_px = 5.0` for open-loop
      `X-NA08A50-S` repeatability, locking out gamepad XY during automated moves.
- [x] Double-clicking a feature in either feed centres it smoothly (with momentary gamepad XY lockout).
- [x] Live worm tracking, recording, and review UI (`wormspy-review`) verified on the rig (run an extended 5-minute tracking soak if tuning servo gains further).

## Rig bring-up notes (2026-11-28)

- **Rig hardware:** Clock/fluorescence camera `26166376` (`Blackfly S BFS-U3-70S7M`, `binning = 2`, default `80 ms` / `+6 dB`), follower/behaviour camera `22542341` (Gen1 `Blackfly BFLY-U3-23S6M`, `binning = 1`, default `20 ms` / `+6 dB`), XY stages `2× X-NA08A50-S` (`COM6`), Z stage `X-MCC1` (`COM3`), `Google Stadia Controller`, recordings stored under `D:/WormSpy_Video`.
- **Fixes applied during bring-up:**
  - `src/wormspy/hardware/flir.py`: `GetNodeMap()` fallbacks for Gen1 `BFLY-U3-*` nodes (`AcquisitionFrameRateEnabled`, `ChunkSelector=FrameCounter`, `Timestamp` latch, `TriggerSoftware`, optional `TriggerOverlap`).
  - `src/wormspy/hardware/rig.py` & `src/wormspy/config.py`: Added `trigger_mode = "hardware" | "software"` (frame-locked pacer for running without a GPIO cable), per-camera `binning`, and relative `[paths]` resolution against `rig.toml`.
  - `src/wormspy/calibration/routine.py`, `src/wormspy/hardware/zaber.py`, `src/wormspy/control/gamepad.py`, `src/wormspy/app/executor.py`: Smooth trapezoidal moves, unidirectional `50 µm` anti-backlash approach, `0.8 s` settle, `max_residual_px = 5.0`, atomic `calibration.json` save, and gamepad XY lockout during calibration / double-click-to-centre.
  - `src/wormspy/ui/main_window.py`: Moved `AlarmBar` into a scrollable right-hand checklist with individual checkboxes and **Clear all** so alarms never resize the live feeds.
  - `src/wormspy/core/frames.py`, `src/wormspy/ui/live_view.py`, `src/wormspy/review.py`: Added `saturation_ceiling` (`UINT16_SATURATION_CEILING = 65500`) so `LiveView` and `compute_calcium_stats` catch `2×2` sum-binned `uint16` clipping around `65507`.

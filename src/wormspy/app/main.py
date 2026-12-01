"""The launcher: `wormspy` on the rig, `wormspy --sim` anywhere (or `python -m wormspy`).

Builds the state store, rig (the FLIR cameras and Zaber stage, or the simulated rig), executor,
gamepad controller and window, and shuts all of them down cleanly when the window closes. If
the rig's hardware can't be opened as configured, it stops with a message saying what to fix.
"""

import argparse
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from wormspy.app.executor import Executor
from wormspy.app.runtime import (
    app_icon_path,
    app_root,
    default_config_path,
    should_show_gui_errors,
)
from wormspy.config import RigConfig, load_config
from wormspy.control import AppState, StateStore
from wormspy.control import commands as C
from wormspy.control import events as E
from wormspy.control.gamepad import GamepadController
from wormspy.core.frames import FrameHub
from wormspy.overview.calibration import OverviewCalibration
from wormspy.overview.worker import OverviewWorker
from wormspy.presets import DEFAULT_PRESET, load_presets
from wormspy.sim.handle import SimRigHandle
from wormspy.sim.overview import SimOverviewCamera
from wormspy.sim.render import ImageGeometry
from wormspy.sim.rig import ChannelSpec, SimRig
from wormspy.sim.stage import SimStage
from wormspy.sim.worm import SyntheticWorm

DEFAULT_CONFIG = Path("config/rig.toml")
# The reference rig: 1920×1200 px at ~0.75 µm/px → 1440 × 900 µm field of view.
SIM_GEOMETRY = ImageGeometry(width_px=1920, height_px=1200, um_per_px=0.75, rotation_deg=1.5)
# The behaviour camera sits slightly off the calcium camera, as on a real rig; calibration
# with the slide measures the offset (ADR 0009).
SIM_BEHAVIOUR_GEOMETRY = ImageGeometry(width_px=1920, height_px=1200, um_per_px=0.75,
                                       rotation_deg=2.1, offset_px=(14.0, -9.0))


@dataclass
class App:
    window: object
    store: StateStore
    executor: Executor
    rig: object                    # HardwareRig or SimRigHandle
    gamepad: GamepadController | None = None
    slide_action: object = None
    overview_worker: OverviewWorker | None = None
    overview_window: object = None
    _closed: bool = field(default=False, repr=False)

    def shutdown(self) -> None:
        """Tracker off, recording closed, acquisition stopped, threads joined. Idempotent."""
        if self._closed:
            return
        self._closed = True
        if self.overview_window is not None:
            self.overview_window.close()
        if self.overview_worker is not None:
            self.overview_worker.stop()
        self.store.dispatch(C.Shutdown())
        self.executor.wait_idle()
        if self.gamepad is not None:
            self.gamepad.stop()
        self.executor.close()
        close = getattr(self.rig, "close", None)
        if close is not None:
            close()                # cameras, Spinnaker system, stage connections


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wormspy", description=__doc__.splitlines()[0])
    parser.add_argument("--sim", action="store_true",
                        help="run against the simulated rig instead of the hardware")
    parser.add_argument("--config", type=Path, default=default_config_path(),
                        help="rig.toml (default: config/rig.toml; defaults if absent)")
    parser.add_argument("--sim-speed", type=float, default=1.0,
                        help="simulated time per real second (sim only)")
    return parser


def _parse(argv: list[str]) -> argparse.Namespace:
    return _build_parser().parse_args(argv)


def _sim_rig(config: RigConfig, speed: float) -> SimRigHandle:
    safe = config.stage.safe_range_um
    centre = {axis: (lo + hi) / 2 for axis, (lo, hi) in safe.items()}
    stage = SimStage(safe, config.stage.max_speed_um_s, centre)
    worm = SyntheticWorm(seed=0, start_um=(centre["x"], centre["y"]), speed_um_s=150.0)
    rig = SimRig(worm, stage, ChannelSpec(SIM_GEOMETRY, "fluorescence", noise_sigma=300.0),
                 ChannelSpec(SIM_BEHAVIOUR_GEOMETRY, "behaviour", noise_sigma=4.0),
                 fps=config.cameras.settings.fps)
    overview = SimOverviewCamera(rig, safe_range_um=safe, fps=max(2.0, config.overview.fps))
    return SimRigHandle(rig, clock_name="gcamp", follower_name="brightfield", speed=speed,
                        settings=config.cameras.settings, overview_camera=overview)


def _gamepad(config: RigConfig, stage, store) -> GamepadController | None:
    try:
        from wormspy.hardware.gamepad_pygame import PygameGamepad
        pad = PygameGamepad(axes=config.gamepad.axes, buttons=config.gamepad.button_indices)
    except ImportError:
        return None
    controller = GamepadController(pad, stage, store.dispatch, config.gamepad.sticks,
                                   config.gamepad.buttons)
    controller.start()
    return controller


def _disk_free(path: Path) -> float | None:
    for candidate in (path, *path.parents):
        if candidate.exists():
            return float(shutil.disk_usage(candidate).free)
    return None


def _hardware_rig(config: RigConfig):
    from wormspy.config import ConfigError
    from wormspy.hardware.flir import HardwareError
    from wormspy.hardware.rig import open_rig
    try:
        return open_rig(config)
    except (HardwareError, ConfigError) as exc:
        raise SystemExit(f"wormspy: {exc}") from exc


def _views(rig) -> tuple[tuple[str, str], tuple[str, str]]:
    """Behaviour on the left, fluorescence on the right (as in v1)."""
    channels = sorted((rig.clock_channel, rig.follower_channel),
                      key=lambda ch: ch.role != "behaviour")
    return tuple((ch.name, _label(ch.name)) for ch in channels)


def _label(channel: str) -> str:
    """A channel name as operators write it: "gcamp" -> "GCaMP", "brightfield" -> "Brightfield"."""
    known = {"gcamp": "GCaMP", "dsred": "DsRed", "rfp": "RFP", "gfp": "GFP"}
    return known.get(channel.lower(), channel.replace("_", " ").title())


def build(argv: list[str]) -> App:
    args = _parse(argv)
    from PySide6.QtGui import QAction  # Qt only once we know we are building a UI
    from PySide6.QtWidgets import QApplication

    from wormspy.ui import theme
    from wormspy.ui.bridge import StateBridge
    from wormspy.ui.main_window import MainWindow, StatusInfo
    from wormspy.ui.overview_window import OverviewWindow

    theme.apply(QApplication.instance())

    try:
        config = load_config(args.config)      # a missing file means all defaults
    except ValueError as exc:                  # ConfigError names the offending key
        raise SystemExit(f"wormspy: {exc}") from exc
    rig = _sim_rig(config, args.sim_speed) if args.sim else _hardware_rig(config)
    alarms = [("hardware", w) for w in getattr(rig, "warnings", ())]
    try:
        presets = load_presets(config.paths.presets, rig.settings)
    except ValueError as exc:
        presets = ((DEFAULT_PRESET, rig.settings),)
        alarms.append(("presets", f"{exc}. Only the Default preset is available."))
    ordered_channels = sorted((rig.clock_channel, rig.follower_channel),
                              key=lambda ch: ch.role != "behaviour")
    channel_sources = tuple((ch.name, _label(ch.name), ch.role) for ch in ordered_channels)
    default_source = next((ch.name for ch in ordered_channels if ch.role == "behaviour"),
                          rig.clock_channel.name)
    store = StateStore(AppState(camera_settings=rig.settings, preset=DEFAULT_PRESET,
                                presets=presets, source_channel=default_source,
                                polarity=config.tracking.dark_object.polarity))
    hub = FrameHub()
    gamepad = _gamepad(config, rig.stage, store)
    if not args.sim and gamepad is None:
        alarms.append((
            "gamepad",
            ("No gamepad support (pygame is not installed; run `uv sync --extra gamepad` "
             "and launch with `uv run --no-sync wormspy`)."),
        ))
    for kind, message in alarms:
        store.dispatch(E.AlarmRaised(kind=kind, message=message))
    executor = Executor(store, rig, hub, data_root=config.paths.data_root,
                        calibration_path=config.paths.calibration,
                        presets_path=config.paths.presets,
                        estimators={"dark_object": config.tracking.dark_object,
                                    "bright_worm": config.tracking.bright_worm,
                                    "bright_marker": config.tracking.bright_marker},
                        servo=config.tracking.servo,
                        override=(lambda: gamepad.xy_active) if gamepad else (lambda: False),
                        reset_gamepad=gamepad.reset if gamepad else None,
                        lock_gamepad_xy=gamepad.set_xy_locked if gamepad else None)

    def status() -> StatusInfo:
        sample = executor.poller.latest()
        xyz = None if sample is None else (sample.x_um, sample.y_um, sample.z_um)
        return StatusInfo(xyz_um=xyz, disk_free_bytes=_disk_free(config.paths.data_root),
                          recording_elapsed_s=executor.recording_elapsed_s())

    if args.sim:
        left, right = ("brightfield", "Brightfield"), ("gcamp", "Fluorescence")
    else:
        left, right = _views(rig)
    labels = (_label(rig.clock_channel.name), _label(rig.follower_channel.name))

    overview_worker: OverviewWorker | None = None
    initial_overview_calib: OverviewCalibration | None = None
    overview_cam = getattr(rig, "overview_camera", None)
    if overview_cam is not None:
        overview_worker = OverviewWorker(
            overview_cam, config.overview,
            on_error=lambda reason: store.dispatch(
                E.AlarmRaised(kind="overview", message=f"Overview camera error: {reason}")),
            on_recover=lambda: store.dispatch(E.AlarmCleared(kind="overview")),
        )
        if config.paths.overview_calibration.exists():
            try:
                initial_overview_calib = OverviewCalibration.load(config.paths.overview_calibration)
            except (OSError, ValueError, KeyError) as exc:
                store.dispatch(E.AlarmRaised(
                    kind="overview", message=f"Could not load overview calibration: {exc}"))
        elif hasattr(overview_cam, "sim_calibration"):
            initial_overview_calib = overview_cam.sim_calibration()

    app = App(window=None, store=store, executor=executor, rig=rig, gamepad=gamepad,
              overview_worker=overview_worker)

    def stage_xy() -> tuple[float, float] | None:
        sample = executor.poller.latest()
        return None if sample is None else (sample.x_um, sample.y_um)

    def open_overview() -> None:
        if overview_worker is None:
            return
        if app.overview_window is None:
            app.overview_window = OverviewWindow(
                StateBridge(store), overview_worker, stage_position=stage_xy,
                calibration_path=config.paths.overview_calibration,
                initial_calibration=initial_overview_calib)
        app.overview_window.start_overview()
        app.overview_window.show()
        app.overview_window.raise_()
        app.overview_window.activateWindow()

    window = MainWindow(StateBridge(store), hub, left=left, right=right, status=status,
                        overlay=executor.tracking_overlay, camera_labels=labels,
                        channel_sources=channel_sources,
                        on_open_overview=open_overview if overview_worker is not None else None)
    slide = None
    if args.sim:
        window.setWindowTitle("WormsPy — simulated rig")
        slide = QAction("Calibration slide under the objective", window, checkable=True)
        slide.toggled.connect(lambda on: setattr(rig.rig, "target", bool(on)))
        window.menuBar().addMenu("Simulator").addAction(slide)
    else:
        window.setWindowTitle("WormsPy")

    app.window = window
    app.slide_action = slide
    window.closing.connect(app.shutdown)
    return app


def _apply_app_icon(qt) -> None:
    from PySide6.QtGui import QIcon

    icon = app_icon_path()
    if icon is not None:
        qt.setWindowIcon(QIcon(str(icon)))


def _handle_startup_error(message: str, argv: list[str], config_path: Path) -> list[str] | None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox()
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle("WormsPy — Could not start")
    box.setText(message)
    if config_path.exists():
        hint = f"Configuration file: {config_path}"
    else:
        hint = (
            f"No rig configuration found at {config_path}.\n"
            f"Copy {config_path.parent / 'rig.example.toml'} to {config_path} "
            "and set your camera serials and Zaber COM ports."
        )
    box.setInformativeText(hint)

    sim_btn = None
    if "--sim" not in argv:
        sim_btn = box.addButton("Launch in Simulator (--sim)", QMessageBox.ButtonRole.AcceptRole)
    open_btn = box.addButton("Open config folder", QMessageBox.ButtonRole.ActionRole)
    box.addButton("Close", QMessageBox.ButtonRole.RejectRole)
    box.exec()

    clicked = box.clickedButton()
    if sim_btn is not None and clicked is sim_btn:
        return [*argv, "--sim"]
    if clicked is open_btn:
        target = config_path.parent if config_path.parent.exists() else app_root()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))
    return None


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication, QMessageBox

    from wormspy.ui import theme

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    theme.apply(qt)
    _apply_app_icon(qt)
    try:
        app = build(raw_argv)
    except SystemExit as exc:
        if not (should_show_gui_errors() and isinstance(exc.code, str) and exc.code):
            raise
        parsed, _ = _build_parser().parse_known_args(raw_argv)
        retry_argv = _handle_startup_error(exc.code, raw_argv, parsed.config)
        if retry_argv is None:
            return 1
        try:
            app = build(retry_argv)
        except SystemExit as retry_exc:
            if isinstance(retry_exc.code, str) and retry_exc.code:
                QMessageBox.critical(None, "WormsPy — Could not start", retry_exc.code)
                return 1
            raise
    app.window.resize(1600, 900)
    app.window.show()
    return qt.exec()


if __name__ == "__main__":
    raise SystemExit(main())

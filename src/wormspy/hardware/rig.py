"""HardwareRig: the real cameras and stage behind the RigHandle interface (ADR 0005/0006).

`open_rig` opens everything once at startup: the two FLIR cameras by serial (configured for the
1:1 hardware trigger) and the Zaber stage. A missing camera is fatal, with a message saying
what to fix. A missing stage is not: the app runs with a NullStage and reports why in
`warnings`, so imaging still works while the stage is being sorted out.
"""

import threading
import time
from collections.abc import Callable

from wormspy.acquisition.recorder import ChannelConfig
from wormspy.config import CameraConfig, CamerasConfig, RigConfig
from wormspy.core.stage import NullStage, Stage
from wormspy.hardware.flir import FlirCamera, FlirSystem, HardwareError
from wormspy.presets import CameraSettings


class HardwareRig:
    def __init__(self, clock: FlirCamera, follower: FlirCamera, cameras: CamerasConfig,
                 stage: Stage, closers: tuple[Callable[[], None], ...] = (),
                 warnings: tuple[str, ...] = (),
                 overview_camera: FlirCamera | None = None) -> None:
        self.clock_camera, self.follower_camera = clock, follower
        self.overview_camera = overview_camera
        self.clock_channel = ChannelConfig(cameras.clock.name, cameras.clock.role, clock.shape)
        self.follower_channel = ChannelConfig(cameras.follower.name, cameras.follower.role,
                                              follower.shape)
        self.fps = cameras.fps
        self.settings = cameras.settings
        self.stage = stage
        self._closers = closers
        self._trigger_mode = cameras.trigger_mode
        self._pacer_stop = threading.Event()
        self._pacer_thread: threading.Thread | None = None
        if self._trigger_mode == "software":
            clock.configure_as_software_trigger()
            follower.configure_as_software_trigger()
            self.warnings = (
                *warnings,
                ("Cameras running in software-trigger mode (no GPIO cable); frame sync is "
                 "~1-2 ms instead of hardware-locked."),
            )
        else:
            self.warnings = warnings
            clock.configure_as_clock(cameras.fps, cameras.clock_output_line)
            follower.configure_as_follower(cameras.follower_trigger_line)

    def apply_settings(self, settings: CameraSettings) -> None:
        """New frame rate, exposures and gains. Call only while stopped.

        The camera caps the frame rate by the current exposure, and the exposure by the current
        frame rate. So when speeding up, shorten the exposures first; when slowing down, lower
        the frame rate first.
        """
        def exposures() -> None:
            self.clock_camera.set_exposure(settings.clock_exposure_us, settings.clock_gain_db)
            self.follower_camera.set_exposure(settings.follower_exposure_us,
                                              settings.follower_gain_db)
        if self._trigger_mode == "software":
            exposures()
        elif settings.fps > self.fps:
            exposures()
            self.clock_camera.set_frame_rate(settings.fps)
        else:
            self.clock_camera.set_frame_rate(settings.fps)
            exposures()
        self.settings, self.fps = settings, settings.fps

    def now(self) -> float:
        return time.monotonic()        # FlirCamera maps device timestamps onto this clock

    def start(self) -> None:
        """Arm the follower first, so it sees the clock's very first exposure."""
        self.follower_camera.begin()
        try:
            self.clock_camera.begin()
        except Exception:
            self.follower_camera.end()
            raise
        if self._trigger_mode == "software":
            self._pacer_stop.clear()
            self._pacer_thread = threading.Thread(
                target=self._run_software_pacer, name="software-trigger-pacer", daemon=True)
            self._pacer_thread.start()

    def _run_software_pacer(self) -> None:
        sent = 0
        next_t = time.monotonic()
        wait_timeout = max(0.5, 2.0 / self.fps)
        while not self._pacer_stop.is_set():
            if sent > 0:
                self.clock_camera.wait_for_frames(sent, wait_timeout)
                if self._pacer_stop.is_set():
                    return
                self.follower_camera.wait_for_frames(sent, wait_timeout)
                if self._pacer_stop.is_set():
                    return
            if self._pacer_stop.wait(max(0.0, next_t - time.monotonic())):
                return
            try:
                self.clock_camera.software_trigger()
                self.follower_camera.software_trigger()
            except Exception:
                if self._pacer_stop.is_set():
                    return
                raise
            sent += 1
            now = time.monotonic()
            next_t = max(next_t + 1.0 / self.fps, now)

    def stop(self) -> None:
        if self._pacer_thread is not None:
            self._pacer_stop.set()
            if self._pacer_thread is not threading.current_thread():
                self._pacer_thread.join()
            self._pacer_thread = None
        self.clock_camera.end()        # no more triggers, then the follower
        self.follower_camera.end()

    def close(self) -> None:
        self.stop()
        if self.overview_camera is not None:
            self.overview_camera.end()
        for close in self._closers:
            close()


def _zaber(config: RigConfig) -> Stage:
    from wormspy.hardware.zaber import ZaberStage
    s = config.stage
    return ZaberStage.connect(s.xy_port, s.z_port, s.safe_range_um, s.max_speed_um_s)


def open_rig(config: RigConfig, pyspin=None,
             stage_connector: Callable[[RigConfig], Stage] = _zaber) -> HardwareRig:
    system = FlirSystem(pyspin)
    try:
        clock = system.camera(config.cameras.clock, "cameras.clock")
        follower = system.camera(config.cameras.follower, "cameras.follower")
    except HardwareError:
        system.close()
        raise
    warnings = []
    overview: FlirCamera | None = None
    if config.overview.serial:
        ov_cfg = CameraConfig(
            name="overview", role="behaviour",
            pixel_format=config.overview.pixel_format,
            exposure_us=config.overview.exposure_us,
            gain_db=config.overview.gain_db,
            serial=config.overview.serial,
        )
        try:
            overview = system.camera(ov_cfg, "overview")
            overview.configure_as_overview(config.overview.fps)
        except Exception as exc:  # noqa: BLE001 - overview camera is optional
            overview = None
            warnings.append(f"No overview camera ({type(exc).__name__}: {exc}).")
    try:
        stage = stage_connector(config)
    except Exception as exc:          # noqa: BLE001 - any SDK/serial error: run without a stage
        stage = NullStage()
        warnings.append(f"No stage ({type(exc).__name__}: {exc}). Check the Zaber ports in "
                        "rig.toml; joystick, tracking and calibration need the stage.")
    else:
        warnings.extend(getattr(stage, "warnings", ()))
    closers = [system.close]
    if hasattr(stage, "close"):
        closers.append(stage.close)
    try:
        return HardwareRig(clock, follower, config.cameras, stage, tuple(closers),
                           tuple(warnings), overview_camera=overview)
    except Exception:
        for close in closers:
            close()
        raise

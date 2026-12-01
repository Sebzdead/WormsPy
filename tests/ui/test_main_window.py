"""MainWindow: views side by side, sidebar, alarm bar and status bar (ADR 0004)."""

import numpy as np
from PySide6.QtCore import Qt

from wormspy.control import AppState, StateStore
from wormspy.control import commands as C
from wormspy.control import effects as X
from wormspy.control import events as E
from wormspy.core.frames import Frame, FrameHub
from wormspy.tracking.estimators import Estimate
from wormspy.ui.bridge import StateBridge
from wormspy.ui.main_window import MainWindow, StatusInfo


class Sources:
    def __init__(self):
        self.status = StatusInfo(xyz_um=(25012.4, 24987.9, 5000.0), disk_free_bytes=812e9)
        self.overlay = {}


def _window(qtbot):
    store, hub, sources = StateStore(AppState()), FrameHub(), Sources()
    effects = []
    store.on_effect(effects.append)
    window = MainWindow(StateBridge(store), hub, left=("bf", "Brightfield"),
                        right=("gcamp", "Fluorescence"), status=lambda: sources.status,
                        overlay=lambda: sources.overlay)
    qtbot.addWidget(window)
    return window, store, hub, sources, effects


def _publish(hub, channel, fid, dtype=np.uint16):
    hub.publish(channel, Frame(np.zeros((40, 60), dtype), device_frame_id=fid,
                               capture_ts=fid / 10.0))


def test_brightfield_left_fluorescence_right_and_the_sidebar(qtbot):
    window, *_ = _window(qtbot)
    assert window.left_view.channel == "bf" and window.right_view.channel == "gcamp"
    assert window.controls.live_button is not None


def test_each_tick_refreshes_the_views_and_measures_frame_rate(qtbot):
    window, _, hub, _, _ = _window(qtbot)
    for fid in range(0, 20, 2):                  # the UI only sees every other frame
        _publish(hub, "gcamp", fid)
        _publish(hub, "bf", fid, np.uint8)
        window.tick()
    assert window.right_view.image is not None
    assert "10.0 fps" in window.fps_label.text()  # from frame ids over capture times


def test_status_bar_shows_stage_position_and_free_disk(qtbot):
    window, *_ = _window(qtbot)
    window.tick()
    assert "25012" in window.xyz_label.text() and "5000" in window.xyz_label.text()
    assert "812 GB" in window.disk_label.text()


def test_alarms_are_listed_and_can_be_acknowledged(qtbot):
    window, store, *_ = _window(qtbot)
    assert window.alarm_bar.isHidden()
    store.dispatch(E.AlarmRaised(kind="disk_space", message="Less than 10 GB left"))
    assert window.alarm_bar.messages() == ["Less than 10 GB left"]
    assert not window.alarm_bar.isHidden()
    qtbot.mouseClick(window.alarm_bar.acknowledge_buttons()[0], Qt.MouseButton.LeftButton)
    assert store.state.alarms == () and window.alarm_bar.messages() == []
    assert window.alarm_bar.isHidden()


def test_refused_commands_are_explained_in_the_status_bar(qtbot):
    window, store, *_ = _window(qtbot)
    store.dispatch(C.StartRecording())
    assert "live" in window.statusBar().currentMessage().lower()


def test_double_click_on_a_view_centres_that_point(qtbot):
    window, store, hub, _, effects = _window(qtbot)
    store.dispatch(C.StartLive())
    store.dispatch(E.CalibrationCompleted(residual_px={"bf": 0.1}))
    _publish(hub, "bf", 1, np.uint8)
    window.tick()
    window.left_view.centre_requested.emit(12.5, 30.0)
    assert effects[-1] == X.CentreOn(channel="bf", x_px=12.5, y_px=30.0)


def test_the_tracking_overlay_is_drawn_on_the_source_channel(qtbot):
    window, _, _hub, sources, _ = _window(qtbot)
    sources.overlay = {"bf": Estimate(point_px=(20.0, 10.0), mask=np.ones((40, 60), bool))}
    window.tick()
    assert window.left_view.tracked_point == (20.0, 10.0)
    assert window.right_view.tracked_point is None
    sources.overlay = {}
    window.tick()
    assert window.left_view.tracked_point is None


def test_a_mapped_point_is_drawn_on_the_other_camera_too(qtbot):
    window, _, _hub, sources, _ = _window(qtbot)
    sources.overlay = {"bf": Estimate(point_px=(20.0, 10.0)),
                       "gcamp": Estimate(point_px=(24.5, 7.0), mapped=True)}
    window.tick()
    assert window.right_view.tracked_point == (24.5, 7.0)


def test_header_rec_chip_shows_elapsed_time_and_limit(qtbot):
    window, store, _, sources, _ = _window(qtbot)
    store.dispatch(C.StartLive())
    store.dispatch(E.SessionOpened(path="/data/s"))
    store.dispatch(C.SetRecordingDuration(duration_s=120.0))
    store.dispatch(C.StartRecording())
    sources.status = StatusInfo(xyz_um=(0.0, 0.0, 0.0), disk_free_bytes=1e11,
                                recording_elapsed_s=65.0)
    window.tick()
    assert "01:05 / 02:00" in window.header.rec_chip.text()
    assert "01:05 / 02:00" in window.controls.recording_label.text()


def test_alarms_dock_on_right_side_without_resizing_feeds_and_check_off_individually(qtbot):
    window, store, hub, _, _ = _window(qtbot)
    window.resize(1600, 900)
    window.show()
    qtbot.waitExposed(window)
    _publish(hub, "bf", 1, np.uint8)
    _publish(hub, "gcamp", 1, np.uint16)
    window.tick()
    qtbot.wait(30)

    before_left = window.left_view.canvas.geometry()
    before_right = window.right_view.canvas.geometry()

    store.dispatch(E.AlarmRaised(kind="a1", message="First alarm message"))
    store.dispatch(E.AlarmRaised(kind="a2", message="Second alarm message"))
    qtbot.wait(30)

    assert not window.alarm_bar.isHidden()
    assert window.alarm_bar.x() > window.width() / 2
    assert window.left_view.canvas.geometry() == before_left
    assert window.right_view.canvas.geometry() == before_right
    assert len(window.alarm_bar.messages()) == 2

    qtbot.mouseClick(window.alarm_bar.acknowledge_buttons()[0], Qt.MouseButton.LeftButton)
    qtbot.wait(20)
    assert window.alarm_bar.messages() == ["Second alarm message"]

    qtbot.mouseClick(window.alarm_bar.clear_all_button, Qt.MouseButton.LeftButton)
    qtbot.wait(20)
    assert window.alarm_bar.isHidden()
    assert window.left_view.canvas.geometry() == before_left
    assert window.right_view.canvas.geometry() == before_right


def test_stage_position_grid_updates_at_one_hz(qtbot):
    store, hub, sources = StateStore(AppState()), FrameHub(), Sources()
    clock_t = [100.0]
    window = MainWindow(
        StateBridge(store), hub, left=("bf", "Brightfield"),
        right=("gcamp", "Fluorescence"), status=lambda: sources.status,
        overlay=lambda: sources.overlay, stage_position_hz=1.0, clock=lambda: clock_t[0],
    )
    qtbot.addWidget(window)

    sources.status = StatusInfo(xyz_um=(10_000.0, 20_000.0, 5000.0), disk_free_bytes=812e9)
    window.tick()
    assert window.controls.stage_position.grid.position_um == (10_000.0, 20_000.0)

    # Under 1 second later: header updates, grid red dot stays throttled
    clock_t[0] = 100.4
    sources.status = StatusInfo(xyz_um=(15_000.0, 25_000.0, 5000.0), disk_free_bytes=812e9)
    window.tick()
    assert "15000" in window.xyz_label.text()
    assert window.controls.stage_position.grid.position_um == (10_000.0, 20_000.0)

    # At >= 1 second later: grid red dot updates
    clock_t[0] = 101.0
    window.tick()
    assert window.controls.stage_position.grid.position_um == (15_000.0, 25_000.0)

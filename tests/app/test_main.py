"""The launcher: `wormspy --sim` assembles a running app; closing it shuts down cleanly."""

import time

import pytest
from PySide6.QtCore import Qt

from wormspy.app.main import build, main
from wormspy.control import Mode
from wormspy.control import commands as C


def _config(tmp_path):
    path = tmp_path / "rig.toml"
    path.write_text(f'[paths]\ndata_root = "{(tmp_path / "data").as_posix()}"\n')
    return path


def _wait(qtbot, condition, timeout=5000):
    qtbot.waitUntil(condition, timeout=timeout)


def test_sim_mode_builds_a_working_app(qtbot, tmp_path):
    app = build(["--sim", "--config", str(_config(tmp_path)), "--sim-speed", "4"])
    qtbot.addWidget(app.window)
    assert app.window.left_view.channel == "brightfield"
    assert app.window.right_view.channel == "gcamp"
    qtbot.mouseClick(app.window.controls.live_button, Qt.MouseButton.LeftButton)
    _wait(qtbot, lambda: app.window.tick() or app.window.right_view.image is not None)
    assert app.window.right_view.image.shape == (1200, 1920)
    app.shutdown()
    assert app.store.state.mode is Mode.IDLE


def test_sim_mode_wires_stage_position_grid_without_overview_window(qtbot, tmp_path):
    path = tmp_path / "rig.toml"
    path.write_text(f"""
[stage.safe_range_um]
x = [1000, 41000]
y = [2000, 32000]
[paths]
data_root = "{(tmp_path / "data").as_posix()}"
""")
    app = build(["--sim", "--config", str(path), "--sim-speed", "4"])
    qtbot.addWidget(app.window)
    assert not hasattr(app.window.header, "overview_button")
    assert app.window.controls.stage_position.grid.limits_um == ((1000.0, 41000.0), (2000.0, 32000.0))
    _wait(qtbot, lambda: app.executor.poller.latest() is not None)
    app.window.tick()
    assert app.window.controls.stage_position.grid.position_um is not None
    app.shutdown()


def test_the_simulator_menu_places_the_calibration_slide(qtbot, tmp_path):
    app = build(["--sim", "--config", str(_config(tmp_path))])
    qtbot.addWidget(app.window)
    assert app.rig.rig.target is False
    app.slide_action.trigger()
    assert app.rig.rig.target is True
    app.shutdown()


def test_closing_the_window_shuts_everything_down(qtbot, tmp_path):
    app = build(["--sim", "--config", str(_config(tmp_path)), "--sim-speed", "4"])
    qtbot.addWidget(app.window)
    app.store.dispatch(C.StartLive())
    app.executor.wait_idle()
    app.window.close()
    deadline = time.monotonic() + 5
    while app.store.state.mode is not Mode.IDLE and time.monotonic() < deadline:
        qtbot.wait(20)
    assert app.store.state.mode is Mode.IDLE


def _hardware_config(tmp_path, serials=("21000001", "21000002")):
    path = tmp_path / "rig.toml"
    path.write_text(f"""
[cameras.clock]
serial = "{serials[0]}"
[cameras.follower]
serial = "{serials[1]}"
[stage]
xy_port = "/dev/wormspy-test-no-such-port"
z_port = "/dev/wormspy-test-no-such-port"
[paths]
data_root = "{(tmp_path / "data").as_posix()}"
""")
    return path


def _fake_pyspin(monkeypatch):
    import sys

    import numpy as np

    from tests.hardware.fake_pyspin import FakeCamera, FakePySpin
    clock = FakeCamera("21000001", shape=(120, 192), dtype=np.uint16)
    follower = FakeCamera("21000002", shape=(120, 192), dtype=np.uint8)
    pyspin = FakePySpin([clock, follower])
    monkeypatch.setitem(sys.modules, "PySpin", pyspin)
    return pyspin, clock, follower


def test_hardware_mode_without_pyspin_says_how_to_install_it(monkeypatch, tmp_path):
    import sys
    monkeypatch.setitem(sys.modules, "PySpin", None)
    with pytest.raises(SystemExit, match="Spinnaker"):
        build(["--config", str(_hardware_config(tmp_path))])


def test_hardware_mode_names_the_missing_camera_serial(monkeypatch, tmp_path):
    _fake_pyspin(monkeypatch)
    with pytest.raises(SystemExit, match=r"cameras.clock.serial.*21000001, 21000002"):
        build(["--config", str(_hardware_config(tmp_path, serials=("", "21000002")))])


def test_hardware_mode_streams_both_cameras_and_warns_about_a_missing_stage(
        monkeypatch, qtbot, tmp_path):
    import sys
    monkeypatch.setitem(sys.modules, "pygame", None)
    pyspin, clock, follower = _fake_pyspin(monkeypatch)
    app = build(["--config", str(_hardware_config(tmp_path))])
    qtbot.addWidget(app.window)
    assert app.window.windowTitle() == "WormsPy"
    assert app.window.left_view.channel == "brightfield"      # behaviour on the left
    assert any(a.kind == "hardware" and "stage" in a.message for a in app.store.state.alarms)
    assert any(a.kind == "gamepad" and "pygame" in a.message for a in app.store.state.alarms)
    for fid in range(3):
        clock.push(fid, fid * 100_000_000, value=1000)
        follower.push(fid, fid * 100_000_000 + 10_000, value=50)
    app.store.dispatch(C.StartLive())
    _wait(qtbot, lambda: app.window.tick() or app.window.left_view.image is not None)
    assert app.window.right_view.image.dtype.name == "uint16"
    app.shutdown()
    assert not clock.initialised and not follower.initialised and pyspin.system.released


def test_main_shows_gui_startup_error_and_can_retry_in_sim(monkeypatch, qtbot, qapp, tmp_path):
    import sys

    from wormspy.app import main as app_main

    monkeypatch.setitem(sys.modules, "PySpin", None)
    monkeypatch.setattr(app_main, "should_show_gui_errors", lambda: True)

    seen = []

    def fake_dialog(message, argv, config_path):
        seen.append((message, list(argv), config_path))
        return [*argv, "--sim"]

    monkeypatch.setattr(app_main, "_handle_startup_error", fake_dialog)
    cfg = _hardware_config(tmp_path)
    launched = []

    real_build = app_main.build

    def tracking_build(argv):
        app = real_build(argv)
        launched.append(app)
        qtbot.addWidget(app.window)
        return app

    monkeypatch.setattr(app_main, "build", tracking_build)
    monkeypatch.setattr(qapp, "exec", lambda: 0)

    rc = main(["--config", str(cfg)])
    assert rc == 0
    assert len(seen) == 1
    assert "Spinnaker" in seen[0][0]
    assert seen[0][2] == cfg
    assert len(launched) == 1
    launched[0].shutdown()

"""StagePositionCard and StageGridWidget: XY mapping, click-to-move, 1 Hz red dot, locking."""

import pytest
from PySide6.QtCore import QPointF, Qt

from wormspy.control import AppState, StateStore, TrackingStatus
from wormspy.control import commands as C
from wormspy.control import effects as X
from wormspy.control import events as E
from wormspy.ui.bridge import StateBridge
from wormspy.ui.stage_position import StageGridWidget, StagePositionCard


def _card(qtbot, limits=((0.0, 50_000.0), (0.0, 40_000.0))):
    store = StateStore(AppState())
    effects = []
    store.on_effect(effects.append)
    card = StagePositionCard(StateBridge(store), xy_limits_um=limits)
    qtbot.addWidget(card)
    card.resize(170, 200)
    card.show()
    qtbot.waitExposed(card)
    return card, store, effects


def test_coordinate_mapping_corners_and_center(qtbot):
    grid = StageGridWidget((0.0, 50_000.0), (0.0, 40_000.0))
    qtbot.addWidget(grid)
    grid.resize(150, 150)
    rect = grid.plot_rect()

    cx, cy = grid.widget_to_stage(rect.center())
    assert cx == pytest.approx(25_000.0, abs=100.0)
    assert cy == pytest.approx(20_000.0, abs=100.0)

    # Bottom-left -> (x_min, y_min); top-right -> (x_max, y_max)
    bl = grid.widget_to_stage(rect.bottomLeft())
    tr = grid.widget_to_stage(rect.topRight())
    assert bl == pytest.approx((0.0, 0.0), abs=1e-6)
    assert tr == pytest.approx((50_000.0, 40_000.0), abs=1e-6)

    # Round-trip stage -> widget -> stage
    pt = grid.stage_to_widget(12_500.0, 30_000.0)
    rx, ry = grid.widget_to_stage(pt)
    assert (rx, ry) == pytest.approx((12_500.0, 30_000.0), abs=1e-3)

    # Outside plot bounds returns None
    assert grid.widget_to_stage(QPointF(-50.0, -50.0)) is None


def test_degenerate_range_falls_back_safely(qtbot):
    grid = StageGridWidget((100.0, 100.0), (50.0, 10.0))
    qtbot.addWidget(grid)
    x_lim, y_lim = grid.limits_um
    assert x_lim[1] > x_lim[0] and y_lim[1] > y_lim[0]


def test_clicking_grid_dispatches_move_stage_xy(qtbot):
    card, _, effects = _card(qtbot)
    rect = card.grid.plot_rect()
    target_pt = card.grid.stage_to_widget(37_500.0, 30_000.0)
    assert rect.contains(target_pt)
    qtbot.mouseClick(card.grid, Qt.MouseButton.LeftButton, pos=target_pt.toPoint())
    assert len(effects) == 1
    assert isinstance(effects[0], X.MoveXYTo)
    assert effects[0].x_um == pytest.approx(37_500.0, abs=500.0)
    assert effects[0].y_um == pytest.approx(30_000.0, abs=500.0)
    assert card.grid.target_um is not None


def test_set_position_updates_dot_and_clears_target_when_reached(qtbot):
    card, _, _ = _card(qtbot)
    target_pt = card.grid.stage_to_widget(25_000.0, 20_000.0)
    qtbot.mouseClick(card.grid, Qt.MouseButton.LeftButton, pos=target_pt.toPoint())
    assert card.grid.target_um is not None

    card.set_position(10_000.0, 5_000.0)
    assert card.grid.position_um == (10_000.0, 5_000.0)
    assert card.grid.target_um is not None

    tx, ty = card.grid.target_um
    card.set_position(tx, ty)
    assert card.grid.target_um is None

    # Out-of-range position still stores cleanly and paints clamped inside rect
    card.set_position(99_000.0, -1_000.0)
    clamped = card.grid.stage_to_widget(*card.grid.position_um)
    assert card.grid.plot_rect().contains(clamped)
    card.repaint()


def test_grid_locks_during_recording_and_calibrating_and_stops_tracking_on_click(qtbot):
    card, store, effects = _card(qtbot)
    store.dispatch(C.StartLive())
    store.dispatch(E.CalibrationCompleted(residual_px={"bf": 0.1}))
    store.dispatch(E.SessionOpened(path="/data/s"))

    # Clicking while tracking disables tracking and moves stage
    store.dispatch(C.SetTracking(enabled=True))
    assert store.state.tracking is TrackingStatus.TRACKING
    pt = card.grid.stage_to_widget(15_000.0, 10_000.0).toPoint()
    qtbot.mouseClick(card.grid, Qt.MouseButton.LeftButton, pos=pt)
    assert store.state.tracking is TrackingStatus.OFF
    assert isinstance(effects[-1], X.MoveXYTo)

    # Locked while recording
    n_before = len(effects)
    store.dispatch(C.StartRecording())
    assert not card.grid.isEnabled()
    qtbot.mouseClick(card.grid, Qt.MouseButton.LeftButton, pos=pt)
    assert len(effects) == n_before + 1  # only OpenRecording was added
    store.dispatch(C.StopRecording())
    assert card.grid.isEnabled()

    # Locked while calibrating
    store.dispatch(C.Calibrate())
    assert not card.grid.isEnabled()
    n_cal = len(effects)
    qtbot.mouseClick(card.grid, Qt.MouseButton.LeftButton, pos=pt)
    assert len(effects) == n_cal


def test_hover_updates_coordinate_readout_and_paints(qtbot):
    card, _, _ = _card(qtbot)
    assert "50.0 × 40.0 mm" in card.coord_label.text()
    pt = card.grid.stage_to_widget(10_000.0, 20_000.0).toPoint()
    qtbot.mouseMove(card.grid, pt)
    assert "X " in card.coord_label.text() and "Y " in card.coord_label.text()
    card.set_position(25_000.0, 20_000.0)
    card.repaint()

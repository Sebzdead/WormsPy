"""MainWindow (ADR 0004): brightfield and fluorescence side by side, the control sidebar on the
right, an alarm bar above the views and a status bar below.

A QTimer calls `tick()` about 25 times a second. It pulls the newest frames from the FrameHub,
the tracker's latest estimate (overlay) and status readouts. Acquisition never waits for the UI.
"""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from wormspy.control import AppState, Mode, TrackingStatus
from wormspy.control import commands as C
from wormspy.core.frames import FrameHub
from wormspy.ui import theme
from wormspy.ui.bridge import StateBridge
from wormspy.ui.controls import ControlPanel, format_duration
from wormspy.ui.live_view import LiveView


@dataclass(frozen=True)
class StatusInfo:
    xyz_um: tuple[float, float, float] | None
    disk_free_bytes: float | None
    recording_elapsed_s: float | None = None


class AlarmBar(QFrame):
    """Right-hand scrollable alarm checklist; each alarm can be checked off individually."""

    PANEL_WIDTH = 300

    def __init__(self, bridge: StateBridge, parent: QWidget | None = None,
                 on_changed: Callable[[], None] | None = None) -> None:
        super().__init__(parent)
        self._bridge = bridge
        self._on_changed = on_changed
        self._state = bridge.state
        self.setStyleSheet(
            f"AlarmBar {{ background: rgba(54, 23, 25, 235); border: 1px solid {theme.RED_DIM};"
            f" border-radius: 8px; }}"
            f" AlarmBar QScrollArea, AlarmBar QWidget#alarmList {{ background: transparent; }}"
            f" AlarmBar QLabel#alarmTitle {{ color: {theme.RED}; font-size: 10px; font-weight: 700;"
            f" letter-spacing: 1.5px; }}"
            f" AlarmBar QLabel {{ color: {theme.RED}; font-weight: 600; }}"
            f" AlarmBar QCheckBox::indicator:checked {{ background: {theme.RED};"
            f" border-color: {theme.RED}; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self._title = QLabel("ALARMS")
        self._title.setObjectName("alarmTitle")
        self.clear_all_button = QPushButton("Clear all")
        self.clear_all_button.setStyleSheet("padding: 2px 8px; min-height: 16px; font-size: 11px;")
        self.clear_all_button.clicked.connect(self._clear_all)
        header.addWidget(self._title, 1)
        header.addWidget(self.clear_all_button)
        outer.addLayout(header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list = QWidget()
        self._list.setObjectName("alarmList")
        self._rows_layout = QVBoxLayout(self._list)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(6)
        self._rows_layout.addStretch(1)
        self._scroll.setWidget(self._list)
        outer.addWidget(self._scroll, 1)

        self._rows: list[tuple[QLabel, QCheckBox]] = []
        bridge.state_changed.connect(self.render)
        self.render(bridge.state)

    def _clear_all(self) -> None:
        for alarm in tuple(self._state.alarms):
            self._bridge.dispatch(C.AcknowledgeAlarm(kind=alarm.kind))

    def render(self, state: AppState) -> None:
        self._state = state
        for label, check in self._rows:
            row = label.parentWidget()
            self._rows_layout.removeWidget(row)
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        self._title.setText(f"ALARMS ({len(state.alarms)})" if state.alarms else "ALARMS")
        self.clear_all_button.setVisible(len(state.alarms) > 1)
        for alarm in state.alarms:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            check = QCheckBox()
            check.setFixedSize(check.sizeHint())
            check.setToolTip("Check off to acknowledge")
            check.clicked.connect(lambda _=False, kind=alarm.kind:
                                  self._bridge.dispatch(C.AcknowledgeAlarm(kind=kind)))
            label = QLabel(alarm.message)
            label.setWordWrap(True)
            line.addWidget(check, 0, Qt.AlignmentFlag.AlignTop)
            line.addWidget(label, 1)
            self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
            self._rows.append((label, check))
        self.setHidden(not state.alarms)
        if self._on_changed is not None:
            self._on_changed()

    def preferred_height(self, width: int | None = None) -> int:
        """Height needed to display the header and current alarm rows cleanly."""
        w = self.PANEL_WIDTH if width is None else width
        text_w = max(120, w - 50)
        rows_h = 0
        for label, check in self._rows:
            lh = label.heightForWidth(text_w)
            if lh <= 0:
                lh = label.sizeHint().height()
            rows_h += max(check.sizeHint().height(), lh)
        if len(self._rows) > 1:
            rows_h += (len(self._rows) - 1) * self._rows_layout.spacing()
        header_h = max(self._title.sizeHint().height(), self.clear_all_button.sizeHint().height())
        return 22 + header_h + rows_h

    def messages(self) -> list[str]:
        return [label.text() for label, _ in self._rows]

    def acknowledge_buttons(self) -> list[QCheckBox]:
        return [check for _, check in self._rows]


MARGIN = 12
FEED_GAP = 10


class Readouts(QFrame):
    """The live readouts, top right: each value under a caption saying what it is."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("readouts")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 4, 12, 5)
        row.setSpacing(14)
        self.values: list[QLabel] = []
        for index, (caption, tip) in enumerate((
                ("STAGE POSITION", "Where the stage is, in µm"),
                ("FRAME RATE", "Frame rate measured from each camera's frames"),
                ("DISK", "Free space where recordings are saved"))):
            if index:
                divider = QFrame()
                divider.setObjectName("readoutDivider")
                divider.setFixedWidth(1)
                row.addWidget(divider)
            tile = QVBoxLayout()
            tile.setSpacing(1)
            title = QLabel(caption)
            title.setObjectName("readoutCaption")
            value = QLabel("—")
            value.setObjectName("readout")
            value.setFont(theme.mono_font(11))
            for label in (title, value):
                label.setToolTip(tip)
                tile.addWidget(label)
            row.addLayout(tile)
            self.values.append(value)


class Header(QWidget):
    """The WormsPy wordmark, mode chips and live readouts, in one slim bar."""

    def __init__(self, bridge: StateBridge) -> None:
        super().__init__()
        self._state = bridge.state
        self._elapsed_s: float | None = None
        self.wordmark = QLabel("WormsPy")
        self.wordmark.setStyleSheet(f"color: {theme.ACCENT}; font-size: 24px; font-weight: 800;"
                                    "letter-spacing: -0.5px;")
        version = QLabel("v2")
        version.setObjectName("muted")
        self.mode_chip, self.rec_chip, self.tracking_chip = (QLabel() for _ in range(3))
        for chip in (self.mode_chip, self.rec_chip, self.tracking_chip):
            chip.setObjectName("chip")
        self.readouts = Readouts()
        self.xyz_label, self.fps_label, self.disk_label = self.readouts.values
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(self.wordmark)
        row.addWidget(version, 0, Qt.AlignmentFlag.AlignBottom)
        row.addSpacing(14)
        row.addWidget(self.mode_chip)
        row.addWidget(self.rec_chip)
        row.addWidget(self.tracking_chip)
        row.addStretch(1)
        row.addWidget(self.readouts)
        bridge.state_changed.connect(self.render)
        self.render(bridge.state)

    def set_recording_elapsed(self, elapsed_s: float | None) -> None:
        self._elapsed_s = elapsed_s
        if self._state.mode is Mode.RECORDING:
            self._update_rec_chip()

    def _update_rec_chip(self) -> None:
        s = self._state
        if s.mode is not Mode.RECORDING:
            return
        elapsed = format_duration(0.0 if self._elapsed_s is None else self._elapsed_s)
        if s.recording_duration_s is not None:
            elapsed = f"{elapsed} / {format_duration(s.recording_duration_s)}"
        drops = f" · {s.recording_drops} dropped" if s.recording_drops else ""
        self._chip(self.rec_chip, f"● REC {s.recording_name} · {elapsed}{drops}", "rec")

    def render(self, s: AppState) -> None:
        self._state = s
        mode = {Mode.IDLE: ("IDLE", ""), Mode.LIVE: ("LIVE", "live"),
                Mode.RECORDING: ("LIVE", "live")}[s.mode]
        self._chip(self.mode_chip, *mode)
        self.rec_chip.setVisible(s.mode is Mode.RECORDING)
        if s.mode is Mode.RECORDING:
            self._update_rec_chip()
        else:
            self._elapsed_s = None
        tracking = {TrackingStatus.TRACKING: ("TRACKING", "live"),
                    TrackingStatus.LOST: ("TARGET LOST", "rec"),
                    TrackingStatus.OVERRIDE: ("JOYSTICK", "warn"),
                    TrackingStatus.LIMIT: ("STAGE LIMIT", "warn")}.get(s.tracking)
        self.tracking_chip.setVisible(tracking is not None)
        if tracking:
            self._chip(self.tracking_chip, *tracking)

    @staticmethod
    def _chip(chip: QLabel, text: str, tone: str) -> None:
        chip.setText(text)
        chip.setProperty("tone", tone)
        theme.repolish(chip)


class MainWindow(QMainWindow):
    closing = Signal()          # emitted when the operator closes the window: shut down cleanly

    def __init__(self, bridge: StateBridge, hub: FrameHub, left: tuple[str, str],
                 right: tuple[str, str], status: Callable[[], StatusInfo],
                 overlay: Callable[[], dict] = dict,
                 refresh_hz: float = 25.0,
                 camera_labels: tuple[str, str] = ("Clock cam", "Follower"),
                 channel_sources: tuple[tuple[str, str, str], ...] | None = None,
                 stage_xy_limits_um: tuple[tuple[float, float], tuple[float, float]] | None = None,
                 stage_position_hz: float = 1.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.setWindowTitle("WormsPy")
        self._bridge = bridge
        self._status = status
        self._overlay = overlay
        self._clock = clock
        self._stage_grid_interval_s = 1.0 / max(stage_position_hz, 1e-6)
        self._last_stage_grid_update: float | None = None
        self.left_view = LiveView(hub, channel=left[0], title=left[1])
        self.right_view = LiveView(hub, channel=right[0], title=right[1])
        self._views = (self.left_view, self.right_view)
        self._rates = {view.channel: deque(maxlen=20) for view in self._views}
        for view in self._views:
            view.centre_requested.connect(
                lambda x, y, channel=view.channel:
                bridge.dispatch(C.CentreOn(channel=channel, x_px=x, y_px=y)))

        self.header = Header(bridge)
        self.xyz_label = self.header.xyz_label
        self.fps_label = self.header.fps_label
        self.disk_label = self.header.disk_label
        self.controls = ControlPanel(
            bridge, camera_labels, channel_sources=channel_sources,
            stage_xy_limits_um=stage_xy_limits_um,
        )

        feeds = QHBoxLayout()
        feeds.setSpacing(FEED_GAP)
        feeds.addStretch(1)
        feeds.addWidget(self.left_view)
        feeds.addWidget(self.right_view)
        feeds.addStretch(1)
        central = QWidget()
        central.setObjectName("central")
        self._column = QVBoxLayout(central)
        self._column.setContentsMargins(MARGIN, 8, MARGIN, MARGIN)
        self._column.setSpacing(8)
        self._column.addWidget(self.header)
        self._column.addLayout(feeds)
        self._column.addWidget(self.controls)
        self._column.addStretch(1)
        self.alarm_bar = AlarmBar(bridge, parent=central, on_changed=self._position_alarm_panel)
        self.setCentralWidget(central)
        self._fitted_for = None
        bridge.rejected.connect(lambda reason: self.statusBar().showMessage(reason, 6000))

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._timer.start(int(1000 / refresh_hz))

    def tick(self) -> None:
        for view in self._views:
            if view.refresh():
                self._rates[view.channel].append((view.frame.device_frame_id,
                                                  view.frame.capture_ts))
        self._fit_feeds()
        self._draw_overlay()
        self._draw_status()

    # --- feed geometry --------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_feeds(force=True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit_feeds(force=True)

    def _fit_feeds(self, force: bool = False) -> None:
        """Size both feeds to exactly their camera aspect, as large as the window allows:
        the full width if there is height to spare, otherwise the height left over after the
        header, view toolbars and control cards."""
        central = self.centralWidget()
        key = (central.width(), central.height(),
               tuple(view.aspect for view in self._views))
        if key == self._fitted_for and not force:
            self._position_alarm_panel()
            return
        self._fitted_for = key
        width = central.width() - 2 * MARGIN - FEED_GAP
        spacing = self._column.spacing()
        others = (self.header.sizeHint().height() + self.controls.sizeHint().height()
                  + max(view.chrome_height() for view in self._views)
                  + 8 + MARGIN + 3 * spacing)
        height_left = central.height() - others
        aspects = [view.aspect for view in self._views]
        h = max(60, min(width / sum(aspects), height_left))
        for view, aspect in zip(self._views, aspects, strict=True):
            view.canvas.set_target(int(h * aspect), int(h))
        self._position_alarm_panel()

    def _position_alarm_panel(self) -> None:
        """Anchor the alarm checklist to the right side without resizing or crowding feeds."""
        if not hasattr(self, "alarm_bar"):
            return
        central = self.centralWidget()
        if central is None or central.width() <= 0 or central.height() <= 0:
            return
        spacing = self._column.spacing()
        panel_w = min(AlarmBar.PANEL_WIDTH, max(200, central.width() - 2 * MARGIN))
        top_y = max(8 + self.header.sizeHint().height() + spacing,
                    self.header.geometry().bottom() + spacing)
        controls_top = (self.controls.geometry().top()
                        if self.controls.geometry().top() > top_y
                        else central.height() - self.controls.sizeHint().height() - MARGIN)
        max_h = max(80, controls_top - top_y - spacing)
        panel_h = min(self.alarm_bar.preferred_height(panel_w), max_h)
        self.alarm_bar.setGeometry(central.width() - MARGIN - panel_w, top_y, panel_w, panel_h)
        if not self.alarm_bar.isHidden():
            self.alarm_bar.raise_()

    def _draw_overlay(self) -> None:
        overlays = self._overlay()
        for view in self._views:
            mine = overlays.get(view.channel)
            view.set_tracked_point(None if mine is None else mine.point_px,
                                   mapped=mine is not None and mine.mapped)
            view.set_mask(None if mine is None else mine.mask)

    def _draw_status(self) -> None:
        info = self._status()
        if info.xyz_um is not None:
            x, y, z = info.xyz_um
            self.xyz_label.setText(f"X {x:.1f}  Y {y:.1f}  Z {z:.1f}")
            now = self._clock()
            if (self._last_stage_grid_update is None
                    or now - self._last_stage_grid_update >= self._stage_grid_interval_s):
                self._last_stage_grid_update = now
                self.controls.set_stage_position(x, y)
        if info.disk_free_bytes is not None:
            self.disk_label.setText(f"{info.disk_free_bytes / 1e9:.0f} GB free")
        rates = []
        for view in self._views:
            samples = self._rates[view.channel]
            if len(samples) >= 2 and samples[-1][1] > samples[0][1]:
                fps = (samples[-1][0] - samples[0][0]) / (samples[-1][1] - samples[0][1])
                rates.append(f"{view.channel} {fps:.1f}")
        self.fps_label.setText("  ".join(rates) + " fps" if rates else "—")
        self.header.set_recording_elapsed(info.recording_elapsed_s)
        self.controls.set_recording_elapsed(info.recording_elapsed_s)

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self.closing.emit()
        super().closeEvent(event)

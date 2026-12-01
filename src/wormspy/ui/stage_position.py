"""StagePositionCard: interactive XY motor range grid with 1 Hz red-dot readout.

Displays the configured XY stage travel range with dashed quadrant target lines and a red dot
indicating the current motor position. Clicking anywhere on the grid commands the XY stage to
move to those coordinates via `MoveStageXY`.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGroupBox, QLabel, QVBoxLayout, QWidget

from wormspy.config import DEFAULT_SAFE_RANGE_UM
from wormspy.control import AppState, Mode, TrackingStatus
from wormspy.control import commands as C
from wormspy.ui import theme
from wormspy.ui.bridge import StateBridge

_DEFAULT_AXIS_RANGE = DEFAULT_SAFE_RANGE_UM["x"]
_PLOT_PADDING_PX = 5.0
_HIT_MARGIN_PX = 4.0


def _sanitize_range(bounds: tuple[float, float]) -> tuple[float, float]:
    lo, hi = float(bounds[0]), float(bounds[1])
    if not hi > lo:
        return _DEFAULT_AXIS_RANGE
    return lo, hi


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class StageGridWidget(QWidget):
    """Interactive 2D XY stage map showing motor range, dashed quadrant lines, and red dot."""

    move_requested = Signal(float, float)  # (x_um, y_um)
    hovered = Signal(object)               # tuple[float, float] | None

    def __init__(
        self,
        x_range_um: tuple[float, float] = DEFAULT_SAFE_RANGE_UM["x"],
        y_range_um: tuple[float, float] = DEFAULT_SAFE_RANGE_UM["y"],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._x_range = _sanitize_range(x_range_um)
        self._y_range = _sanitize_range(y_range_um)
        self._position_um: tuple[float, float] | None = None
        self._target_um: tuple[float, float] | None = None
        self._hover_um: tuple[float, float] | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(116, 116)

    def sizeHint(self) -> QSize:
        return QSize(136, 136)

    @property
    def limits_um(self) -> tuple[tuple[float, float], tuple[float, float]]:
        return self._x_range, self._y_range

    @property
    def position_um(self) -> tuple[float, float] | None:
        return self._position_um

    @property
    def target_um(self) -> tuple[float, float] | None:
        return self._target_um

    def set_position(self, x_um: float, y_um: float) -> None:
        self._position_um = (float(x_um), float(y_um))
        if self._target_um is not None:
            x_span = self._x_range[1] - self._x_range[0]
            y_span = self._y_range[1] - self._y_range[0]
            tx, ty = self._target_um
            if abs(self._position_um[0] - tx) <= 0.01 * x_span and abs(self._position_um[1] - ty) <= 0.01 * y_span:
                self._target_um = None
        self.update()

    def clear_target(self) -> None:
        if self._target_um is not None:
            self._target_um = None
            self.update()

    def plot_rect(self) -> QRectF:
        """Square/aspect-fitted active coordinate rect centered inside the widget."""
        avail_w = max(10.0, self.width() - 2.0 * _PLOT_PADDING_PX)
        avail_h = max(10.0, self.height() - 2.0 * _PLOT_PADDING_PX)
        x_span = self._x_range[1] - self._x_range[0]
        y_span = self._y_range[1] - self._y_range[0]
        aspect = x_span / y_span
        if avail_w / avail_h > aspect:
            h = avail_h
            w = h * aspect
        else:
            w = avail_w
            h = w / aspect
        left = (self.width() - w) / 2.0
        top = (self.height() - h) / 2.0
        return QRectF(left, top, w, h)

    def stage_to_widget(self, x_um: float, y_um: float) -> QPointF:
        rect = self.plot_rect()
        x0, x1 = self._x_range
        y0, y1 = self._y_range
        nx = _clamp((x_um - x0) / (x1 - x0), 0.0, 1.0)
        ny = _clamp((y_um - y0) / (y1 - y0), 0.0, 1.0)
        px = rect.left() + nx * rect.width()
        py = rect.bottom() - ny * rect.height()
        return QPointF(px, py)

    def widget_to_stage(self, pos: QPointF) -> tuple[float, float] | None:
        rect = self.plot_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        if not rect.adjusted(-_HIT_MARGIN_PX, -_HIT_MARGIN_PX, _HIT_MARGIN_PX, _HIT_MARGIN_PX).contains(pos):
            return None
        nx = _clamp((pos.x() - rect.left()) / rect.width(), 0.0, 1.0)
        ny = _clamp((rect.bottom() - pos.y()) / rect.height(), 0.0, 1.0)
        x0, x1 = self._x_range
        y0, y1 = self._y_range
        return (x0 + nx * (x1 - x0), y0 + ny * (y1 - y0))

    def mouseMoveEvent(self, event) -> None:
        coords = self.widget_to_stage(event.position())
        self._hover_um = coords
        self.hovered.emit(coords)
        if self.isEnabled() and coords is not None:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover_um is not None:
            self._hover_um = None
            self.hovered.emit(None)
            self.update()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            coords = self.widget_to_stage(event.position())
            if coords is not None:
                self._target_um = coords
                self.update()
                self.move_requested.emit(*coords)
                event.accept()
                return
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.plot_rect()

        # Background and border
        border_colour = QColor(theme.BORDER_STRONG if self.isEnabled() else theme.BORDER)
        painter.setBrush(QColor(theme.FEED_BACKGROUND))
        painter.setPen(QPen(border_colour, 1.0))
        painter.drawRoundedRect(rect, 3.0, 3.0)

        # Subtle sub-quadrant grid lines at 25% and 75%
        sub_colour = QColor(theme.BORDER)
        sub_colour.setAlpha(130)
        painter.setPen(QPen(sub_colour, 1.0, Qt.PenStyle.SolidLine))
        for frac in (0.25, 0.75):
            gx = rect.left() + frac * rect.width()
            gy = rect.top() + frac * rect.height()
            painter.drawLine(QPointF(gx, rect.top() + 1.0), QPointF(gx, rect.bottom() - 1.0))
            painter.drawLine(QPointF(rect.left() + 1.0, gy), QPointF(rect.right() - 1.0, gy))

        # Dashed target lines bisecting the grid into quadrants
        target_colour = QColor(theme.MUTED)
        target_colour.setAlpha(185 if self.isEnabled() else 90)
        dash_pen = QPen(target_colour, 1.0, Qt.PenStyle.CustomDashLine)
        dash_pen.setDashPattern([4.0, 3.0])
        painter.setPen(dash_pen)
        center = rect.center()
        painter.drawLine(QPointF(center.x(), rect.top() + 1.0), QPointF(center.x(), rect.bottom() - 1.0))
        painter.drawLine(QPointF(rect.left() + 1.0, center.y()), QPointF(rect.right() - 1.0, center.y()))

        # Subtle center target ring
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(target_colour, 1.0, Qt.PenStyle.SolidLine))
        painter.drawEllipse(center, 5.0, 5.0)

        # Subtle axis orientation cues
        axis_colour = QColor(theme.MUTED)
        axis_colour.setAlpha(110)
        painter.setPen(axis_colour)
        axis_font = QFont(self.font())
        axis_font.setPointSize(7)
        axis_font.setBold(True)
        painter.setFont(axis_font)
        painter.drawText(QRectF(rect.left() + 3.0, rect.top() + 1.0, 14.0, 12.0),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, "Y")
        painter.drawText(QRectF(rect.right() - 16.0, rect.bottom() - 13.0, 13.0, 12.0),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, "X")

        # Hover preview crosshair & ring
        if self.isEnabled() and self._hover_um is not None:
            hp = self.stage_to_widget(*self._hover_um)
            hover_line = QColor(theme.ACCENT)
            hover_line.setAlpha(65)
            painter.setPen(QPen(hover_line, 1.0, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(hp.x(), rect.top() + 1.0), QPointF(hp.x(), rect.bottom() - 1.0))
            painter.drawLine(QPointF(rect.left() + 1.0, hp.y()), QPointF(rect.right() - 1.0, hp.y()))
            hover_ring = QColor(theme.ACCENT)
            hover_ring.setAlpha(160)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(hover_ring, 1.0))
            painter.drawEllipse(hp, 4.0, 4.0)

        # Pending click target ring
        if self._target_um is not None:
            tp = self.stage_to_widget(*self._target_um)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.AMBER), 1.2))
            painter.drawEllipse(tp, 5.0, 5.0)

        # Current motor position red dot
        if self._position_um is not None:
            mp = self.stage_to_widget(*self._position_um)
            halo = QColor(theme.RED)
            halo.setAlpha(75 if self.isEnabled() else 45)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(mp, 6.0, 6.0)

            dot = QColor(theme.RED)
            if not self.isEnabled():
                dot.setAlpha(150)
            painter.setPen(QPen(QColor(theme.FEED_BACKGROUND), 1.0))
            painter.setBrush(dot)
            painter.drawEllipse(mp, 3.8, 3.8)


class StagePositionCard(QGroupBox):
    """Control card hosting the interactive XY motor grid and range/hover readout."""

    def __init__(
        self,
        bridge: StateBridge,
        xy_limits_um: tuple[tuple[float, float], tuple[float, float]] | None = None,
    ) -> None:
        super().__init__("STAGE POSITION")
        self._bridge = bridge
        self._state = bridge.state
        if xy_limits_um is None:
            x_range = DEFAULT_SAFE_RANGE_UM["x"]
            y_range = DEFAULT_SAFE_RANGE_UM["y"]
        else:
            x_range, y_range = xy_limits_um

        self.grid = StageGridWidget(x_range, y_range)
        self.grid.move_requested.connect(self._on_move_requested)
        self.grid.hovered.connect(self._on_hovered)

        self.coord_label = QLabel(self._range_text())
        self.coord_label.setObjectName("muted")
        self.coord_label.setFont(theme.mono_font(9))
        self.coord_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(3)
        layout.addWidget(self.grid, 1)
        layout.addWidget(self.coord_label)

        self.setMinimumWidth(148)
        self.setMaximumWidth(186)

        bridge.state_changed.connect(self.render)
        self.render(bridge.state)

    def _range_text(self) -> str:
        (x0, x1), (y0, y1) = self.grid.limits_um
        return f"{(x1 - x0) / 1000.0:.1f} × {(y1 - y0) / 1000.0:.1f} mm"

    def _on_move_requested(self, x_um: float, y_um: float) -> None:
        self._bridge.dispatch(C.MoveStageXY(x_um=x_um, y_um=y_um))

    def _on_hovered(self, coords: tuple[float, float] | None) -> None:
        if coords is None:
            self.coord_label.setText(self._range_text())
        else:
            self.coord_label.setText(f"X {coords[0] / 1000.0:.1f}  Y {coords[1] / 1000.0:.1f} mm")

    def set_position(self, x_um: float, y_um: float) -> None:
        self.grid.set_position(x_um, y_um)

    def render(self, s: AppState) -> None:
        self._state = s
        locked = s.mode is Mode.RECORDING or s.calibrating
        self.grid.setEnabled(not locked)
        if locked or s.tracking is not TrackingStatus.OFF:
            self.grid.clear_target()
        if s.mode is Mode.RECORDING:
            self.setToolTip("Locked while recording")
        elif s.calibrating:
            self.setToolTip("Locked while calibrating")
        else:
            (x0, x1), (y0, y1) = self.grid.limits_um
            self.setToolTip(
                f"Click to move XY stage ({x0 / 1000.0:.1f}–{x1 / 1000.0:.1f} × "
                f"{y0 / 1000.0:.1f}–{y1 / 1000.0:.1f} mm)"
            )

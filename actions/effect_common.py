"""Shared helpers for screen overlay effects."""

import math
from pathlib import Path

from PyQt6.QtCore import QPointF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

SOUND_EFFECTS_DIR = Path(__file__).resolve().parent.parent / "soundeffects"


def set_overlay_impact(overlay, nx: float, ny: float) -> None:
    """Set normalized impact point (0–1) on an effect overlay."""
    overlay.IMPACT_NX = max(0.08, min(0.92, nx))
    overlay.IMPACT_NY = max(0.08, min(0.88, ny))


def apply_impact_from_click(overlays, global_point) -> None:
    """Update every overlay on the screen the user clicked."""
    for overlay in overlays:
        geo = overlay.geometry()
        if geo.contains(global_point):
            nx = (global_point.x() - geo.x()) / max(geo.width(), 1)
            ny = (global_point.y() - geo.y()) / max(geo.height(), 1)
            set_overlay_impact(overlay, nx, ny)


class OverlayBase(QWidget):
    finished = pyqtSignal()

    ORIGIN_NX = 0.50
    ORIGIN_NY = 0.86
    IMPACT_NX = 0.50
    IMPACT_NY = 0.40

    def __init__(self, screen_geometry, *, is_primary: bool = False):
        super().__init__()
        self._is_primary = is_primary
        self.setGeometry(screen_geometry)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._elapsed = 0
        self._active = False
        self._origin = QPointF()
        self._impact_pos = QPointF()
        self._projectile_pos = QPointF()
        self._flash = 0.0
        self._shake = 0.0
        self._hit = False
        self.hide()

    @staticmethod
    def _lerp(a: float, b: float, t: float) -> float:
        return a + (b - a) * t

    @staticmethod
    def _smoothstep(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    def _screen_points(self) -> tuple[QPointF, QPointF]:
        w, h = self.width(), self.height()
        return (
            QPointF(w * self.ORIGIN_NX, h * self.ORIGIN_NY),
            QPointF(w * self.IMPACT_NX, h * self.IMPACT_NY),
        )

    def _arc_at(self, flight_t: float) -> QPointF:
        """Position along throw arc; flight_t goes from 0.0 to 1.0."""
        o, impact = self._origin, self._impact_pos
        t = min(flight_t, 1.0)
        power = getattr(self, "FLIGHT_POWER", 1.9)
        t = t ** power
        x = self._lerp(o.x(), impact.x(), t)
        arc_height = getattr(self, "ARC_HEIGHT", 65)
        arc = -arc_height * math.sin(t * math.pi)
        y = self._lerp(o.y(), impact.y(), t) + arc
        return QPointF(x, y)

    def _arc_position(self, progress: float) -> QPointF:
        o, impact = self._origin, self._impact_pos
        t = min(progress / self.HIT_AT, 1.0)
        power = getattr(self, "FLIGHT_POWER", 1.9)
        t = t ** power
        x = self._lerp(o.x(), impact.x(), t)
        arc_height = getattr(self, "ARC_HEIGHT", 65)
        arc = -arc_height * math.sin(t * math.pi)
        y = self._lerp(o.y(), impact.y(), t) + arc
        return QPointF(x, y)

    def _begin(self):
        if not self._is_primary:
            self.finished.emit()
            return False
        self._timer.stop()
        self._origin, self._impact_pos = self._screen_points()
        self._projectile_pos = self._origin
        self._flash = 0.0
        self._shake = 0.0
        self._hit = False
        self._elapsed = 0
        self._active = True
        self.show()
        self.raise_()
        self._timer.start(16)
        return True

    def _finish(self):
        self._timer.stop()
        self._active = False
        self.update()
        self.hide()
        self.finished.emit()

    def _tick_base(self, progress: float):
        if progress < self.HIT_AT:
            self._projectile_pos = self._arc_position(progress)
        elif not self._hit:
            self._hit = True
            self._projectile_pos = self._impact_pos
            self._flash = 1.0
            self._shake = 8.0
            self._on_hit()

        self._flash *= 0.82
        self._shake *= 0.74
        fade_done = self._flash < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _on_hit(self):
        pass

    def _apply_shake(self, painter: QPainter):
        if self._shake > 0.2:
            w, h = self.width(), self.height()
            cx, cy = w * self.IMPACT_NX, h * self.IMPACT_NY
            push = self._shake * 0.35
            scale = 1.0 + self._shake * 0.005
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx + push, -cy - push * 0.3)

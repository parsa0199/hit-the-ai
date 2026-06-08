#!/usr/bin/env python3
"""Desktop baseball bat — bonk the screen."""

import math
import sys

from PyQt6.QtCore import QPointF, QTimer, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QApplication, QMainWindow, QPushButton, QVBoxLayout, QWidget


from .effect_common import SOUND_EFFECTS_DIR

BAT_SOUND = SOUND_EFFECTS_DIR / "freesound_community-bonk-sound-effect-36055.mp3"
SOUND_DELAY_MS = 380


class BatSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(BAT_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class BatOverlay(QWidget):
    finished = pyqtSignal()

    DURATION_MS = 920
    FADE_MS = 200
    SWING_END = 0.54

    GRIP_NX = 0.50
    GRIP_NY = 0.84
    IMPACT_NX = 0.50
    IMPACT_NY = 0.38
    BAT_WIDTH_SCALE = 1.38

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
        self._grip = QPointF()
        self._impact_pos = QPointF()
        self._angle = 0.0
        self._bat_length = 400.0
        self._impact_flash = 0.0
        self._shockwave = 0.0
        self._shake = 0.0
        self._bonked = False
        self._star_angles = [i * (math.pi / 3) + 0.2 for i in range(6)]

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
        grip = QPointF(w * self.GRIP_NX, h * self.GRIP_NY)
        impact = QPointF(w * self.IMPACT_NX, h * self.IMPACT_NY)
        return grip, impact

    def _update_bat_length(self):
        dx = self._impact_pos.x() - self._grip.x()
        dy = self._impact_pos.y() - self._grip.y()
        self._bat_length = math.hypot(dx, dy)

    def _compute_angle(self, progress: float) -> float:
        _, impact = self._screen_points()
        grip = self._grip
        strike_angle = math.atan2(impact.y() - grip.y(), impact.x() - grip.x())
        windup_angle = strike_angle + 1.55
        follow_angle = strike_angle - 0.35

        if progress < 0.34:
            u = self._smoothstep(progress / 0.34)
            return self._lerp(windup_angle + 0.2, windup_angle, u)
        if progress < self.SWING_END:
            u = self._smoothstep((progress - 0.34) / (self.SWING_END - 0.34))
            return self._lerp(windup_angle, strike_angle, u ** 0.58)
        u = self._smoothstep((progress - self.SWING_END) / (1.0 - self.SWING_END))
        return self._lerp(strike_angle, follow_angle, u)

    def _bat_tip(self) -> QPointF:
        return QPointF(
            self._grip.x() + math.cos(self._angle) * self._bat_length,
            self._grip.y() + math.sin(self._angle) * self._bat_length,
        )

    def swing(self):
        if not self._is_primary:
            self.finished.emit()
            return

        self._timer.stop()
        self._grip, self._impact_pos = self._screen_points()
        self._update_bat_length()
        self._angle = self._compute_angle(0.0)
        self._impact_flash = 0.0
        self._shockwave = 0.0
        self._shake = 0.0
        self._bonked = False
        self._elapsed = 0
        self._active = True

        self.show()
        self.raise_()
        self._timer.start(16)

    def _finish(self):
        self._timer.stop()
        self._active = False
        self.update()
        self.hide()
        self.finished.emit()

    def _trigger_bonk(self):
        self._impact_flash = 1.0
        self._shockwave = 0.0
        self._shake = 9.0

    def _tick(self):
        self._elapsed += 16
        progress = min(self._elapsed / self.DURATION_MS, 1.0)
        self._angle = self._compute_angle(progress)

        if not self._bonked and progress >= self.SWING_END - 0.02:
            self._bonked = True
            self._trigger_bonk()

        self._impact_flash *= 0.82
        if self._bonked and progress < self.SWING_END + 0.15:
            self._shockwave = min(self._shockwave + 0.1, 1.0)
        self._shockwave *= 0.88
        self._shake *= 0.72

        self.update()

        fade_done = self._impact_flash < 0.04 and self._shockwave < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _draw_bat(self, painter: QPainter):
        grip = self._grip
        tip = self._bat_tip()
        dx = tip.x() - grip.x()
        dy = tip.y() - grip.y()
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length, dx / length

        def point_at(t: float, half_w: float) -> tuple[QPointF, QPointF]:
            cx = self._lerp(grip.x(), tip.x(), t)
            cy = self._lerp(grip.y(), tip.y(), t)
            w = half_w * self.BAT_WIDTH_SCALE
            return (
                QPointF(cx + px * w, cy + py * w),
                QPointF(cx - px * w, cy - py * w),
            )

        # Narrow handle at grip (bottom), wide barrel at tip (impact)
        left_pts: list[QPointF] = []
        right_pts: list[QPointF] = []
        samples = [
            (0.0, 5), (0.08, 5.5), (0.20, 6.5), (0.40, 9),
            (0.62, 12), (0.85, 15), (1.0, 16),
        ]
        for t, half_w in samples:
            l, r = point_at(t, half_w)
            left_pts.append(l)
            right_pts.append(r)

        bat_path = QPainterPath()
        bat_path.moveTo(left_pts[0])
        for p in left_pts[1:]:
            bat_path.lineTo(p)
        for p in reversed(right_pts):
            bat_path.lineTo(p)
        bat_path.closeSubpath()

        shadow = QPainterPath(bat_path)
        shadow.translate(4, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 55))
        painter.drawPath(shadow)

        wood = QLinearGradient(grip, tip)
        wood.setColorAt(0, QColor(100, 62, 30))
        wood.setColorAt(0.25, QColor(140, 92, 48))
        wood.setColorAt(0.55, QColor(196, 138, 68))
        wood.setColorAt(1, QColor(175, 118, 58))
        painter.setBrush(QBrush(wood))
        painter.setPen(QPen(QColor(70, 42, 18), 2))
        painter.drawPath(bat_path)

        # Wood grain lines
        grain_pen = QPen(QColor(90, 55, 24, 120), 1.2)
        painter.setPen(grain_pen)
        for t in (0.30, 0.45, 0.58, 0.72, 0.86):
            l, r = point_at(t, 7 if t < 0.6 else 11)
            painter.drawLine(l, r)

        # Rubber grip tape on narrow handle (bottom)
        grip_path = QPainterPath()
        gl, gr = point_at(0.03, 5.5)
        gl2, gr2 = point_at(0.15, 6)
        grip_path.moveTo(gl)
        grip_path.lineTo(gl2)
        grip_path.lineTo(gr2)
        grip_path.lineTo(gr)
        grip_path.closeSubpath()
        painter.setBrush(QBrush(QColor(28, 28, 32)))
        painter.setPen(QPen(QColor(10, 10, 12), 1.2))
        painter.drawPath(grip_path)

        # Grip tape rings
        ring_pen = QPen(QColor(50, 50, 55), 1)
        painter.setPen(ring_pen)
        for t in (0.05, 0.09, 0.13):
            l, r = point_at(t, 5.5)
            painter.drawLine(l, r)

        # Knob at butt of handle (bottom, near your hand)
        knob = QRadialGradient(grip, 12)
        knob.setColorAt(0, QColor(90, 55, 28))
        knob.setColorAt(1, QColor(50, 30, 14))
        painter.setBrush(QBrush(knob))
        painter.setPen(QPen(QColor(40, 24, 10), 1.5))
        painter.drawEllipse(grip, 14, 13)

        # Rounded barrel end where bat hits the screen
        cap_center = tip
        painter.setBrush(QBrush(QColor(185, 125, 62)))
        painter.setPen(QPen(QColor(70, 42, 18), 1.5))
        painter.drawEllipse(cap_center, 12, 11)

    def _draw_star(self, painter: QPainter, cx: float, cy: float, size: float, alpha: float):
        path = QPainterPath()
        for i in range(8):
            angle = i * (math.pi / 4)
            radius = size if i % 2 == 0 else size * 0.42
            x = cx + math.cos(angle) * radius
            y = cy + math.sin(angle) * radius
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        path.closeSubpath()
        painter.setBrush(QBrush(QColor(255, 240, 120, int(220 * alpha))))
        painter.setPen(QPen(QColor(180, 100, 20, int(200 * alpha)), 1.5))
        painter.drawPath(path)

    def _draw_impact(self, painter: QPainter):
        if self._impact_flash < 0.03 and self._shockwave < 0.03:
            return

        cx, cy = self._impact_pos.x(), self._impact_pos.y()

        if self._shockwave > 0.03:
            radius = 16 + self._shockwave * 58
            pen = QPen(QColor(255, 255, 255, int(140 * self._shockwave)), 3)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), radius, radius * 0.65)

        if self._impact_flash > 0.05:
            flash = QRadialGradient(QPointF(cx, cy), 36)
            flash.setColorAt(0, QColor(255, 255, 255, int(190 * self._impact_flash)))
            flash.setColorAt(0.4, QColor(255, 220, 120, int(90 * self._impact_flash)))
            flash.setColorAt(1, QColor(255, 200, 80, 0))
            painter.setBrush(QBrush(flash))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx, cy), 34, 26)

            for i, angle in enumerate(self._star_angles):
                dist = 28 + (i % 3) * 14
                sx = cx + math.cos(angle) * dist
                sy = cy + math.sin(angle) * dist
                self._draw_star(painter, sx, sy, 10 + (i % 2) * 4, self._impact_flash)

            bonk_pen = QPen(QColor(255, 255, 255, int(180 * self._impact_flash)), 2)
            painter.setPen(bonk_pen)
            for angle in self._star_angles[:4]:
                painter.drawLine(
                    QPointF(cx, cy),
                    QPointF(cx + math.cos(angle) * 42, cy + math.sin(angle) * 42),
                )

    def paintEvent(self, _event):
        if not self._active:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._shake > 0.2:
            w, h = self.width(), self.height()
            cx, cy = w * self.IMPACT_NX, h * self.IMPACT_NY
            push = self._shake * 0.45
            scale = 1.0 + self._shake * 0.006
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx + push, -cy - push * 0.3)

        self._draw_bat(painter)
        self._draw_impact(painter)
        painter.end()


def main():
    from PyQt6.QtGui import QCloseEvent
    from PyQt6.QtWidgets import QLabel

    class Panel(QMainWindow):
        def __init__(self, overlays):
            super().__init__()
            self._overlays = overlays
            self._busy = False
            self._sound = BatSound()
            self.setWindowTitle("Bat")
            self.setFixedSize(220, 130)
            self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
            btn = QPushButton("BONK")
            btn.clicked.connect(self._swing)
            self.setCentralWidget(btn)

        def _swing(self):
            if self._busy:
                return
            self._busy = True
            QTimer.singleShot(SOUND_DELAY_MS, self._sound.play)
            pending = sum(1 for o in self._overlays if o._is_primary)

            def done():
                nonlocal pending
                pending -= 1
                if pending <= 0:
                    self._busy = False

            for o in self._overlays:
                if o._is_primary:
                    o.finished.connect(done, Qt.ConnectionType.SingleShotConnection)
                o.swing()

        def closeEvent(self, event: QCloseEvent):
            for o in self._overlays:
                o._timer.stop()
                o.hide()
            QApplication.instance().quit()
            event.accept()

    app = QApplication(sys.argv)
    primary = app.primaryScreen()
    overlays = [BatOverlay(s.geometry(), is_primary=(s is primary)) for s in app.screens()]
    panel = Panel(overlays)
    panel.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

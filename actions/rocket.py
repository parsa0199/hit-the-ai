#!/usr/bin/env python3
"""Rocket launcher effect."""

import math

from PyQt6.QtCore import QPointF, QTimer, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QWidget

from .effect_common import SOUND_EFFECTS_DIR

ROCKET_SOUND = SOUND_EFFECTS_DIR / "49053354-rocket-launcher-307512.mp3"
SOUND_DELAY_MS = 120


class RocketSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(ROCKET_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class RocketOverlay(QWidget):
    finished = pyqtSignal()

    DURATION_MS = 1400
    FADE_MS = 250
    LAUNCHER_NX = 0.50
    LAUNCHER_NY = 0.90
    IMPACT_NX = 0.50
    IMPACT_NY = 0.40
    HIT_AT = 0.58
    EXPLODE_AT = 0.62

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
        self._launcher = QPointF()
        self._impact_pos = QPointF()
        self._rocket_pos = QPointF()
        self._flash = 0.0
        self._boom = 0.0
        self._shake = 0.0
        self._launched = False
        self._exploded = False
        self.hide()

    @staticmethod
    def _lerp(a, b, t):
        return a + (b - a) * t

    @staticmethod
    def _smoothstep(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    def _screen_points(self):
        w, h = self.width(), self.height()
        return QPointF(w * self.LAUNCHER_NX, h * self.LAUNCHER_NY), QPointF(w * self.IMPACT_NX, h * self.IMPACT_NY)

    def fire(self):
        if not self._is_primary:
            self.finished.emit()
            return
        self._timer.stop()
        self._launcher, self._impact_pos = self._screen_points()
        self._rocket_pos = QPointF(self._launcher.x(), self._launcher.y() - 60)
        self._flash = self._boom = self._shake = 0.0
        self._launched = self._exploded = False
        self._elapsed = self._active = 0
        self._active = True
        self.show()
        self.raise_()
        self._timer.start(16)

    def _finish(self):
        self._timer.stop()
        self._active = False
        self.hide()
        self.finished.emit()

    def _tick(self):
        self._elapsed += 16
        p = min(self._elapsed / self.DURATION_MS, 1.0)
        launch = QPointF(self._launcher.x(), self._launcher.y() - 58)
        if p >= 0.08:
            self._launched = True
            t = self._smoothstep(min((p - 0.08) / (self.HIT_AT - 0.08), 1.0))
            self._rocket_pos = QPointF(
                self._lerp(launch.x(), self._impact_pos.x(), t),
                self._lerp(launch.y(), self._impact_pos.y(), t),
            )
        if p >= self.EXPLODE_AT and not self._exploded:
            self._exploded = True
            self._flash = self._boom = 1.0
            self._shake = 12.0
        self._flash *= 0.78
        self._boom *= 0.86
        self._shake *= 0.72
        self.update()
        if p >= 1.0 and self._flash < 0.04 and self._boom < 0.04:
            self._finish()

    def _draw_launcher(self, painter: QPainter):
        gx, gy = self._launcher.x(), self._launcher.y()
        painter.setBrush(QBrush(QColor(45, 50, 40)))
        painter.setPen(QPen(QColor(20, 22, 18), 2))
        painter.drawRoundedRect(int(gx - 36), int(gy - 8), 72, 50, 8, 8)
        painter.setBrush(QBrush(QColor(60, 65, 55)))
        painter.drawRect(int(gx - 10), int(gy - 58), 20, 52)

    def _draw_rocket(self, painter: QPainter, pos: QPointF):
        angle = math.atan2(self._impact_pos.y() - pos.y(), self._impact_pos.x() - pos.x()) + math.pi / 2
        painter.save()
        painter.translate(pos)
        painter.rotate(math.degrees(angle))
        painter.setBrush(QBrush(QColor(180, 50, 40)))
        painter.setPen(QPen(QColor(80, 20, 15), 1.5))
        painter.drawRect(-8, -24, 16, 48)
        painter.setBrush(QBrush(QColor(90, 95, 100)))
        painter.drawRect(-5, 20, 10, 8)
        trail = QRadialGradient(QPointF(0, 28), 16)
        trail.setColorAt(0, QColor(255, 220, 80, 200))
        trail.setColorAt(1, QColor(255, 80, 0, 0))
        painter.setBrush(QBrush(trail))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(0, 30), 10, 14)
        painter.restore()

    def _draw_explosion(self, painter: QPainter):
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        b = self._boom
        outer = QRadialGradient(QPointF(cx, cy), 110)
        outer.setColorAt(0, QColor(255, 255, 200, int(220 * b)))
        outer.setColorAt(0.25, QColor(255, 160, 40, int(180 * b)))
        outer.setColorAt(0.55, QColor(255, 80, 0, int(100 * b)))
        outer.setColorAt(1, QColor(80, 0, 0, 0))
        painter.setBrush(QBrush(outer))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 105, 80)
        smoke = QRadialGradient(QPointF(cx, cy), 70)
        smoke.setColorAt(0, QColor(80, 80, 80, int(120 * b)))
        smoke.setColorAt(1, QColor(40, 40, 40, 0))
        painter.setBrush(QBrush(smoke))
        painter.drawEllipse(QPointF(cx, cy), 65, 50)

    def paintEvent(self, _event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._shake > 0.2:
            cx, cy = self._impact_pos.x(), self._impact_pos.y()
            s = 1.0 + self._shake * 0.008
            painter.translate(cx, cy)
            painter.scale(s, s)
            painter.translate(-cx + self._shake * 0.4, -cy)
        self._draw_launcher(painter)
        if self._launched and not self._exploded:
            self._draw_rocket(painter, self._rocket_pos)
        if self._exploded:
            self._draw_explosion(painter)
        painter.end()

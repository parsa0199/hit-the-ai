#!/usr/bin/env python3
"""Snowball throw effect."""

import math

from PyQt6.QtCore import QPointF, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from .effect_common import OverlayBase, SOUND_EFFECTS_DIR

SNOWBALL_SOUND = SOUND_EFFECTS_DIR / "alex_jauk-snowball-hit-02-279698.mp3"
SOUND_DELAY_MS = 680


class SnowballSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(SNOWBALL_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class SnowballOverlay(OverlayBase):
    LAUNCH_DELAY_MS = 500
    FLIGHT_MS = 180
    FLIGHT_POWER = 2.1
    ARC_HEIGHT = 55

    def throw(self):
        self._begin()

    def _tick(self):
        self._elapsed += 16
        launch_end = self.LAUNCH_DELAY_MS + self.FLIGHT_MS

        if self._elapsed < self.LAUNCH_DELAY_MS:
            self._projectile_pos = self._origin
        elif self._elapsed < launch_end:
            flight_t = (self._elapsed - self.LAUNCH_DELAY_MS) / self.FLIGHT_MS
            self._projectile_pos = self._arc_at(flight_t)
        elif not self._hit:
            self._hit = True
            self._projectile_pos = self._impact_pos
            self._flash = 1.0
            self._shake = 8.0

        if self._hit:
            self._flash *= 0.82
            self._shake *= 0.74
            if self._flash < 0.04:
                self._finish()
                return

        self.update()

    def _draw_snowball(self, painter: QPainter, pos: QPointF, radius: float):
        grad = QRadialGradient(pos, radius * 1.2)
        grad.setColorAt(0, QColor(255, 255, 255))
        grad.setColorAt(0.55, QColor(220, 235, 245))
        grad.setColorAt(1, QColor(180, 200, 220))
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(QColor(160, 180, 200), 1.5))
        painter.drawEllipse(pos, radius, radius)

    def _draw_splat(self, painter: QPainter):
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        alpha = self._flash
        for i in range(10):
            angle = i * (math.pi * 2 / 10)
            dist = 18 + (i % 3) * 12
            r = 8 + (i % 4) * 3
            sx = cx + math.cos(angle) * dist
            sy = cy + math.sin(angle) * dist
            g = QRadialGradient(QPointF(sx, sy), r)
            g.setColorAt(0, QColor(255, 255, 255, int(200 * alpha)))
            g.setColorAt(1, QColor(200, 220, 235, 0))
            painter.setBrush(QBrush(g))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(sx, sy), r, r * 0.8)

        burst = QRadialGradient(QPointF(cx, cy), 50)
        burst.setColorAt(0, QColor(255, 255, 255, int(160 * alpha)))
        burst.setColorAt(0.5, QColor(210, 230, 245, int(80 * alpha)))
        burst.setColorAt(1, QColor(180, 200, 220, 0))
        painter.setBrush(QBrush(burst))
        painter.drawEllipse(QPointF(cx, cy), 48, 36)

    def paintEvent(self, _event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_shake(painter)
        if not self._hit:
            self._draw_snowball(painter, self._projectile_pos, 22)
        else:
            self._draw_splat(painter)
        painter.end()

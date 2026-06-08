#!/usr/bin/env python3
"""Tomato throw effect."""

import math

from PyQt6.QtCore import QPointF, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from .effect_common import OverlayBase, SOUND_EFFECTS_DIR

TOMATO_SOUND = SOUND_EFFECTS_DIR / "freesound_community-tomato-squishwet-103934.mp3"
SOUND_DELAY_MS = 680


class TomatoSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(TOMATO_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class TomatoOverlay(OverlayBase):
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

    def _draw_tomato(self, painter: QPainter, pos: QPointF):
        grad = QRadialGradient(QPointF(pos.x() - 4, pos.y() - 4), 24)
        grad.setColorAt(0, QColor(255, 90, 70))
        grad.setColorAt(0.6, QColor(210, 35, 30))
        grad.setColorAt(1, QColor(150, 20, 18))
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(QColor(100, 15, 12), 1.5))
        painter.drawEllipse(pos, 20, 19)
        painter.setBrush(QBrush(QColor(50, 120, 40)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(pos.x(), pos.y() - 18), 5, 4)

    def _draw_splat(self, painter: QPainter):
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        a = self._flash
        blob = QRadialGradient(QPointF(cx, cy), 65)
        blob.setColorAt(0, QColor(220, 40, 30, int(200 * a)))
        blob.setColorAt(0.45, QColor(180, 25, 20, int(140 * a)))
        blob.setColorAt(1, QColor(120, 10, 10, 0))
        painter.setBrush(QBrush(blob))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 62, 48)

        drip_pen = QPen(QColor(160, 20, 15, int(180 * a)), 4)
        drip_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(drip_pen)
        for i in range(8):
            angle = -math.pi / 2 + (i - 3.5) * 0.35
            painter.drawLine(
                QPointF(cx, cy),
                QPointF(cx + math.cos(angle) * (30 + i * 5), cy + math.sin(angle) * (38 + i * 4)),
            )

    def paintEvent(self, _event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_shake(painter)
        if not self._hit:
            self._draw_tomato(painter, self._projectile_pos)
        else:
            self._draw_splat(painter)
        painter.end()

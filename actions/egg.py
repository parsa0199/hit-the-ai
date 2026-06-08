#!/usr/bin/env python3
"""Egg throw effect."""

import math

from PyQt6.QtCore import QPointF, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from .effect_common import OverlayBase, SOUND_EFFECTS_DIR

EGG_SOUND = SOUND_EFFECTS_DIR / "freesound_community-egg-cracking-6844.mp3"
SOUND_DELAY_MS = 0


class EggSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(EGG_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class EggOverlay(OverlayBase):
    LAUNCH_DELAY_MS = 500
    FLIGHT_MS = 480
    CRACK_HOLD_MS = 1000
    FADE_MS = 200
    FLIGHT_POWER = 2.15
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
            since_hit = self._elapsed - launch_end
            if since_hit < self.CRACK_HOLD_MS:
                self._flash = 1.0
            else:
                fade = (since_hit - self.CRACK_HOLD_MS) / self.FADE_MS
                self._flash = max(0.0, 1.0 - fade)
            self._shake *= 0.74

        self.update()

        total = launch_end + self.CRACK_HOLD_MS + self.FADE_MS
        if self._elapsed >= total and self._flash < 0.04:
            self._finish()

    def _draw_egg(self, painter: QPainter, pos: QPointF):
        painter.setBrush(QBrush(QColor(248, 242, 228)))
        painter.setPen(QPen(QColor(190, 180, 165), 1.5))
        painter.drawEllipse(pos, 14, 18)

    def _draw_crack(self, painter: QPainter):
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        a = self._flash

        shell_pen = QPen(QColor(240, 235, 220, int(220 * a)), 2)
        painter.setPen(shell_pen)
        for i in range(6):
            angle = i * (math.pi / 3) + 0.2
            painter.drawLine(
                QPointF(cx, cy),
                QPointF(cx + math.cos(angle) * 28, cy + math.sin(angle) * 22),
            )

        yolk = QRadialGradient(QPointF(cx, cy + 4), 35)
        yolk.setColorAt(0, QColor(255, 220, 40, int(200 * a)))
        yolk.setColorAt(0.5, QColor(255, 180, 20, int(140 * a)))
        yolk.setColorAt(1, QColor(255, 140, 0, 0))
        painter.setBrush(QBrush(yolk))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy + 6), 32, 24)

        white = QRadialGradient(QPointF(cx - 8, cy - 6), 22)
        white.setColorAt(0, QColor(255, 255, 250, int(160 * a)))
        white.setColorAt(1, QColor(255, 255, 250, 0))
        painter.setBrush(QBrush(white))
        painter.drawEllipse(QPointF(cx - 10, cy - 4), 20, 16)

    def paintEvent(self, _event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_shake(painter)
        if not self._hit:
            self._draw_egg(painter, self._projectile_pos)
        else:
            self._draw_crack(painter)
        painter.end()

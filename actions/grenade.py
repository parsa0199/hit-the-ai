#!/usr/bin/env python3
"""Grenade throw effect."""

import math

from PyQt6.QtCore import QPointF, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from .effect_common import OverlayBase, SOUND_EFFECTS_DIR

GRENADE_SOUND = SOUND_EFFECTS_DIR / "freesound_community-grenade-37637.mp3"
SOUND_DELAY_MS = 900


class GrenadeSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(GRENADE_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class GrenadeOverlay(OverlayBase):
    DURATION_MS = 1500
    FADE_MS = 250
    HIT_AT = 0.42
    EXPLODE_AT = 0.62

    def __init__(self, screen_geometry, *, is_primary: bool = False):
        super().__init__(screen_geometry, is_primary=is_primary)
        self._exploded = False
        self._boom = 0.0

    def throw(self):
        self._exploded = False
        self._boom = 0.0
        self._begin()

    def _tick(self):
        self._elapsed += 16
        progress = min(self._elapsed / self.DURATION_MS, 1.0)

        if progress < self.HIT_AT:
            self._projectile_pos = self._arc_position(progress)
        elif progress < self.EXPLODE_AT:
            self._projectile_pos = self._impact_pos
        elif not self._exploded:
            self._exploded = True
            self._hit = True
            self._flash = 1.0
            self._boom = 1.0
            self._shake = 12.0

        self._flash *= 0.78
        self._boom *= 0.86
        self._shake *= 0.72
        self.update()

        fade_done = self._flash < 0.04 and self._boom < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _draw_grenade(self, painter: QPainter, pos: QPointF):
        painter.setBrush(QBrush(QColor(60, 70, 45)))
        painter.setPen(QPen(QColor(30, 35, 20), 2))
        painter.drawEllipse(pos, 16, 18)
        painter.setBrush(QBrush(QColor(50, 55, 35)))
        painter.drawRect(int(pos.x() - 5), int(pos.y() - 28), 10, 12)
        painter.setPen(QPen(QColor(200, 40, 30), 2))
        painter.drawLine(QPointF(pos.x(), pos.y() - 28), QPointF(pos.x() + 8, pos.y() - 36))

    def _draw_explosion(self, painter: QPainter):
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        b = self._boom
        fire = QRadialGradient(QPointF(cx, cy), 100)
        fire.setColorAt(0, QColor(255, 255, 180, int(210 * b)))
        fire.setColorAt(0.3, QColor(255, 140, 30, int(170 * b)))
        fire.setColorAt(0.65, QColor(200, 50, 0, int(80 * b)))
        fire.setColorAt(1, QColor(60, 0, 0, 0))
        painter.setBrush(QBrush(fire))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 98, 75)

    def paintEvent(self, _event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_shake(painter)
        if not self._exploded:
            self._draw_grenade(painter, self._projectile_pos)
        else:
            self._draw_explosion(painter)
        painter.end()

#!/usr/bin/env python3
"""Desktop flamethrower — blast fire at the screen."""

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

FIRE_SOUND = SOUND_EFFECTS_DIR / "fronbondi_skegs-sfx-flame-thrower-blast-sound-effect-455786.mp3"
SOUND_DELAY_MS = 100


class FireSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(FIRE_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class FiregunOverlay(QWidget):
    finished = pyqtSignal()

    DURATION_MS = 2000
    FADE_MS = 220
    BLAST_START = 0.06
    BLAST_END = 0.88

    GUN_NX = 0.50
    GUN_NY = 0.90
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
        self._gun_pos = QPointF()
        self._nozzle = QPointF()
        self._impact_pos = QPointF()
        self._flame_left: list[QPointF] = []
        self._flame_right: list[QPointF] = []
        self._embers: list[tuple[float, float, float, float]] = []
        self._flash = 0.0
        self._heat = 0.0
        self._shake = 0.0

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
        gun = QPointF(w * self.GUN_NX, h * self.GUN_NY)
        impact = QPointF(w * self.IMPACT_NX, h * self.IMPACT_NY)
        return gun, impact

    def _wobble(self, seed: float, frame: int, amount: float) -> float:
        return math.sin(seed * 9.17 + frame * 0.85) * amount

    def _regenerate_flame(self, frame: int, intensity: float):
        gun, impact = self._screen_points()
        self._nozzle = QPointF(gun.x(), gun.y() - 52)
        start = self._nozzle
        end = impact

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length, dx / length

        self._flame_left = []
        self._flame_right = []
        segments = 18

        for i in range(segments + 1):
            t = i / segments
            cx = self._lerp(start.x(), end.x(), t)
            cy = self._lerp(start.y(), end.y(), t)
            spread = self._lerp(10, 88, t ** 0.75) * intensity
            spread += self._wobble(i * 1.7, frame, 14 * t)
            self._flame_left.append(QPointF(cx + px * spread, cy + py * spread))
            self._flame_right.append(QPointF(cx - px * spread, cy - py * spread))

        if intensity > 0.2 and frame % 3 == 0:
            for seed in range(3):
                et = 0.55 + (frame % 7) * 0.05
                ex = self._lerp(start.x(), end.x(), et) + self._wobble(frame + seed, seed, 40)
                ey = self._lerp(start.y(), end.y(), et) + abs(self._wobble(frame + 3, seed, 25))
                self._embers.append((ex, ey, self._wobble(frame, seed, 4), 1.0))

        self._embers = [
            (x, y - 2.5 - i * 0.3, vx, life * 0.92)
            for i, (x, y, vx, life) in enumerate(self._embers)
            if life > 0.08
        ][:40]

    def blast(self):
        if not self._is_primary:
            self.finished.emit()
            return

        self._timer.stop()
        self._gun_pos, self._impact_pos = self._screen_points()
        self._nozzle = QPointF(self._gun_pos.x(), self._gun_pos.y() - 52)
        self._flame_left = []
        self._flame_right = []
        self._embers = []
        self._flash = 0.0
        self._heat = 0.0
        self._shake = 0.0
        self._elapsed = 0
        self._active = True

        self.show()
        self.raise_()
        self._timer.start(16)

    def _finish(self):
        self._timer.stop()
        self._active = False
        self._flame_left = []
        self._flame_right = []
        self._embers = []
        self.update()
        self.hide()
        self.finished.emit()

    def _tick(self):
        self._elapsed += 16
        progress = min(self._elapsed / self.DURATION_MS, 1.0)
        frame = self._elapsed // 16

        if self.BLAST_START <= progress <= self.BLAST_END:
            blast_t = (progress - self.BLAST_START) / (self.BLAST_END - self.BLAST_START)
            intensity = 0.5 + 0.5 * math.sin(blast_t * math.pi)
            self._regenerate_flame(frame, intensity)
            self._heat = max(self._heat, intensity)
            if progress < self.BLAST_START + 0.06:
                self._flash = 1.0
                self._shake = 6.0
        else:
            self._flame_left = []
            self._flame_right = []

        self._flash *= 0.80
        self._heat *= 0.89
        self._shake *= 0.74

        self.update()

        fade_done = self._flash < 0.04 and self._heat < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _flame_path(self) -> QPainterPath:
        path = QPainterPath()
        if not self._flame_left:
            return path
        path.moveTo(self._flame_left[0])
        for p in self._flame_left[1:]:
            path.lineTo(p)
        for p in reversed(self._flame_right):
            path.lineTo(p)
        path.closeSubpath()
        return path

    def _draw_flame(self, painter: QPainter):
        if not self._flame_left:
            return

        path = self._flame_path()
        gun, impact = self._gun_pos, self._impact_pos

        outer = QLinearGradient(self._nozzle, impact)
        outer.setColorAt(0, QColor(180, 40, 0, 120))
        outer.setColorAt(0.45, QColor(255, 90, 0, 160))
        outer.setColorAt(0.75, QColor(255, 140, 0, 130))
        outer.setColorAt(1, QColor(255, 60, 0, 60))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(outer))
        painter.drawPath(path)

        mid_path = QPainterPath()
        mid_count = max(4, len(self._flame_left) // 3)
        mid_path.moveTo(self._flame_left[mid_count // 2])
        for p in self._flame_left[mid_count // 2 : -mid_count // 2]:
            mid_path.lineTo(p)
        for p in reversed(self._flame_right[mid_count // 2 : -mid_count // 2]):
            mid_path.lineTo(p)
        mid_path.closeSubpath()
        mid = QLinearGradient(self._nozzle, impact)
        mid.setColorAt(0, QColor(255, 180, 40, 180))
        mid.setColorAt(0.5, QColor(255, 230, 80, 200))
        mid.setColorAt(1, QColor(255, 160, 30, 100))
        painter.setBrush(QBrush(mid))
        painter.drawPath(mid_path)

        core = QLinearGradient(self._nozzle, impact)
        core.setColorAt(0, QColor(255, 255, 200, 220))
        core.setColorAt(0.6, QColor(255, 255, 140, 180))
        core.setColorAt(1, QColor(255, 200, 60, 80))
        painter.setBrush(QBrush(core))
        painter.drawEllipse(self._nozzle, 14, 10)
        painter.drawEllipse(impact, 28, 22)

        for x, y, _, life in self._embers:
            size = 3 + life * 4
            ember = QRadialGradient(QPointF(x, y), size)
            ember.setColorAt(0, QColor(255, 240, 120, int(200 * life)))
            ember.setColorAt(1, QColor(255, 80, 0, 0))
            painter.setBrush(QBrush(ember))
            painter.drawEllipse(QPointF(x, y), size, size)

    def _draw_flamethrower(self, painter: QPainter):
        gun = self._gun_pos
        gx, gy = gun.x(), gun.y()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 55))
        painter.drawRoundedRect(int(gx - 38), int(gy - 6), 76, 58, 10, 10)

        tank_grad = QLinearGradient(gx - 30, gy, gx + 30, gy + 40)
        tank_grad.setColorAt(0, QColor(55, 62, 48))
        tank_grad.setColorAt(0.5, QColor(38, 44, 34))
        tank_grad.setColorAt(1, QColor(28, 32, 24))
        painter.setBrush(QBrush(tank_grad))
        painter.setPen(QPen(QColor(18, 20, 14), 2))
        painter.drawRoundedRect(int(gx - 32), int(gy), 64, 44, 10, 10)

        painter.setBrush(QBrush(QColor(180, 40, 20)))
        painter.setPen(QPen(QColor(80, 20, 10), 1.5))
        painter.drawRect(int(gx - 34), int(gy + 10), 8, 24)

        nozzle_grad = QLinearGradient(gx, gy - 50, gx, gy - 10)
        nozzle_grad.setColorAt(0, QColor(90, 92, 88))
        nozzle_grad.setColorAt(1, QColor(50, 52, 48))
        painter.setBrush(QBrush(nozzle_grad))
        painter.setPen(QPen(QColor(25, 25, 22), 1.5))
        painter.drawRoundedRect(int(gx - 14), int(gy - 52), 28, 54, 4, 4)

        painter.setBrush(QBrush(QColor(35, 38, 32)))
        painter.drawRect(int(gx - 20), int(gy + 18), 40, 14)

        if self._heat > 0.05:
            glow = QRadialGradient(QPointF(gx, gy - 48), 20)
            glow.setColorAt(0, QColor(255, 200, 80, int(180 * self._heat)))
            glow.setColorAt(1, QColor(255, 80, 0, 0))
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(QPointF(gx, gy - 48), 18, 14)

    def _draw_impact(self, painter: QPainter):
        if self._flash < 0.03 and self._heat < 0.03:
            return

        cx, cy = self._impact_pos.x(), self._impact_pos.y()

        if self._heat > 0.04:
            scorch = QRadialGradient(QPointF(cx, cy), 100)
            scorch.setColorAt(0, QColor(255, 220, 100, int(140 * self._heat)))
            scorch.setColorAt(0.35, QColor(255, 120, 20, int(90 * self._heat)))
            scorch.setColorAt(0.7, QColor(180, 40, 0, int(50 * self._heat)))
            scorch.setColorAt(1, QColor(80, 0, 0, 0))
            painter.setBrush(QBrush(scorch))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx, cy), 95, 70)

        if self._flash > 0.05:
            flash = QRadialGradient(QPointF(cx, cy), 40)
            flash.setColorAt(0, QColor(255, 255, 220, int(170 * self._flash)))
            flash.setColorAt(0.5, QColor(255, 180, 60, int(80 * self._flash)))
            flash.setColorAt(1, QColor(255, 100, 0, 0))
            painter.setBrush(QBrush(flash))
            painter.drawEllipse(QPointF(cx, cy), 38, 28)

    def paintEvent(self, _event):
        if not self._active:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._shake > 0.2:
            w, h = self.width(), self.height()
            cx, cy = w * self.IMPACT_NX, h * self.IMPACT_NY
            push = self._shake * 0.25
            scale = 1.0 + self._shake * 0.004
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx + push * 0.3, -cy - push * 0.2)

        self._draw_flame(painter)
        self._draw_impact(painter)
        self._draw_flamethrower(painter)

        painter.end()


def main():
    from PyQt6.QtGui import QCloseEvent

    class Panel(QMainWindow):
        def __init__(self, overlays):
            super().__init__()
            self._overlays = overlays
            self._busy = False
            self._sound = FireSound()
            self.setWindowTitle("Flamethrower")
            self.setFixedSize(220, 130)
            self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
            btn = QPushButton("🔥 BLAST")
            btn.clicked.connect(self._blast)
            self.setCentralWidget(btn)

        def _blast(self):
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
                o.blast()

        def closeEvent(self, event: QCloseEvent):
            for o in self._overlays:
                o._timer.stop()
                o.hide()
            QApplication.instance().quit()
            event.accept()

    app = QApplication(sys.argv)
    primary = app.primaryScreen()
    overlays = [FiregunOverlay(s.geometry(), is_primary=(s is primary)) for s in app.screens()]
    panel = Panel(overlays)
    panel.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

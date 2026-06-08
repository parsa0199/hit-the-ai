#!/usr/bin/env python3
"""Desktop taser — zap the screen with electric arcs."""

import math
import sys
from dataclasses import dataclass, field

from PyQt6.QtCore import QPointF, QTimer, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QCloseEvent,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


from .effect_common import SOUND_EFFECTS_DIR

TASER_SOUND = SOUND_EFFECTS_DIR / "u_l8g8ksncom-snd_tacataca3-412245.mp3"
SOUND_DELAY_MS = 80


@dataclass
class LightningBolt:
    points: list[QPointF] = field(default_factory=list)
    alpha: float = 1.0
    width: float = 3.0


class TaserSound:
    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(TASER_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


class TaserOverlay(QWidget):
    finished = pyqtSignal()

    DURATION_MS = 2000
    FADE_MS = 220
    ZAP_START = 0.08
    ZAP_END = 0.88

    # POV — stun gun at bottom, arc hits upper-center of screen
    GUN_NX = 0.50
    GUN_NY = 0.91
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
        self._impact_pos = QPointF()
        self._gun_pos = QPointF()
        self._bolts: list[LightningBolt] = []
        self._flash = 0.0
        self._glow = 0.0
        self._shake = 0.0
        self._spark_seeds = list(range(24))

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

    def _jitter(self, seed: int, frame: int, amount: float) -> float:
        return math.sin(seed * 12.989 + frame * 0.71) * amount

    def _build_bolt(self, start: QPointF, end: QPointF, seed: int, frame: int, segments: int = 14) -> list[QPointF]:
        points = [start]
        for i in range(1, segments):
            t = i / segments
            x = self._lerp(start.x(), end.x(), t)
            y = self._lerp(start.y(), end.y(), t)
            spread = (1.0 - abs(t - 0.5) * 1.6) * 55
            x += self._jitter(seed + i, frame, spread)
            y += self._jitter(seed + i + 40, frame, spread * 0.65)
            points.append(QPointF(x, y))
        points.append(end)
        return points

    def _regenerate_bolts(self, frame: int, intensity: float):
        gun, impact = self._screen_points()
        muzzle = QPointF(gun.x(), gun.y() - 38)
        self._bolts = []

        targets = [
            impact,
            QPointF(impact.x() - 28, impact.y() + 12),
            QPointF(impact.x() + 32, impact.y() + 8),
            QPointF(impact.x() - 12, impact.y() - 18),
            QPointF(impact.x() + 18, impact.y() - 14),
        ]

        widths = [4.2, 2.8, 2.6, 2.2, 2.0]
        for i, target in enumerate(targets):
            if i == 0 or intensity > 0.35:
                bolt = LightningBolt(
                    points=self._build_bolt(muzzle, target, seed=i * 17 + 3, frame=frame, segments=12 + i * 2),
                    alpha=intensity,
                    width=widths[i],
                )
                self._bolts.append(bolt)

    def tase(self):
        if not self._is_primary:
            self.finished.emit()
            return

        self._timer.stop()
        self._gun_pos, self._impact_pos = self._screen_points()
        self._bolts = []
        self._flash = 0.0
        self._glow = 0.0
        self._shake = 0.0
        self._elapsed = 0
        self._active = True

        self.show()
        self.raise_()
        self._timer.start(16)

    def _finish(self):
        self._timer.stop()
        self._active = False
        self._bolts = []
        self.update()
        self.hide()
        self.finished.emit()

    def _tick(self):
        self._elapsed += 16
        progress = min(self._elapsed / self.DURATION_MS, 1.0)
        frame = self._elapsed // 16

        if self.ZAP_START <= progress <= self.ZAP_END:
            zap_t = (progress - self.ZAP_START) / (self.ZAP_END - self.ZAP_START)
            intensity = 0.55 + 0.45 * math.sin(zap_t * math.pi)
            self._regenerate_bolts(frame, intensity)
            self._glow = max(self._glow, intensity)
            if progress < self.ZAP_START + 0.08:
                self._flash = 1.0
                self._shake = 7.0
        else:
            self._bolts = []

        self._flash *= 0.78
        self._glow *= 0.88
        self._shake *= 0.74

        self.update()

        fade_done = self._flash < 0.04 and self._glow < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _draw_taser_gun(self, painter: QPainter):
        gun = self._gun_pos
        gx, gy = gun.x(), gun.y()

        # Shadow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawRoundedRect(int(gx - 34), int(gy - 10), 68, 52, 8, 8)

        # Grip — dark rubber
        grip_grad = QLinearGradient(gx - 20, gy + 10, gx + 20, gy + 40)
        grip_grad.setColorAt(0, QColor(35, 38, 42))
        grip_grad.setColorAt(1, QColor(18, 20, 24))
        painter.setBrush(QBrush(grip_grad))
        painter.setPen(QPen(QColor(10, 10, 12), 1.5))
        painter.drawRoundedRect(int(gx - 22), int(gy + 4), 44, 38, 6, 6)

        # Body — yellow industrial plastic
        body_grad = QLinearGradient(gx - 30, gy - 30, gx + 30, gy)
        body_grad.setColorAt(0, QColor(255, 220, 40))
        body_grad.setColorAt(0.5, QColor(230, 185, 20))
        body_grad.setColorAt(1, QColor(180, 140, 10))
        painter.setBrush(QBrush(body_grad))
        painter.setPen(QPen(QColor(80, 60, 0), 2))
        painter.drawRoundedRect(int(gx - 30), int(gy - 32), 60, 40, 8, 8)

        # Warning stripe
        painter.setBrush(QBrush(QColor(20, 20, 22)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(int(gx - 28), int(gy - 8), 56, 8)

        # Electrodes / prongs
        painter.setBrush(QBrush(QColor(190, 195, 205)))
        painter.setPen(QPen(QColor(60, 65, 75), 1.2))
        painter.drawRect(int(gx - 18), int(gy - 48), 8, 18)
        painter.drawRect(int(gx + 10), int(gy - 48), 8, 18)

        # Arc emitter glow between prongs
        if self._glow > 0.05:
            glow = QRadialGradient(QPointF(gx, gy - 38), 22)
            glow.setColorAt(0, QColor(180, 230, 255, int(200 * self._glow)))
            glow.setColorAt(0.5, QColor(80, 180, 255, int(120 * self._glow)))
            glow.setColorAt(1, QColor(0, 120, 255, 0))
            painter.setBrush(QBrush(glow))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(gx, gy - 38), 24, 16)

        # Status LED
        led_color = QColor(80, 255, 120) if self._glow > 0.1 else QColor(40, 50, 45)
        painter.setBrush(QBrush(led_color))
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        painter.drawEllipse(QPointF(gx + 20, gy - 18), 4, 4)

    def _draw_bolt(self, painter: QPainter, bolt: LightningBolt):
        if len(bolt.points) < 2 or bolt.alpha < 0.05:
            return

        # Outer glow
        glow_pen = QPen(QColor(60, 160, 255, int(90 * bolt.alpha)), bolt.width + 8)
        glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        glow_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(glow_pen)
        path = QPainterPath()
        path.moveTo(bolt.points[0])
        for p in bolt.points[1:]:
            path.lineTo(p)
        painter.drawPath(path)

        # Core arc — white-hot center
        core_pen = QPen(QColor(220, 245, 255, int(240 * bolt.alpha)), bolt.width)
        core_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        core_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(core_pen)
        painter.drawPath(path)

        # Inner blue vein
        vein_pen = QPen(QColor(100, 200, 255, int(200 * bolt.alpha)), max(bolt.width - 1.5, 1))
        vein_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(vein_pen)
        painter.drawPath(path)

    def _draw_impact(self, painter: QPainter):
        if self._flash < 0.03 and self._glow < 0.03:
            return

        cx, cy = self._impact_pos.x(), self._impact_pos.y()

        if self._glow > 0.04:
            burst = QRadialGradient(QPointF(cx, cy), 80)
            burst.setColorAt(0, QColor(200, 240, 255, int(160 * self._glow)))
            burst.setColorAt(0.35, QColor(80, 180, 255, int(90 * self._glow)))
            burst.setColorAt(1, QColor(0, 80, 200, 0))
            painter.setBrush(QBrush(burst))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx, cy), 75, 55)

            ring_pen = QPen(QColor(140, 220, 255, int(180 * self._glow)), 2.5)
            painter.setPen(ring_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 18 + self._glow * 40, 14 + self._glow * 28)

        if self._flash > 0.05:
            flash = QRadialGradient(QPointF(cx, cy), 30)
            flash.setColorAt(0, QColor(255, 255, 255, int(200 * self._flash)))
            flash.setColorAt(0.4, QColor(180, 230, 255, int(100 * self._flash)))
            flash.setColorAt(1, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(flash))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx, cy), 28, 20)

            spark_pen = QPen(QColor(220, 240, 255, int(220 * self._flash)), 1.8)
            painter.setPen(spark_pen)
            for i, seed in enumerate(self._spark_seeds):
                angle = (seed * 0.92) + self._elapsed * 0.02
                length = 16 + (seed % 5) * 10
                painter.drawLine(
                    QPointF(cx, cy),
                    QPointF(cx + math.cos(angle) * length, cy + math.sin(angle) * length),
                )

    def paintEvent(self, _event):
        if not self._active:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._shake > 0.2:
            w, h = self.width(), self.height()
            cx, cy = w * self.IMPACT_NX, h * self.IMPACT_NY
            push = self._shake * 0.3
            scale = 1.0 + self._shake * 0.005
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx + push * 0.5, -cy - push)

        for bolt in self._bolts:
            self._draw_bolt(painter, bolt)

        self._draw_impact(painter)
        self._draw_taser_gun(painter)

        painter.end()


class ControlPanel(QMainWindow):
    def __init__(self, overlays: list[TaserOverlay]):
        super().__init__()
        self._overlays = overlays
        self._zapping = False
        self._sound = TaserSound()

        self.setWindowTitle("Taser")
        self.setFixedSize(220, 130)
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)

        self._button = QPushButton("⚡ TASE")
        self._button.setFont(QFont("Sans Serif", 14, QFont.Weight.Bold))
        self._button.setMinimumHeight(56)
        self._button.setStyleSheet(
            """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #FFD700, stop:1 #CC9900);
                color: #1a1a1a;
                border: 2px solid #997A00;
                border-radius: 10px;
                padding: 8px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #FFE566, stop:1 #E6AC00);
            }
            QPushButton:pressed {
                background: #997A00;
                color: #fff;
            }
            QPushButton:disabled {
                background: #444;
                color: #888;
                border-color: #333;
            }
            """
        )
        self._button.clicked.connect(self._on_tase)
        layout.addWidget(self._button)

        hint = QLabel("Move via window title bar")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #6a8fa8; font-size: 11px;")
        layout.addWidget(hint)

        self.setStyleSheet("QMainWindow { background: #0d1520; }")

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24, geo.top() + 170)

    def _on_tase(self):
        if self._zapping:
            return
        self._zapping = True
        self._button.setEnabled(False)
        self._button.setText("ZAPPING...")
        QTimer.singleShot(SOUND_DELAY_MS, self._sound.play)

        pending = sum(1 for overlay in self._overlays if overlay._is_primary)

        def on_one_finished():
            nonlocal pending
            pending -= 1
            if pending <= 0:
                self._zapping = False
                self._button.setEnabled(True)
                self._button.setText("⚡ TASE")

        for overlay in self._overlays:
            if overlay._is_primary:
                overlay.finished.connect(on_one_finished, Qt.ConnectionType.SingleShotConnection)
            overlay.tase()

    def closeEvent(self, event: QCloseEvent):
        for overlay in self._overlays:
            overlay._timer.stop()
            overlay.hide()
        QApplication.instance().quit()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Taser")
    app.setQuitOnLastWindowClosed(True)

    overlays = []
    primary = app.primaryScreen()
    for screen in app.screens():
        overlays.append(
            TaserOverlay(screen.geometry(), is_primary=(screen is primary))
        )

    panel = ControlPanel(overlays)
    panel.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
    panel.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

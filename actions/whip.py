#!/usr/bin/env python3
"""Desktop whip — click the button to crack a whip over whatever is on screen."""

import math
import sys
from dataclasses import dataclass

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

WHIP_SOUND = SOUND_EFFECTS_DIR / "universfield-whip-02-242215.mp3"


@dataclass
class WhipNode:
    x: float
    y: float
    px: float
    py: float


class WhipSound:
    """Plays the whip crack sound effect."""

    def __init__(self):
        self._player = QMediaPlayer()
        self._audio = QAudioOutput()
        self._player.setAudioOutput(self._audio)
        self._player.setSource(QUrl.fromLocalFile(str(WHIP_SOUND)))

    def play(self):
        self._player.setPosition(0)
        self._player.play()


SOUND_DELAY_MS = 340


class WhipOverlay(QWidget):
    """Fullscreen transparent overlay that plays the whip animation."""

    finished = pyqtSignal()

    NUM_NODES = 32
    DURATION_MS = 1320
    FADE_MS = 220
    CIRCLE_END = 0.44
    STRIKE_END = 0.62
    GRAVITY = 0.24
    DAMPING_BASE = 0.985
    DAMPING_TIP = 0.997
    CONSTRAINT_ITERS = 9

    # POV: hand at bottom of screen, whip strikes upward into the display
    HANDLE_NX = 0.50
    HANDLE_NY = 0.93
    IMPACT_NX = 0.50
    IMPACT_NY = 0.38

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

        self._nodes: list[WhipNode] = []
        self._seg_lens: list[float] = []
        self._points: list[QPointF] = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._elapsed = 0
        self._active = False
        self._impact_pos = QPointF(0, 0)
        self._impact_flash = 0.0
        self._shockwave = 0.0
        self._crack_sparks: list[tuple[float, float, float, float, float]] = []
        self._shake = 0.0
        self._cracked = False

        self.hide()

    @staticmethod
    def _smoothstep(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    @staticmethod
    def _lerp(a: float, b: float, t: float) -> float:
        return a + (b - a) * t

    def _screen_points(self) -> tuple[QPointF, QPointF]:
        w, h = self.width(), self.height()
        handle = QPointF(w * self.HANDLE_NX, h * self.HANDLE_NY)
        impact = QPointF(w * self.IMPACT_NX, h * self.IMPACT_NY)
        return handle, impact

    def _handle_pivot(self) -> QPointF:
        handle, _ = self._screen_points()
        return QPointF(handle.x(), handle.y() - 45)

    def _handle_target(self, progress: float) -> QPointF:
        _, impact = self._screen_points()
        pivot = self._handle_pivot()
        to_impact = math.atan2(impact.y() - pivot.y(), impact.x() - pivot.x())

        circle_start = to_impact + 1.75
        circle_sweep = math.pi * 1.85
        end_circle = circle_start + circle_sweep
        strike_angle = to_impact - 0.06
        follow_angle = to_impact + 0.22

        if progress < self.CIRCLE_END:
            u = self._smoothstep(progress / self.CIRCLE_END)
            angle = circle_start + circle_sweep * u
            radius = 62 + 26 * math.sin(u * math.pi)
            return QPointF(
                pivot.x() + math.cos(angle) * radius * 1.55,
                pivot.y() + math.sin(angle) * radius * 2.15,
            )
        if progress < self.STRIKE_END:
            u = self._smoothstep((progress - self.CIRCLE_END) / (self.STRIKE_END - self.CIRCLE_END))
            angle = self._lerp(end_circle, strike_angle, u ** 0.55)
            radius = self._lerp(78, 44, u)
            return QPointF(
                pivot.x() + math.cos(angle) * radius * 1.5,
                pivot.y() + math.sin(angle) * radius * 2.0,
            )

        u = self._smoothstep((progress - self.STRIKE_END) / (1.0 - self.STRIKE_END))
        angle = self._lerp(strike_angle, follow_angle, u)
        radius = self._lerp(44, 38, u)
        return QPointF(
            pivot.x() + math.cos(angle) * radius * 1.5,
            pivot.y() + math.sin(angle) * radius * 2.0,
        )

    def _init_chain(self):
        handle, impact = self._screen_points()
        n = self.NUM_NODES
        self._seg_lens = [
            self._lerp(16.0, 5.5, (i / max(n - 2, 1)) ** 1.2)
            for i in range(n - 1)
        ]

        hx, hy = handle.x(), handle.y()
        up_angle = math.atan2(impact.y() - hy, impact.x() - hx)
        start_angle = up_angle + 1.75
        self._nodes = [WhipNode(hx, hy, hx, hy)]

        x, y = hx, hy
        curl = 0.0
        for i in range(1, n):
            curl += self._lerp(0.12, 0.04, i / (n - 1))
            seg = self._seg_lens[i - 1]
            x += math.cos(start_angle + curl) * seg
            y += math.sin(start_angle + curl) * seg
            self._nodes.append(WhipNode(x, y, x, y))

    def _constrain(self, i: int, j: int):
        a = self._nodes[i]
        b = self._nodes[j]
        dx = b.x - a.x
        dy = b.y - a.y
        dist = math.hypot(dx, dy) or 1.0
        target = self._seg_lens[i]
        diff = (dist - target) / dist

        if i == 0:
            b.x -= dx * diff
            b.y -= dy * diff
            return

        half = diff * 0.5
        a.x += dx * half
        a.y += dy * half
        b.x -= dx * half
        b.y -= dy * half

    def _apply_crack_impulse(self, strength: float = 0.48):
        tip = self._nodes[-1]
        pre = self._nodes[-2]
        mid = self._nodes[-4]
        impact = self._impact_pos
        dx = impact.x() - tip.x
        dy = impact.y() - tip.y
        tip.px = tip.x - dx * strength
        tip.py = tip.y - dy * strength
        pre.px = pre.x - dx * strength * 0.42
        pre.py = pre.y - dy * strength * 0.42
        mid.px = mid.x - dx * strength * 0.18
        mid.py = mid.y - dy * strength * 0.18

    def _boost_loop(self, progress: float):
        if progress >= self.CIRCLE_END:
            return

        pivot = self._handle_pivot()
        px, py = pivot.x(), pivot.y()
        n = len(self._nodes)
        spin = (1.0 - progress / self.CIRCLE_END) * 0.22

        for i in range(n // 4, n):
            node = self._nodes[i]
            dx = node.x - px
            dy = node.y - py
            dist = math.hypot(dx, dy) or 1.0
            tx, ty = -dy / dist, dx / dist
            weight = (i / (n - 1)) ** 1.4
            node.x += tx * spin * weight * 18
            node.y += ty * spin * weight * 18

    def _simulate(self, progress: float):
        target = self._handle_target(progress)
        in_circle = progress < self.CIRCLE_END
        in_strike = self.CIRCLE_END <= progress < self.STRIKE_END

        if in_circle:
            drive = 0.74
        elif in_strike:
            drive = 0.88
        else:
            drive = 0.42

        n0 = self._nodes[0]
        n0.px, n0.py = n0.x, n0.y
        n0.x += (target.x() - n0.x) * drive
        n0.y += (target.y() - n0.y) * drive

        n = len(self._nodes)
        gravity_scale = 0.3 if in_circle else 1.0
        for i in range(1, n):
            node = self._nodes[i]
            t = i / (n - 1)
            damping = self._lerp(self.DAMPING_BASE, self.DAMPING_TIP, t ** 1.8)
            if in_circle:
                damping = min(damping + 0.008, 0.996)
            vx = (node.x - node.px) * damping
            vy = (node.y - node.py) * damping + self.GRAVITY * gravity_scale * (0.5 + 0.5 * t)
            node.px, node.py = node.x, node.y
            node.x += vx
            node.y += vy

        self._boost_loop(progress)

        for _ in range(self.CONSTRAINT_ITERS):
            for i in range(n - 1):
                self._constrain(i, i + 1)

        tip = self._nodes[-1]
        dist = math.hypot(tip.x - self._impact_pos.x(), tip.y - self._impact_pos.y())

        if not self._cracked and progress > self.CIRCLE_END + 0.04:
            if dist < 42 or progress >= self.STRIKE_END - 0.03:
                self._apply_crack_impulse(strength=0.52 if dist < 42 else 0.62)
                self._cracked = True
                self._trigger_crack()

    def _catmull_rom_points(self, samples: int = 4) -> list[QPointF]:
        raw = [QPointF(n.x, n.y) for n in self._nodes]
        if len(raw) < 2:
            return raw

        smooth = [raw[0]]
        for i in range(len(raw) - 1):
            p0 = raw[max(i - 1, 0)]
            p1 = raw[i]
            p2 = raw[i + 1]
            p3 = raw[min(i + 2, len(raw) - 1)]
            for j in range(1, samples + 1):
                t = j / samples
                t2 = t * t
                t3 = t2 * t
                x = 0.5 * (
                    (2 * p1.x())
                    + (-p0.x() + p2.x()) * t
                    + (2 * p0.x() - 5 * p1.x() + 4 * p2.x() - p3.x()) * t2
                    + (-p0.x() + 3 * p1.x() - 3 * p2.x() + p3.x()) * t3
                )
                y = 0.5 * (
                    (2 * p1.y())
                    + (-p0.y() + p2.y()) * t
                    + (2 * p0.y() - 5 * p1.y() + 4 * p2.y() - p3.y()) * t2
                    + (-p0.y() + 3 * p1.y() - 3 * p2.y() + p3.y()) * t3
                )
                smooth.append(QPointF(x, y))
        return smooth

    def whip(self):
        if not self._is_primary:
            self.finished.emit()
            return

        self._timer.stop()

        _, impact = self._screen_points()
        self._impact_pos = impact
        self._init_chain()
        self._points = self._catmull_rom_points()
        self._impact_flash = 0.0
        self._shockwave = 0.0
        self._crack_sparks = []
        self._shake = 0.0
        self._cracked = False
        self._elapsed = 0
        self._active = True

        self.show()
        self.raise_()
        self._timer.start(16)

    def _finish(self):
        self._timer.stop()
        self._active = False
        self._nodes = []
        self._points = []
        self._impact_flash = 0.0
        self._shockwave = 0.0
        self._crack_sparks = []
        self.update()
        self.hide()
        self.finished.emit()

    def _trigger_crack(self):
        self._impact_flash = 1.0
        self._shockwave = 0.0
        self._shake = 5.0
        cx, cy = self._impact_pos.x(), self._impact_pos.y()
        for i in range(12):
            angle = math.radians(i * 30)
            length = 22 + (i % 4) * 12
            self._crack_sparks.append(
                (cx, cy, cx + math.cos(angle) * length, cy + math.sin(angle) * length, 1.0)
            )

    def _tick(self):
        self._elapsed += 16
        progress = min(self._elapsed / self.DURATION_MS, 1.0)
        self._simulate(progress)
        self._points = self._catmull_rom_points()

        self._impact_flash *= 0.84
        if self._cracked and progress < self.STRIKE_END + 0.12:
            self._shockwave = min(self._shockwave + 0.08, 1.0)
        self._shockwave *= 0.90
        self._shake *= 0.76

        self.update()

        fade_done = self._impact_flash < 0.04 and self._shockwave < 0.04
        timed_out = self._elapsed >= self.DURATION_MS + self.FADE_MS
        if progress >= 1.0 and (fade_done or timed_out):
            self._finish()

    def _handle_tangent(self, points: list[QPointF], index: int) -> tuple[float, float, float, float]:
        if index < len(points) - 1:
            dx = points[index + 1].x() - points[index].x()
            dy = points[index + 1].y() - points[index].y()
        else:
            dx = points[index].x() - points[index - 1].x()
            dy = points[index].y() - points[index - 1].y()
        dist = math.hypot(dx, dy) or 1.0
        return dx / dist, dy / dist, -dy / dist, dx / dist

    def _build_handle_polygon(self, handle_pts: list[QPointF], width_start: float, width_end: float) -> QPainterPath:
        path = QPainterPath()
        if len(handle_pts) < 2:
            return path

        left: list[QPointF] = []
        right: list[QPointF] = []
        last = len(handle_pts) - 1
        for i, p in enumerate(handle_pts):
            t = i / last
            half_w = self._lerp(width_start, width_end, t) * 0.5
            _, _, nx, ny = self._handle_tangent(handle_pts, i)
            left.append(QPointF(p.x() + nx * half_w, p.y() + ny * half_w))
            right.append(QPointF(p.x() - nx * half_w, p.y() - ny * half_w))

        path.moveTo(left[0])
        for pt in left[1:]:
            path.lineTo(pt)
        for pt in reversed(right):
            path.lineTo(pt)
        path.closeSubpath()
        return path

    def _draw_handle(self, painter: QPainter, points: list[QPointF]):
        handle_len = max(5, int(len(points) * 0.19))
        handle_pts = points[:handle_len]
        if len(handle_pts) < 2:
            return

        grip = handle_pts[0]
        junction = handle_pts[-1]
        tx, ty, nx, ny = self._handle_tangent(handle_pts, 0)

        handle_path = self._build_handle_polygon(handle_pts, 34, 16)
        if handle_path.isEmpty():
            return

        # Drop shadow under handle (closest to camera in POV)
        shadow_path = QPainterPath(handle_path)
        shadow_path.translate(3, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawPath(shadow_path)

        # Base leather fill — rich brown grip
        base_grad = QLinearGradient(
            QPointF(grip.x() - nx * 20, grip.y() - ny * 20),
            QPointF(grip.x() + nx * 20, grip.y() + ny * 20),
        )
        base_grad.setColorAt(0, QColor(160, 98, 52))
        base_grad.setColorAt(0.45, QColor(110, 68, 34))
        base_grad.setColorAt(1, QColor(72, 42, 20))
        painter.setBrush(QBrush(base_grad))
        painter.setPen(QPen(QColor(45, 26, 12), 2.2))
        painter.drawPath(handle_path)

        # Leather wrap grooves — diagonal binding lines
        wrap_pen = QPen(QColor(58, 34, 16), 1.8)
        wrap_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(wrap_pen)
        for i in range(14):
            t = (i + 0.5) / 14
            idx = min(int(t * (len(handle_pts) - 1)), len(handle_pts) - 2)
            p = handle_pts[idx]
            _, _, wnx, wny = self._handle_tangent(handle_pts, idx)
            half_w = self._lerp(34, 16, t) * 0.42
            offset_along = (i % 3 - 1) * 2.5
            cx = p.x() + tx * offset_along
            cy = p.y() + ty * offset_along
            painter.drawLine(
                QPointF(cx - wnx * half_w, cy - wny * half_w),
                QPointF(cx + wnx * half_w, cy + wny * half_w),
            )

        # Cross-wrap spirals
        fine_pen = QPen(QColor(88, 52, 26, 200), 1.0)
        painter.setPen(fine_pen)
        for i in range(9):
            t = i / 8
            idx = min(int(t * (len(handle_pts) - 1)), len(handle_pts) - 1)
            p = handle_pts[idx]
            _, _, wnx, wny = self._handle_tangent(handle_pts, idx)
            half_w = self._lerp(34, 16, t) * 0.38
            angle_shift = i * 0.55
            c = math.cos(angle_shift)
            s = math.sin(angle_shift)
            painter.drawLine(
                QPointF(p.x() + (wnx * c + tx * s) * half_w, p.y() + (wny * c + ty * s) * half_w),
                QPointF(p.x() - (wnx * c + tx * s) * half_w, p.y() - (wny * c + ty * s) * half_w),
            )

        # Rough wear scratches
        scratch_pen = QPen(QColor(195, 140, 82, 100), 0.9)
        painter.setPen(scratch_pen)
        scratch_specs = [
            (0.15, -0.25, 0.35), (0.35, 0.18, 0.28), (0.55, -0.12, 0.22),
            (0.72, 0.22, 0.30), (0.88, -0.08, 0.18),
        ]
        for t, side, length in scratch_specs:
            idx = min(int(t * (len(handle_pts) - 1)), len(handle_pts) - 1)
            p = handle_pts[idx]
            _, _, wnx, wny = self._handle_tangent(handle_pts, idx)
            painter.drawLine(
                QPointF(p.x() + wnx * side * 8, p.y() + wny * side * 8),
                QPointF(p.x() + wnx * side * 8 + tx * length * 14, p.y() + wny * side * 8 + ty * length * 14),
            )

        # Edge highlight — worn leather catching light
        edge_pen = QPen(QColor(210, 155, 90, 130), 2.0)
        edge_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(edge_pen)
        highlight_path = QPainterPath()
        for i, p in enumerate(handle_pts):
            t = i / max(len(handle_pts) - 1, 1)
            half_w = self._lerp(34, 16, t) * 0.46
            pt = QPointF(p.x() + nx * half_w, p.y() + ny * half_w)
            if i == 0:
                highlight_path.moveTo(pt)
            else:
                highlight_path.lineTo(pt)
        painter.drawPath(highlight_path)

        # Metal ferrule where handle meets the thong
        jtx, jty, jnx, jny = self._handle_tangent(handle_pts, len(handle_pts) - 1)
        ferrule_center = junction
        ferrule_grad = QLinearGradient(
            QPointF(ferrule_center.x() - jnx * 10, ferrule_center.y() - jny * 10),
            QPointF(ferrule_center.x() + jnx * 10, ferrule_center.y() + jny * 10),
        )
        ferrule_grad.setColorAt(0, QColor(120, 82, 44))
        ferrule_grad.setColorAt(0.5, QColor(78, 48, 24))
        ferrule_grad.setColorAt(1, QColor(105, 68, 36))
        painter.setBrush(QBrush(ferrule_grad))
        painter.setPen(QPen(QColor(42, 24, 10), 1.5))
        painter.drawEllipse(
            QPointF(ferrule_center.x(), ferrule_center.y()),
            10.5, 7.5,
        )

        # Turk's head knot — rough braided bulge at the transition
        knot_center = QPointF(
            junction.x() - jtx * 6,
            junction.y() - jty * 6,
        )
        painter.setBrush(QBrush(QColor(82, 48, 22)))
        painter.setPen(QPen(QColor(58, 34, 16), 1.2))
        painter.drawEllipse(knot_center, 13, 10)
        braid_pen = QPen(QColor(130, 78, 38, 180), 1.1)
        painter.setPen(braid_pen)
        for i in range(6):
            angle = i * (math.pi / 3) + 0.3
            painter.drawArc(
                int(knot_center.x() - 11), int(knot_center.y() - 8),
                22, 16,
                int(math.degrees(angle) * 16),
                int(55 * 16),
            )

        # Pommel cap at the butt of the handle (POV — large in foreground)
        pommel = QRadialGradient(grip, 22)
        pommel.setColorAt(0, QColor(175, 108, 58))
        pommel.setColorAt(0.55, QColor(105, 62, 30))
        pommel.setColorAt(1, QColor(58, 32, 14))
        painter.setBrush(QBrush(pommel))
        painter.setPen(QPen(QColor(42, 24, 10), 2.0))
        painter.drawEllipse(grip, 19, 19)
        painter.setPen(QPen(QColor(200, 145, 85, 150), 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(grip, 13, 13)

    def _draw_whip_body(self, painter: QPainter, points: list[QPointF]):
        if len(points) < 2:
            return

        handle_len = max(5, int(len(points) * 0.19))
        self._draw_handle(painter, points)

        body_pts = points[handle_len - 1:]
        if len(body_pts) < 2:
            return

        body_path = QPainterPath()
        body_path.moveTo(body_pts[0])
        for p in body_pts[1:]:
            body_path.lineTo(p)

        # Soft shadow beneath the thong
        shadow = QPainterPath(body_path)
        shadow.translate(2.5, 3.5)
        shadow_pen = QPen(
            QColor(0, 0, 0, 45),
            8,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(shadow_pen)
        painter.drawPath(shadow)

        # Thong — tapered black leather from ferrule to cracker
        body_start = handle_len - 1
        for i in range(len(body_pts) - 1):
            global_t = (body_start + i) / (len(points) - 1)
            width = self._lerp(10.0, 0.8, global_t ** 1.35)
            shade = int(self._lerp(30, 0, global_t))
            color = QColor(shade, shade, shade, 255)
            pen = QPen(
                color,
                width,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(pen)
            painter.drawLine(body_pts[i], body_pts[i + 1])

        highlight_pen = QPen(QColor(80, 80, 80, 45), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(highlight_pen)
        painter.drawPath(body_path)

        # Thin cracker at tip
        tip = points[-1]
        painter.setBrush(QBrush(QColor(0, 0, 0)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(tip, 2.2, 2.2)

    def _draw_impact(self, painter: QPainter):
        if self._impact_flash < 0.03 and self._shockwave < 0.03:
            return

        cx, cy = self._impact_pos.x(), self._impact_pos.y()

        # Expanding shock ring — glass hit on the screen surface
        if self._shockwave > 0.03:
            radius = 14 + self._shockwave * 64
            alpha = int(150 * self._shockwave)
            ring_pen = QPen(QColor(255, 255, 255, alpha), 2.8)
            painter.setPen(ring_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), radius, radius * 0.72)
            inner_pen = QPen(QColor(255, 255, 255, int(80 * self._shockwave)), 1.2)
            painter.setPen(inner_pen)
            painter.drawEllipse(QPointF(cx, cy), radius * 0.45, radius * 0.32)

        # Sharp sparks at impact
        for x1, y1, x2, y2, strength in self._crack_sparks:
            fade = strength * self._impact_flash
            pen = QPen(QColor(240, 240, 240, int(220 * fade)), 1.6)
            painter.setPen(pen)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # Brief core flash
        if self._impact_flash > 0.05:
            core = QRadialGradient(QPointF(cx, cy), 22)
            core.setColorAt(0, QColor(255, 255, 255, int(170 * self._impact_flash)))
            core.setColorAt(0.35, QColor(200, 200, 200, int(70 * self._impact_flash)))
            core.setColorAt(1, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(core))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx, cy), 20, 12)

    def paintEvent(self, _event):
        if not self._active or not self._points:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._shake > 0.2:
            w, h = self.width(), self.height()
            cx, cy = w * self.IMPACT_NX, h * self.IMPACT_NY
            push = self._shake * 0.35
            scale = 1.0 + self._shake * 0.004
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.translate(-cx + push, -cy - push * 0.5)

        self._draw_whip_body(painter, self._points)
        self._draw_impact(painter)

        painter.end()


class ControlPanel(QMainWindow):
    """Small floating panel with the WHIP button."""

    def __init__(self, overlays: list[WhipOverlay]):
        super().__init__()
        self._overlays = overlays
        self._whipping = False
        self._sound = WhipSound()

        self.setWindowTitle("Whip")
        self.setFixedSize(220, 130)
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        )

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)

        self._button = QPushButton("CRACK WHIP")
        self._button.setFont(QFont("Sans Serif", 14, QFont.Weight.Bold))
        self._button.setMinimumHeight(56)
        self._button.setStyleSheet(
            """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #8B4513, stop:1 #5C2E0A);
                color: #FFE4B5;
                border: 2px solid #3E1F05;
                border-radius: 10px;
                padding: 8px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #A0522D, stop:1 #6B3410);
            }
            QPushButton:pressed {
                background: #3E1F05;
            }
            QPushButton:disabled {
                background: #666;
                color: #aaa;
            }
            """
        )
        self._button.clicked.connect(self._on_whip)
        layout.addWidget(self._button)

        hint = QLabel("Move via window title bar")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(hint)

        self.setStyleSheet("QMainWindow { background: #2b2b2b; }")

        # Place on primary screen
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24, geo.top() + 24)

    def _on_whip(self):
        if self._whipping:
            return
        self._whipping = True
        self._button.setEnabled(False)
        self._button.setText("WHIPPING...")
        QTimer.singleShot(SOUND_DELAY_MS, self._sound.play)

        pending = sum(1 for overlay in self._overlays if overlay._is_primary)

        def on_one_finished():
            nonlocal pending
            pending -= 1
            if pending <= 0:
                self._whipping = False
                self._button.setEnabled(True)
                self._button.setText("CRACK WHIP")

        for overlay in self._overlays:
            if overlay._is_primary:
                overlay.finished.connect(on_one_finished, Qt.ConnectionType.SingleShotConnection)
            overlay.whip()

    def closeEvent(self, event: QCloseEvent):
        for overlay in self._overlays:
            overlay._timer.stop()
            overlay.hide()
        QApplication.instance().quit()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Whip")
    app.setQuitOnLastWindowClosed(True)

    overlays = []
    primary = app.primaryScreen()
    for screen in app.screens():
        overlay = WhipOverlay(
            screen.geometry(),
            is_primary=(screen is primary),
        )
        overlays.append(overlay)

    panel = ControlPanel(overlays)
    panel.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
    panel.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

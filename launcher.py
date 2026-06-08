#!/usr/bin/env python3
"""Minimal vertical navbar launcher — toggle icons to repeat effects."""

import sys
from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QColor, QFont, QPainter, QShowEvent
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from actions.effect_common import apply_impact_from_click

from actions.bat import SOUND_DELAY_MS as BAT_SOUND_DELAY
from actions.bat import BatOverlay, BatSound
from actions.egg import SOUND_DELAY_MS as EGG_SOUND_DELAY
from actions.egg import EggOverlay, EggSound
from actions.firegun import SOUND_DELAY_MS as FIRE_SOUND_DELAY
from actions.firegun import FiregunOverlay, FireSound
from actions.grenade import SOUND_DELAY_MS as GRENADE_SOUND_DELAY
from actions.grenade import GrenadeOverlay, GrenadeSound
from actions.rocket import SOUND_DELAY_MS as ROCKET_SOUND_DELAY
from actions.rocket import RocketOverlay, RocketSound
from actions.snowball import SOUND_DELAY_MS as SNOWBALL_SOUND_DELAY
from actions.snowball import SnowballOverlay, SnowballSound
from actions.taser import SOUND_DELAY_MS as TASER_SOUND_DELAY
from actions.taser import TaserOverlay, TaserSound
from actions.tomato import SOUND_DELAY_MS as TOMATO_SOUND_DELAY
from actions.tomato import TomatoOverlay, TomatoSound
from actions.whip import SOUND_DELAY_MS as WHIP_SOUND_DELAY
from actions.whip import WhipOverlay, WhipSound

ICON_SIZE = 34
BAR_WIDTH = 42
REPEAT_GAP_MS = 60


class TargetPicker(QWidget):
    """Fullscreen overlay — user clicks once to choose where hits land."""

    target_chosen = pyqtSignal(object)

    def __init__(self, screen_geometry):
        super().__init__()
        self.setGeometry(screen_geometry)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))
        painter.setPen(QColor(255, 255, 255, 220))
        painter.setFont(QFont("Sans Serif", 15, QFont.Weight.Bold))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter,
            "Click where you want\nto hit the AI",
        )
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.target_chosen.emit(event.globalPosition().toPoint())
            event.accept()


@dataclass
class Weapon:
    icon: str
    tip: str
    overlays: list
    action: Callable
    sound_play: Callable
    sound_delay_ms: int


class DragHandle(QLabel):
    """Drag grip — uses system move so it works on Wayland and X11."""

    def __init__(self, window: QMainWindow):
        super().__init__("⋮⋮")
        self._window = window
        self._manual_origin = None
        self.setObjectName("dragHandle")
        self.setFixedSize(BAR_WIDTH - 8, 20)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip("Drag to move")

    def _window_handle(self):
        return self._window.windowHandle()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)

        handle = self._window_handle()
        if handle is not None:
            handle.startSystemMove()
        else:
            self._manual_origin = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
        event.accept()

    def mouseMoveEvent(self, event):
        if self._manual_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._manual_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._manual_origin = None
        super().mouseReleaseEvent(event)


class Navbar(QMainWindow):
    def __init__(self, weapons: list[Weapon]):
        super().__init__()
        self._weapons = weapons
        self._toggles: list[QPushButton] = []
        self._repeat_on = [False] * len(weapons)
        self._busy = False
        self._active_index: int | None = None
        self._cycle_id = 0

        self.setWindowTitle("Tools")
        header_h = 22
        drag_h = 20
        self.setFixedWidth(BAR_WIDTH)
        self.setFixedHeight(len(weapons) * (ICON_SIZE + 2) + header_h + drag_h + 16)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._on_application_state_changed)

        root = QWidget()
        root.setObjectName("navbar")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(4, 4, 4, 6)
        layout.setSpacing(2)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(ICON_SIZE, header_h)
        close_btn.setToolTip("Close")
        close_btn.setFont(QFont("Sans Serif", 14))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setObjectName("closeBtn")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(DragHandle(self), alignment=Qt.AlignmentFlag.AlignCenter)

        for i, weapon in enumerate(weapons):
            btn = QPushButton(weapon.icon)
            btn.setCheckable(True)
            btn.setFixedSize(ICON_SIZE, ICON_SIZE)
            btn.setToolTip(weapon.tip)
            btn.setFont(QFont("Sans Serif", 15))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.toggled.connect(lambda on, idx=i: self._on_toggle(idx, on))
            layout.addWidget(btn)
            self._toggles.append(btn)

        self.setCentralWidget(root)
        self.setStyleSheet("""
            #navbar {
                background: rgba(18, 18, 20, 155);
                border-radius: 10px;
                border: 1px solid rgba(255, 255, 255, 25);
            }
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 0;
                color: rgba(255, 255, 255, 190);
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 18);
            }
            QPushButton:checked {
                background: rgba(255, 255, 255, 28);
                border-left: 2px solid rgba(255, 255, 255, 180);
            }
            QPushButton:disabled {
                color: rgba(255, 255, 255, 80);
            }
            #closeBtn {
                color: rgba(255, 255, 255, 140);
                font-size: 16px;
            }
            #closeBtn:hover {
                background: rgba(220, 60, 60, 140);
                color: white;
                border-radius: 8px;
            }
            #dragHandle {
                background: rgba(255, 255, 255, 10);
                color: rgba(255, 255, 255, 120);
                font-size: 11px;
                border-radius: 6px;
            }
            #dragHandle:hover {
                background: rgba(255, 255, 255, 22);
                color: rgba(255, 255, 255, 180);
            }
        """)

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            y = geo.top() + (geo.height() - self.height()) // 2
            self.move(geo.right() - self.width() - 6, y)

    def showEvent(self, event: QShowEvent):
        super().showEvent(event)
        QTimer.singleShot(0, self._bring_to_front)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange:
            if self.windowState() & Qt.WindowState.WindowMinimized:
                QTimer.singleShot(0, self._restore_from_minimized)
            elif self.isVisible():
                QTimer.singleShot(0, self._bring_to_front)
        super().changeEvent(event)

    def _on_application_state_changed(self, state: Qt.ApplicationState):
        if state == Qt.ApplicationState.ApplicationActive:
            QTimer.singleShot(0, self._bring_to_front)

    def _restore_from_minimized(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self._bring_to_front()

    def _bring_to_front(self):
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()

    def _stop_active(self):
        """Stop the current weapon cycle so another can take over."""
        self._cycle_id += 1

        if self._active_index is not None:
            weapon = self._weapons[self._active_index]
            for overlay in weapon.overlays:
                overlay._timer.stop()
                overlay._active = False
                overlay.hide()

        self._busy = False
        self._active_index = None
        for btn in self._toggles:
            btn.setEnabled(True)

    def _on_toggle(self, index: int, on: bool):
        if on:
            for j, btn in enumerate(self._toggles):
                if j != index and btn.isChecked():
                    btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(False)
                    self._repeat_on[j] = False
            self._repeat_on[index] = True
            self._stop_active()
            self._fire(index)
        else:
            self._repeat_on[index] = False
            if self._active_index == index:
                self._stop_active()

    def _fire(self, index: int):
        if not self._repeat_on[index]:
            return

        self._busy = True
        self._active_index = index
        cycle = self._cycle_id
        weapon = self._weapons[index]

        for j, btn in enumerate(self._toggles):
            btn.setEnabled(j == index or not self._repeat_on[j])

        def maybe_play_sound():
            if cycle != self._cycle_id or not self._repeat_on[index]:
                return
            weapon.sound_play()

        QTimer.singleShot(weapon.sound_delay_ms, maybe_play_sound)

        pending = sum(1 for o in weapon.overlays if o._is_primary)

        def on_done():
            nonlocal pending
            if cycle != self._cycle_id:
                return
            pending -= 1
            if pending <= 0:
                self._busy = False
                self._active_index = None
                for btn in self._toggles:
                    btn.setEnabled(True)
                if self._repeat_on[index] and cycle == self._cycle_id:
                    QTimer.singleShot(REPEAT_GAP_MS, lambda i=index, c=cycle: self._fire_again(i, c))

        for overlay in weapon.overlays:
            if overlay._is_primary:
                overlay.finished.connect(on_done, Qt.ConnectionType.SingleShotConnection)
            weapon.action(overlay)

    def _fire_again(self, index: int, cycle: int):
        if cycle == self._cycle_id and self._repeat_on[index]:
            self._fire(index)

    def closeEvent(self, event: QCloseEvent):
        seen = set()
        for weapon in self._weapons:
            for overlay in weapon.overlays:
                oid = id(overlay)
                if oid in seen:
                    continue
                seen.add(oid)
                overlay._timer.stop()
                overlay.hide()
        QApplication.instance().quit()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Desktop Tools")
    app.setQuitOnLastWindowClosed(True)

    primary = app.primaryScreen()
    whip_o, taser_o, bat_o, fire_o = [], [], [], []
    snow_o, tom_o, egg_o = [], [], []
    rocket_o, gren_o = [], []

    for screen in app.screens():
        geo = screen.geometry()
        p = screen is primary
        whip_o.append(WhipOverlay(geo, is_primary=p))
        taser_o.append(TaserOverlay(geo, is_primary=p))
        bat_o.append(BatOverlay(geo, is_primary=p))
        fire_o.append(FiregunOverlay(geo, is_primary=p))
        snow_o.append(SnowballOverlay(geo, is_primary=p))
        tom_o.append(TomatoOverlay(geo, is_primary=p))
        egg_o.append(EggOverlay(geo, is_primary=p))
        rocket_o.append(RocketOverlay(geo, is_primary=p))
        gren_o.append(GrenadeOverlay(geo, is_primary=p))

    whip_s, taser_s, bat_s, fire_s = WhipSound(), TaserSound(), BatSound(), FireSound()
    snow_s = SnowballSound()
    tom_s = TomatoSound()
    egg_s = EggSound()
    rocket_s = RocketSound()
    gren_s = GrenadeSound()

    weapons = [
        Weapon("🪢", "Whip", whip_o, lambda o: o.whip(), whip_s.play, WHIP_SOUND_DELAY),
        Weapon("⚡", "Taser", taser_o, lambda o: o.tase(), taser_s.play, TASER_SOUND_DELAY),
        Weapon("⚾", "Bat", bat_o, lambda o: o.swing(), bat_s.play, BAT_SOUND_DELAY),
        Weapon("🔥", "Flamethrower", fire_o, lambda o: o.blast(), fire_s.play, FIRE_SOUND_DELAY),
        Weapon("❄", "Snowball", snow_o, lambda o: o.throw(), snow_s.play, SNOWBALL_SOUND_DELAY),
        Weapon("🍅", "Tomato", tom_o, lambda o: o.throw(), tom_s.play, TOMATO_SOUND_DELAY),
        Weapon("🥚", "Egg", egg_o, lambda o: o.throw(), egg_s.play, EGG_SOUND_DELAY),
        Weapon("🚀", "Rocket", rocket_o, lambda o: o.fire(), rocket_s.play, ROCKET_SOUND_DELAY),
        Weapon("💣", "Grenade", gren_o, lambda o: o.throw(), gren_s.play, GRENADE_SOUND_DELAY),
    ]

    panel = Navbar(weapons)
    panel.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
    panel.hide()

    all_overlays = (
        whip_o + taser_o + bat_o + fire_o + snow_o + tom_o + egg_o + rocket_o + gren_o
    )
    pickers: list[TargetPicker] = []

    def on_target_chosen(global_point):
        apply_impact_from_click(all_overlays, global_point)
        for picker in pickers:
            picker.hide()
            picker.deleteLater()
        pickers.clear()
        panel.show()
        panel._bring_to_front()

    for screen in app.screens():
        picker = TargetPicker(screen.geometry())
        picker.target_chosen.connect(on_target_chosen)
        pickers.append(picker)
        picker.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

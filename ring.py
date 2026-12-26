"""The radial menu window. Hold the button, flick, release; a quick tap keeps it open."""
import math
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from styles import STYLES

TAP_SECONDS = 0.25
MARGIN = 28          # room around the ring for its shadow
OPEN_S, CLOSE_S = 0.13, 0.08

THEMES = {
    "dark": dict(disc=QColor(24, 24, 27, 242), line=QColor(255, 255, 255, 26),
                 icon=QColor(236, 236, 240), mark=QColor(255, 255, 255), on_mark=QColor(20, 20, 22),
                 text=QColor(255, 255, 255), dot=QColor(255, 255, 255, 80), shadow=90),
    "light": dict(disc=QColor(253, 253, 254, 246), line=QColor(0, 0, 0, 22),
                  icon=QColor(40, 40, 44), mark=QColor(24, 24, 27), on_mark=QColor(255, 255, 255),
                  text=QColor(24, 24, 27), dot=QColor(0, 0, 0, 70), shadow=55),
}


class Ring(QWidget):
    def __init__(self, hooks, run):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.hooks = hooks
        self.run = run          # called with the chosen item
        self.items = []         # dicts with id, label and icon (a Segoe Fluent Icons glyph)
        self.theme_name = "auto"
        self.r = 112
        self.set_style("disco")
        self.dead = self.r * 0.34      # center zone that cancels
        self.setFixedSize(2 * (self.r + MARGIN), 2 * (self.r + MARGIN))

        self.origin = QPointF()
        self.sel = None
        self.sticky = self.closing = False
        self.pending = None
        self.opened_at = self.last_tick = 0.0
        self.show_t = 0.0       # 0 hidden .. 1 fully open
        self.mark_t = 0.0       # marker opacity
        self.mark_angle = 0.0   # degrees, clockwise from 12 o'clock
        self.hot = [0.0] * len(self.items)   # how selected each item looks, 0..1
        self.timer = QTimer(self, interval=8, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        hooks.event.connect(self.on_event)

    def set_style(self, name):
        self.style_name = name if name in STYLES else "disco"

    # --- behaviour -------------------------------------------------------
    @property
    def is_open(self):
        return self.hooks.ring_open

    def on_event(self, ev):
        if ev == "down":
            self.finish(run=True) if self.is_open else self.open()
        elif not self.is_open:
            return
        elif ev == "up":
            self.sel = self.pick()
            quick = time.perf_counter() - self.opened_at < TAP_SECONDS
            if quick and self.sel is None:
                self.sticky = True
            elif not self.sticky:
                self.finish(run=True)
        elif ev == "click":
            self.sel = self.pick()
            self.finish(run=True)
        elif ev == "cancel":
            self.finish(run=False)

    def open(self):
        self.flush()
        pos = QCursor.pos()
        area = (QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()).geometry()
        pad = self.r + MARGIN - 8
        x = min(max(pos.x(), area.left() + pad), area.right() - pad)
        y = min(max(pos.y(), area.top() + pad), area.bottom() - pad)
        if (x, y) != (pos.x(), pos.y()):
            QCursor.setPos(x, y)   # near an edge: keep the cursor in the center of the ring
        self.origin = QPointF(x, y)
        self.move(x - self.width() // 2, y - self.height() // 2)
        self.sel, self.sticky, self.closing = None, False, False
        self.show_t = self.mark_t = 0.0
        self.hot = [0.0] * len(self.items)
        self.opened_at = self.last_tick = time.perf_counter()
        self.hooks.ring_open = True
        self.show()
        self.timer.start()

    def finish(self, run):
        self.hooks.ring_open = False
        self.pending = self.items[self.sel] if run and self.sel is not None else None
        self.closing = True

    def flush(self):
        """Hide first, then act, so the ring never shows up in a screenshot action."""
        self.timer.stop()
        self.hide()
        item, self.pending = self.pending, None
        if item:
            self.run(item)

    def pick(self):
        d = QPointF(QCursor.pos()) - self.origin
        if math.hypot(d.x(), d.y()) < self.dead:
            return None
        step = 360 / len(self.items)
        angle = math.degrees(math.atan2(d.x(), -d.y()))
        return int(((angle + step / 2) % 360) // step)

    def tick(self):
        now = time.perf_counter()
        dt, self.last_tick = min(now - self.last_tick, 0.05), now
        if self.closing:
            self.show_t -= dt / CLOSE_S
            if self.show_t <= 0:
                self.show_t = 0.0
                self.flush()
                return
        else:
            self.show_t = min(1.0, self.show_t + dt / OPEN_S)
            self.sel = self.pick()
        ease = 1 - math.exp(-dt * 26)
        if self.sel is not None:
            target = self.sel * 360 / len(self.items)
            if self.mark_t < 0.05:
                self.mark_angle = target   # appear in place instead of sliding in
            delta = (target - self.mark_angle + 180) % 360 - 180
            self.mark_angle += delta * ease
        self.mark_t += ((self.sel is not None) - self.mark_t) * ease
        self.hot = [h + ((i == self.sel) - h) * ease for i, h in enumerate(self.hot)]
        self.update()

    # --- drawing ---------------------------------------------------------
    def theme(self):
        name = self.theme_name
        if name not in THEMES:
            light = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
            name = "light" if light else "dark"
        return THEMES[name]

    def glyph(self, item):
        return item["icon"]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        shown = 1 - (1 - self.show_t) ** 3
        p.setOpacity(shown)
        p.translate(self.width() / 2, self.height() / 2)
        scale = (0.92 + 0.08 * shown) * self.r / 112
        p.scale(scale, scale)
        STYLES[self.style_name][1](p, self)

"""Moves the devices to another computer when the cursor reaches a chosen part of the monitor's
border. All coordinates are physical pixels of the Windows desktop.

Only the outer border counts: where another monitor touches, the cursor simply crosses over.
The cursor is read, never moved.
"""
import ctypes
import math
import time
from collections import namedtuple
from ctypes import wintypes

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

user32 = ctypes.windll.user32
SIDES = ("left", "right", "top", "bottom")
CORNERS = {"tl": ("left", "top"), "tr": ("right", "top"), "bl": ("left", "bottom"), "br": ("right", "bottom")}
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
INWARD = {"left": (1, 0), "right": (-1, 0), "top": (0, 1), "bottom": (0, -1)}
TOUCHING = 2           # monitors this close count as side by side
TICK_MS, IDLE_MS = 15, 500
HINT_SECONDS = 2.5     # the reminder of the shortcut goes away if the cursor just rests there
MOUSE_BUTTONS = (0x01, 0x02, 0x04)
KEYS = {"Ctrl": (0x11,), "Alt": (0x12,), "Shift": (0x10,), "Win": (0x5B, 0x5C), "Espaço": (0x20,)}
KEYS.update({c: (ord(c),) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"})
KEYS.update({f"F{i}": (0x6F + i,) for i in range(1, 13)})

DEFAULTS = dict(on=False, mode="visible", wait_on=True, wait=300, key="Ctrl + Alt", key_light=True, kind="sides",
                sides={}, corners={}, corner_size=40, spots=[])

Monitor = namedtuple("Monitor", "id x y w h primary")
Hit = namedtuple("Hit", "zone pc monitor point inward radius")


# --- geometry -----------------------------------------------------------------
def edge(m, side):
    """(fixed coordinate, start, end) of one side; the end is exclusive."""
    if side in ("left", "right"):
        return (m.x if side == "left" else m.x + m.w), m.y, m.y + m.h
    return (m.y if side == "top" else m.y + m.h), m.x, m.x + m.w


def outer(m, side, monitors):
    """The parts of a side with no other monitor against it, as [start, end) pairs."""
    at, lo, hi = edge(m, side)
    free = [(lo, hi)]
    for other in monitors:
        if other == m:
            continue
        there, a, b = edge(other, OPPOSITE[side])
        if abs(there - at) <= TOUCHING:
            free = [part for s, e in free for part in ((s, min(e, a)), (max(s, b), e)) if part[1] > part[0]]
    return free


def corner_free(m, corner, monitors):
    """A corner is only a dead end if both of its sides are free right there."""
    side, cap = CORNERS[corner]
    y = m.y if cap == "top" else m.y + m.h - 1
    x = m.x if side == "left" else m.x + m.w - 1
    return (any(s <= y < e for s, e in outer(m, side, monitors))
            and any(s <= x < e for s, e in outer(m, cap, monitors)))


def spot_center(spot, monitors):
    """(monitor, x, y) of a semicircle's center, or None if it is not on the outer border now."""
    m = next((m for m in monitors if m.id == spot["mon"]), None)
    if not m or spot["side"] not in SIDES:
        return None
    at, lo, hi = edge(m, spot["side"])
    along = min(hi - 1, max(lo, round(lo + spot["pos"] * (hi - lo))))
    if not any(s <= along < e for s, e in outer(m, spot["side"], monitors)):
        return None
    return (m, at, along) if spot["side"] in ("left", "right") else (m, along, at)


def find(x, y, cfg, monitors):
    """The configured area under the cursor, or None."""
    m = next((m for m in monitors if m.x <= x < m.x + m.w and m.y <= y < m.y + m.h), None)
    if not m:
        return None
    at = {"left": x <= m.x, "right": x >= m.x + m.w - 1, "top": y <= m.y, "bottom": y >= m.y + m.h - 1}
    if cfg["kind"] == "sides":
        for side in SIDES:
            pc, along = cfg["sides"].get(side), y if side in ("left", "right") else x
            if pc and at[side] and any(s <= along < e for s, e in outer(m, side, monitors)):
                return Hit(side, pc, m, (x, y), INWARD[side], 0)
    elif cfg["kind"] == "corners":
        for name, (side, cap) in CORNERS.items():
            pc = cfg["corners"].get(name)
            cx = m.x if side == "left" else m.x + m.w
            cy = m.y if cap == "top" else m.y + m.h
            if (pc and (at[side] or at[cap]) and max(abs(x - cx), abs(y - cy)) <= cfg["corner_size"]
                    and corner_free(m, name, monitors)):
                return Hit(name, pc, m, (cx, cy), (INWARD[side][0], INWARD[cap][1]), cfg["corner_size"])
    else:
        for i, spot in enumerate(cfg["spots"]):
            center = spot_center(spot, monitors)
            if (spot.get("pc") and center and center[0] == m
                    and math.hypot(x - center[1], y - center[2]) <= spot["r"]):
                return Hit(f"spot{i}", spot["pc"], m, center[1:], INWARD[spot["side"]], spot["r"])
    return None


def describe(monitors):
    """What the window needs to draw the map."""
    return [dict(m._asdict(), outer={s: outer(m, s, monitors) for s in SIDES},
                 corners={c: corner_free(m, c, monitors) for c in CORNERS}) for m in monitors]


# --- Windows ----------------------------------------------------------------------
class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32)]


def read_monitors():
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def visit(handle, _dc, _rect, _data):
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if user32.GetMonitorInfoW(wintypes.HMONITOR(handle), ctypes.byref(info)):
            r = info.monitor
            found.append(Monitor(info.device, r.left, r.top, r.right - r.left, r.bottom - r.top, bool(info.flags & 1)))
        return 1

    user32.EnumDisplayMonitors(None, None, visit, 0)
    return sorted(found, key=lambda m: (m.x, m.y))


def read_cursor():
    p = wintypes.POINT()
    return (p.x, p.y) if user32.GetCursorPos(ctypes.byref(p)) else None


def is_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def full_screen():
    """A game, video or presentation covers the screen."""
    state = ctypes.c_int()
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)


# --- the watcher --------------------------------------------------------------------
class EdgeWatch(QObject):
    # replaced by the tests
    cursor = staticmethod(read_cursor)
    down = staticmethod(is_down)
    full = staticmethod(full_screen)
    clock = staticmethod(time.monotonic)
    read_monitors = staticmethod(read_monitors)

    def __init__(self, core):
        super().__init__()
        self.core = core
        self.monitors = self.read_monitors()
        self.glow = Glow()
        self.armed = False      # the cursor must be elsewhere once before an area can fire
        self.since = None       # when the cursor entered the area
        self.zone = None
        self.hint = None        # (area, when its reminder appeared)
        self.timer = QTimer(self, interval=TICK_MS)
        self.timer.timeout.connect(self.tick)

    def start(self):
        app = QGuiApplication.instance()
        app.screenAdded.connect(self.screens_changed)
        app.screenRemoved.connect(self.screens_changed)
        app.primaryScreenChanged.connect(self.screens_changed)
        for s in app.screens():
            s.geometryChanged.connect(self.screens_changed)
        self.timer.start()

    def screens_changed(self, screen=None):
        if hasattr(screen, "geometryChanged"):
            screen.geometryChanged.connect(self.screens_changed, Qt.UniqueConnection)
        QTimer.singleShot(500, self.reload)     # Windows settles the layout a moment later

    def reload(self):
        now = self.read_monitors()
        if now != self.monitors:
            self.monitors = now
            self.core.changed.emit()

    def keys_held(self, combo):
        names = [n for n in combo.split(" + ") if n]
        return bool(names) and all(n in KEYS and any(self.down(vk) for vk in KEYS[n]) for n in names)

    def leave(self):
        if self.since is not None or self.hint:
            self.since = self.zone = self.hint = None
            self.glow.cancel()

    def blocked(self, host):
        return (host is None or not self.core.can_go(host) or self.core.hooks.ring_open
                or any(self.down(b) for b in MOUSE_BUTTONS) or self.full())

    def remind(self, hit, cfg):
        """In the area without the shortcut: say which keys to hold, and where it goes."""
        host = self.core.host_of(hit.pc)
        if not cfg["key_light"] or self.blocked(host):
            self.leave()
            return
        now = self.clock()
        if not self.hint or self.hint[0] != hit.zone:
            self.hint = (hit.zone, now)
        shown = now - self.hint[1]
        if shown < HINT_SECONDS:
            self.glow.show_at(hit, f"{cfg['key']}: {self.core.pc_label(host) or f'PC {host + 1}'}", min(.35, shown * 2))
        else:
            self.glow.cancel()

    def tick(self):
        cfg = self.core.s["edge"]
        active = cfg["on"] and self.core.s["on"]
        if self.timer.interval() != (TICK_MS if active else IDLE_MS):
            self.timer.setInterval(TICK_MS if active else IDLE_MS)
        if not active:
            self.leave()
            self.armed = False
            return
        at = self.cursor()
        hit = find(*at, cfg, self.monitors) if at else None
        if hit and cfg["mode"] == "key" and not self.keys_held(cfg["key"]):
            self.armed = True
            self.since = self.zone = None
            self.remind(hit, cfg)
            return
        if not hit:
            self.armed = True
            self.leave()
            return
        if not self.armed:
            return
        host = self.core.host_of(hit.pc)
        if self.blocked(host):
            self.leave()
            return
        now = self.clock()
        if self.zone != hit.zone:
            self.zone, self.since = hit.zone, now
        wait = cfg["wait"] / 1000 if cfg["wait_on"] and cfg["mode"] != "key" else 0
        done = now - self.since >= wait
        if cfg["mode"] == "visible" or cfg["mode"] == "key" and cfg["key_light"]:
            self.glow.show_at(hit, self.core.pc_label(host) or f"PC {host + 1}",
                              1.0 if done else (now - self.since) / wait)
        if done:
            self.armed = False
            self.since = self.zone = self.hint = None
            self.glow.finish()
            self.core.go_by_edge(host)


class Glow(QWidget):
    """A light that grows on the border, with the name of the computer."""
    REACH = 260       # logical pixels around the point

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(2 * self.REACH, 2 * self.REACH)
        self.t, self.text, self.inward, self.radius = 0.0, "", (1, 0), 0
        self.room = QRectF()
        self.opacity = 0.0
        self.fade = QTimer(self, interval=15)
        self.fade.timeout.connect(self.fade_step)
        self.hold = 0

    def show_at(self, hit, text, t):
        m = hit.monitor
        screen = next((s for s in QGuiApplication.screens()
                       if (s.geometry().x(), s.geometry().y()) == (m.x, m.y)), None) or QGuiApplication.primaryScreen()
        g, ratio = screen.geometry(), screen.devicePixelRatio()
        x, y = g.x() + (hit.point[0] - m.x) / ratio, g.y() + (hit.point[1] - m.y) / ratio
        left, top = round(x) - self.REACH, round(y) - self.REACH
        self.room = QRectF(g).translated(-left, -top)       # the monitor, in this widget's space
        self.t, self.text, self.inward, self.radius = t, text, hit.inward, hit.radius / ratio
        self.fade.stop()
        self.opacity = 1.0
        self.move(left, top)
        self.show()
        self.update()

    def finish(self):
        """Stay a moment after the switch, then fade."""
        if self.isVisible():
            self.t, self.hold = 1.0, 40
            self.fade.start()

    def cancel(self):
        if self.isVisible() and not self.fade.isActive():
            self.hold = 0
            self.fade.start()

    def fade_step(self):
        if self.hold:
            self.hold -= 1
            return
        self.opacity -= 0.1
        if self.opacity <= 0:
            self.fade.stop()
            self.hide()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setClipRect(self.room)
        p.setOpacity(max(0.0, self.opacity))
        c = QPointF(self.REACH, self.REACH)
        grown = 1 - (1 - self.t) ** 2
        r = max(34, min(110, self.radius)) * (0.55 + 0.45 * grown)
        g = QRadialGradient(c, r * 1.5)
        g.setColorAt(0, QColor(165, 139, 255, 235))
        g.setColorAt(0.55, QColor(165, 139, 255, 120))
        g.setColorAt(1, QColor(165, 139, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r * 1.5, r * 1.5)
        p.setBrush(QColor(165, 139, 255))
        p.drawEllipse(c, r * 0.62 * grown, r * 0.62 * grown)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 230), 2.5))
        p.drawEllipse(c, r * 0.62, r * 0.62)

        font = QFont("Segoe UI Variable Text")
        font.setPixelSize(15)
        font.setWeight(QFont.DemiBold)
        fm = QFontMetricsF(font)
        area = QRectF(self.rect()).intersected(self.room).adjusted(6, 6, -6, -6)
        text = fm.elidedText(self.text, Qt.ElideRight, max(40, min(230, area.width() - 34)))
        w, h = fm.horizontalAdvance(text) + 32, 38
        dx, dy = self.inward
        gap = r * (0.8 if dx and dy else 1.0) + 8
        box = QRectF(c.x() + dx * (gap + w / 2) - w / 2, c.y() + dy * (gap + h / 2) - h / 2, w, h)
        box.moveLeft(max(area.left(), min(area.right() - w, box.left())))
        box.moveTop(max(area.top(), min(area.bottom() - h, box.top())))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(24, 24, 27, 242))
        p.drawRoundedRect(box, h / 2, h / 2)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255))
        p.drawText(box, Qt.AlignCenter, text)

"""The main window: our own title bar over a real Windows frame, so dragging, resizing, snapping,
the Windows 11 layout menu, shadow and round corners all keep working."""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

BACK = QColor("#0e0d12")
# button colors under the mouse, from the ring's palette
HOVER = {"min": QColor("#6b9dff"), "max": QColor("#ffb627"), "close": QColor("#ff6b5e")}
ICON, ICON_IDLE, INK = QColor("#f5f3fa"), QColor("#8d899c"), QColor("#17161c")
BAR = 40          # title bar height
GRIP = 6          # how close to the border the resize handles reach

WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK = 0x00A0, 0x00A1, 0x00A2, 0x00A3
WM_MOUSEMOVE, WM_NCMOUSELEAVE = 0x0200, 0x02A2
WM_SYSCOMMAND, SC_MINIMIZE, SC_MAXIMIZE, SC_RESTORE = 0x0112, 0xF020, 0xF030, 0xF120
HTCLIENT, HTCAPTION, HTMAXBUTTON = 1, 2, 9
RESIZE = {(-1, -1): 13, (0, -1): 12, (1, -1): 14, (-1, 0): 10, (1, 0): 11, (-1, 1): 16, (0, 1): 15, (1, 1): 17}
GWL_STYLE = -16
SW_HIDE, SW_SHOW, SW_RESTORE = 0, 5, 9
WS_THICKFRAME = 0x00040000
FRAME_STYLE = 0x00C00000 | 0x00040000 | 0x00080000 | 0x00020000 | 0x00010000   # caption, frame, menu, min, max
SWP_FRAMECHANGED = 0x0020 | 0x0001 | 0x0002 | 0x0004 | 0x0010
user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi


class Button(QAbstractButton):
    def __init__(self, kind, tip, parent):
        super().__init__(parent)
        self.kind, self.forced = kind, None     # forced: hover state set by Windows messages
        self.setAccessibleName(tip)
        self.setFixedSize(QSize(38, 30))
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover = self.underMouse() if self.forced is None else self.forced > 0
        press = self.isDown() or self.forced == 2
        closing = self.kind == "close"
        if hover:
            p.setPen(Qt.NoPen)
            p.setBrush(HOVER[self.kind].darker(112) if press else HOVER[self.kind])
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        color = INK if hover else ICON if self.window().isActiveWindow() else ICON_IDLE
        p.setPen(QPen(color, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        c, r = QPointF(self.width() / 2, self.height() / 2), 5
        if self.kind == "min":
            p.drawLine(c + QPointF(-r, 0), c + QPointF(r, 0))
        elif closing:
            p.drawLine(c + QPointF(-r + .5, -r + .5), c + QPointF(r - .5, r - .5))
            p.drawLine(c + QPointF(r - .5, -r + .5), c + QPointF(-r + .5, r - .5))
        elif self.window().isMaximized():
            p.drawRoundedRect(QRectF(c.x() - r, c.y() - r + 2.5, 7.5, 7.5), 2, 2)
            back = QPainterPath(c + QPointF(-1.5, -r))
            back.lineTo(c + QPointF(r - 2, -r))
            back.quadTo(c + QPointF(r, -r), c + QPointF(r, -r + 2))
            back.lineTo(c + QPointF(r, 1.5))
            p.drawPath(back)
        else:
            p.drawRoundedRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 2.6, 2.6)


class Window(QWidget):
    def __init__(self, view):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.view = view
        self.framed = False
        self.setMinimumSize(420, 560)
        self.bar = QWidget(self)
        self.bar.setFixedHeight(BAR)
        self.minimize = Button("min", "Minimizar", self.bar)
        self.maximize = Button("max", "Maximizar", self.bar)
        self.shut = Button("close", "Fechar", self.bar)
        self.minimize.clicked.connect(lambda: self.command(SC_MINIMIZE))
        self.maximize.clicked.connect(self.toggle)
        self.shut.clicked.connect(self.close)
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(8, 6, 8, 0)
        row.setSpacing(4)
        row.addStretch(1)
        for b in (self.minimize, self.maximize, self.shut):
            row.addWidget(b, 0, Qt.AlignTop)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.bar)
        column.addWidget(view, 1)

    def toggle(self):
        self.command(SC_RESTORE if self.isMaximized() else SC_MAXIMIZE)

    def command(self, code):
        """Ask Windows itself, which remembers the size to come back to and animates."""
        user32.PostMessageW(wintypes.HWND(int(self.winId())), WM_SYSCOMMAND, code, 0)

    def bring(self):
        """Show in front, keeping it maximized if it was."""
        self.show()
        hwnd = wintypes.HWND(int(self.winId()))
        user32.ShowWindow(hwnd, SW_RESTORE if user32.IsIconic(hwnd) else SW_SHOW)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        """Closing only hides, and through Windows: Qt's own hide() drops our frame and the
        size to restore to, so a maximized window would come back misplaced."""
        e.ignore()
        user32.ShowWindow(wintypes.HWND(int(self.winId())), SW_HIDE)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), BACK)

    def changeEvent(self, e):
        super().changeEvent(e)
        self.maximize.setAccessibleName("Restaurar" if self.isMaximized() else "Maximizar")
        self.bar.update()

    def showEvent(self, e):
        super().showEvent(e)
        if self.framed:
            return
        self.framed = True
        hwnd = wintypes.HWND(int(self.winId()))
        # A real frame gives snapping and animations; WM_NCCALCSIZE below hides its looks.
        user32.SetWindowLongW(hwnd, GWL_STYLE, user32.GetWindowLongW(hwnd, GWL_STYLE) | FRAME_STYLE)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref((ctypes.c_int * 4)(0, 0, 1, 0)))
        for attribute, value in ((20, 1), (33, 2), (34, 0x00332A2A)):     # dark, round corners, border color
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(ctypes.c_int(value)), 4)
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAMECHANGED)

    # --- Windows messages ---------------------------------------------------------
    def hit(self, hwnd, lparam):
        """What part of the window a screen position is."""
        x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short(lparam >> 16 & 0xFFFF).value
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        ratio = self.devicePixelRatioF()
        if user32.IsZoomed(hwnd):
            inset = self.inset(hwnd)
            r.left, r.top = r.left + inset, r.top + inset
        else:
            g = round(GRIP * ratio)
            side = (-1 if x < r.left + g else 1 if x >= r.right - g else 0,
                    -1 if y < r.top + g else 1 if y >= r.bottom - g else 0)
            if side != (0, 0):
                return RESIZE[side]
        at = QPointF((x - r.left) / ratio, (y - r.top) / ratio).toPoint()
        if at.y() >= BAR:
            return HTCLIENT
        if self.maximize.geometry().contains(at):
            return HTMAXBUTTON
        if self.minimize.geometry().contains(at) or self.shut.geometry().contains(at):
            return HTCLIENT
        return HTCAPTION

    @staticmethod
    def inset(hwnd):
        """How far a maximized window sticks out of the screen on each side."""
        if not user32.GetWindowLongW(hwnd, GWL_STYLE) & WS_THICKFRAME:
            return 0
        dpi = user32.GetDpiForWindow(hwnd)
        return user32.GetSystemMetricsForDpi(32, dpi) + user32.GetSystemMetricsForDpi(92, dpi)

    def hover_max(self, state):
        if self.maximize.forced != state:
            self.maximize.forced = state
            self.maximize.update()

    def nativeEvent(self, kind, message):
        if not self.framed:
            return super().nativeEvent(kind, message)
        msg = wintypes.MSG.from_address(int(message))
        hwnd, m = wintypes.HWND(msg.hWnd), msg.message
        if m == WM_NCCALCSIZE and msg.wParam:
            if user32.IsZoomed(hwnd):
                r, inset = wintypes.RECT.from_address(msg.lParam), self.inset(hwnd)
                r.left, r.top, r.right, r.bottom = r.left + inset, r.top + inset, r.right - inset, r.bottom - inset
            return True, 0
        if m == WM_NCHITTEST:
            return True, self.hit(hwnd, msg.lParam)
        # Windows keeps the mouse messages of the maximize button, for its layout menu.
        if m == WM_NCMOUSEMOVE:
            self.hover_max((2 if self.maximize.forced == 2 else 1) if msg.wParam == HTMAXBUTTON else 0)
        elif m in (WM_NCMOUSELEAVE, WM_MOUSEMOVE):
            self.hover_max(0)
        elif msg.wParam == HTMAXBUTTON and m in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK):
            self.hover_max(2)
            return True, 0
        elif msg.wParam == HTMAXBUTTON and m == WM_NCLBUTTONUP:
            if self.maximize.forced == 2:
                self.hover_max(0)
                self.toggle()
            return True, 0
        return super().nativeEvent(kind, message)

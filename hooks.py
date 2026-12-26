"""Low-level mouse and keyboard hooks: they let the open ring take the click and Esc, and
catch the side buttons while the device itself is not under our control."""
from pynput import keyboard, mouse
from PySide6.QtCore import QObject, Signal

import actions

WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x020B, 0x020C
VK_ESCAPE = 0x1B
SIDE = {1: "back", 2: "fwd"}


class Hooks(QObject):
    """Low-level input hooks. Filters run on hook threads, so they only emit signals."""
    event = Signal(str)          # click, cancel
    side = Signal(str, bool)     # back/fwd, pressed

    def __init__(self):
        super().__init__()
        self.side_buttons = set()    # "back" / "fwd": which ones to take
        self.taken = set()
        self.ring_open = False
        self.ate_click = self.ate_esc = False
        self.mouse = mouse.Listener(win32_event_filter=self.on_mouse)
        self.keys = keyboard.Listener(win32_event_filter=self.on_key)

    def start(self):
        self.mouse.start()
        self.keys.start()

    def stop(self):
        self.mouse.stop()
        self.keys.stop()

    def on_mouse(self, msg, data):
        if actions.clicking:
            return
        if msg in (WM_XBUTTONDOWN, WM_XBUTTONUP):
            name = SIDE.get(data.mouseData >> 16)
            if msg == WM_XBUTTONDOWN and name in self.side_buttons:
                self.taken.add(name)
                self.side.emit(name, True)
                self.mouse.suppress_event()
            elif msg == WM_XBUTTONUP and name in self.taken:
                self.taken.discard(name)
                self.side.emit(name, False)
                self.mouse.suppress_event()
        # Swallow an up only when its down was swallowed too, or the button would look stuck.
        elif msg == WM_LBUTTONDOWN and self.ring_open:
            self.ate_click = True
            self.mouse.suppress_event()
        elif msg == WM_LBUTTONUP and self.ate_click:
            self.ate_click = False
            self.event.emit("click")
            self.mouse.suppress_event()

    def on_key(self, msg, data):
        if data.vkCode != VK_ESCAPE:
            return
        if msg == WM_KEYDOWN and self.ring_open:
            self.ate_esc = True
            self.event.emit("cancel")
            self.keys.suppress_event()
        elif msg == WM_KEYUP and self.ate_esc:
            self.ate_esc = False
            self.keys.suppress_event()

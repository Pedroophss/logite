"""Talks HID++ 2.0 to Logitech devices.

The MX Master 3S and the MX Keys (over Bluetooth) can be fully configured. Any other device,
over Bluetooth, cable or a Unifying/Bolt receiver, is found by scan() and can be moved between
computers if it supports that.

One thread per device owns its handle: it finds the device, applies the wanted settings,
reads events, and reapplies everything after a reconnection. Button takeover ("divert") lives
in the device's volatile memory, so turning the device off always restores factory behaviour.
"""
import logging
import queue
import struct
import threading
import time

import hid

import bluetooth

VENDOR, USAGE_PAGE, LONG, SW, SCAN_SW = 0x046D, 0xFF43, 0x11, 0x0B, 0x0C

ROOT, INFO, NAME, CONTROLS, HOST, HOSTS, WIRELESS = 0x0000, 0x0003, 0x0005, 0x1B04, 0x1814, 0x1815, 0x1D4B
BATTERY_OLD, BATTERY, DPI, SMARTSHIFT = 0x1000, 0x1004, 0x2201, 0x2110
HIRES_WHEEL, THUMB_WHEEL, BACKLIGHT, FN_KEYS = 0x2121, 0x2150, 0x1982, 0x40A3
FEATURES = (NAME, CONTROLS, HOST, HOSTS, WIRELESS, BATTERY_OLD, BATTERY, DPI, SMARTSHIFT,
            HIRES_WHEEL, THUMB_WHEEL, BACKLIGHT, FN_KEYS)

THUMB = 3   # position of the thumb wheel in the mouse's list of controls
MODELS = [
    # controls: HID++ control ids, in the order the app lists them (None = thumb wheel)
    # native: what each control already does without us; those are left alone
    dict(pid=0xB034, name="MX Master 3S", controls=[0x52, 0xC4, 0x56, None, 0x53, 0xC3],
         native=["mid", "shift", "fwd", "horiz", "back", None],
         default=["mid", "shift", "ring", "tabs", "back", "gest"]),
    dict(pid=0xB35B, name="MX Keys",
         controls=[0xC7, 0xC8, 0xE0, 0xE1, 0x6E, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9,
                   0x0A, 0xBF, 0xEA, 0x6F],
         native=["bdn", "bup", "view", "start", "desk", "ldn", "lup", "prev", "play", "next",
                 "mute", "vdn", "vup", "calc", "print", "ctx", "lock"]),
]
MODELS[1]["default"] = MODELS[1]["native"]
KINDS = {0: "keyboard", 2: "keyboard", 3: "mouse", 4: "mouse", 5: "mouse"}
GESTURE_TRAVEL = 100   # raw sensor counts before a direction is recognised


SILENT = 12      # seconds connected without an answer before we say that something is wrong
CHECK = 30       # seconds between questions to an idle device; its silence is noticed by the next one


class Gone(Exception):
    """The device stopped answering."""


# hidapi keeps one error message for the whole process and frees it without any protection, so
# two threads that look for devices at once can corrupt the memory and take the program down.
# Every search and every opening goes through this lock; an open device has its own messages.
hid_lock = threading.Lock()


def list_hid(pid=0):
    with hid_lock:
        return hid.enumerate(VENDOR, pid)


def open_path(path):
    h = hid.device()
    with hid_lock:
        h.open_path(path)
    return h


def open_hid(pid):
    for d in list_hid(pid):
        if d["usage_page"] == USAGE_PAGE:
            return open_path(d["path"])
    return None


def scan(skip):
    """Yield (path, slot) of every answering Logitech device that is not one of MODELS.

    slot is the HID++ device index: 0xFF for a direct connection, 1-6 behind a receiver.
    `skip` holds the pairs already known, which are not asked again."""
    known = {m["pid"] for m in MODELS}
    for d in list_hid():
        bluetooth = d["usage_page"] == USAGE_PAGE
        if d["product_id"] in known or not (bluetooth or (d["usage_page"], d["usage"]) == (0xFF00, 2)):
            continue
        for slot in (0xFF,) if bluetooth else (0xFF, 1, 2, 3, 4, 5, 6):
            if (d["path"], slot) in skip:
                continue
            h = None
            try:
                h = open_path(d["path"])
                h.write(bytes([LONG, slot, 0, 1 << 4 | SCAN_SW, 0, 0, 0x5A]).ljust(20, b"\0"))
                end = time.monotonic() + 0.8
                while time.monotonic() < end:
                    r = h.read(64, 100)
                    if r and len(r) > 6 and r[1:4] == [slot, 0, 1 << 4 | SCAN_SW]:
                        yield d["path"], slot
                        break
            except (OSError, ValueError):
                pass
            finally:
                if h:
                    h.close()


def linked(pid, path):
    """Whether Windows says the device is connected here, even if it does not answer us."""
    if path is None:
        path = next((d["path"] for d in list_hid(pid) if d["usage_page"] == USAGE_PAGE), None)
    return bool(path and bluetooth.connected(path))


class Device(threading.Thread):
    """Callbacks run on this thread: on_button(dev, control, down), on_gesture(dev, control,
    direction 0-3 = up, down, left, right), on_wheel(dev, rotation), on_status(dev)."""

    def __init__(self, index, callbacks, opener=None, path=None, slot=None):
        """A known model when `index` is in MODELS, otherwise the device found at path and slot."""
        super().__init__(daemon=True)
        self.index, self.cb, self.slot = index, callbacks, slot
        if path is None:
            self.model = MODELS[index]
            self.opener = opener or (lambda: open_hid(self.model["pid"]))
        else:
            self.model = dict(name="Dispositivo Logitech", controls=[], native=[], default=[])
            self.opener = opener or (lambda: open_path(path))
        self.linked = lambda: linked(self.model.get("pid"), path)
        self.silent_since = None
        self.commands = queue.Queue()
        self.stopping = threading.Event()
        self.h = None
        self.idx = 0xFF
        self.feat = {}
        self.status = dict(connected=False, mute=False, battery=None, host=None, hosts=[], options={},
                           name=self.model["name"], kind=("mouse", "keyboard")[index] if path is None else "other",
                           id=f"m{index}" if path is None else None)
        self.want = None      # {"controls": {position: raw_xy}, "wheel": bool, "options": {...}}
        self.diverted = {}    # position -> raw_xy, as last written
        self.wheel_on = False
        self.applied = {}     # options as last written
        self.down = set()
        self.travel = None
        self.reapply = False
        self.fresh = True     # we have not yet looked at what others left behind

    # --- called from other threads ---------------------------------------
    def set_want(self, want):
        self.commands.put(("want", want))

    def step_aside(self):
        """Another program (Options+) took over: forget our settings without writing anything."""
        self.commands.put(("aside", None))

    def switch_host(self, host):
        self.commands.put(("host", host))

    def toggle_wheel_mode(self):
        self.commands.put(("ratchet", None))

    def stop(self):
        self.stopping.set()

    # --- protocol ----------------------------------------------------------
    def send(self, feature, fn, *args):
        data = bytes([LONG, self.idx, feature, fn << 4 | SW, *args]).ljust(20, b"\0")
        try:
            if self.h.write(data) < 0:
                raise Gone("write failed")
        except (OSError, ValueError) as e:
            raise Gone(str(e))

    def read(self, ms):
        try:
            return self.h.read(64, ms)
        except (OSError, ValueError) as e:
            raise Gone(str(e))

    def call(self, feature, fn, *args, timeout=1.5):
        """Send a request and return its 16 reply bytes, or None if the device refused it."""
        fi = 0 if feature == ROOT else self.feat[feature]
        self.send(fi, fn, *args)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r = self.read(100)
            if not r or len(r) < 6 or not self.mine(r):
                continue
            if r[2] == fi and r[3] == (fn << 4 | SW):
                return bytes(r[4:20])
            if r[2] in (0xFF, 0x8F) and r[3] == fi and r[4] == (fn << 4 | SW):
                return None
            self.event(r)
        raise Gone("no answer")

    def mine(self, r):
        """Devices behind one receiver share its reports."""
        return self.slot is None or r[1] == self.slot

    def read_identity(self):
        r = self.call(ROOT, 0, 0, 3)
        if r and r[0]:
            self.feat[INFO] = r[0]
            unit = self.call(INFO, 0)
            if unit and any(unit[1:5]):
                self.status["id"] = unit[1:5].hex()
        if NAME in self.feat:
            size, name = self.call(NAME, 0), b""
            while size and len(name) < size[0]:
                part = self.call(NAME, 1, len(name))
                if not part or not part.strip(b"\0"):
                    break
                name += part
            kind = self.call(NAME, 2)
            if size and name:
                self.status["name"] = name[:size[0]].split(b"\0")[0].decode("utf-8", "replace")
            if kind:
                self.status["kind"] = KINDS.get(kind[0], "other")
        self.status["id"] = self.status["id"] or self.status["name"]

    def connect(self):
        self.h = self.opener()
        if not self.h:
            return False
        for self.idx in (self.slot,) if self.slot is not None else (0xFF, 1):   # the mouse answers on 0xFF, the older keyboard on 1
            try:
                if self.call(ROOT, 1, 0, 0, 0x5A, timeout=0.8):
                    break
            except Gone:
                continue
        else:
            raise Gone("no answer")
        self.feat = {}
        for f in FEATURES:
            r = self.call(ROOT, 0, f >> 8, f & 0xFF)
            if r and r[0]:
                self.feat[f] = r[0]
        self.forget()
        if self.index >= len(MODELS):
            self.read_identity()
        self.read_hosts()
        self.read_battery()
        self.read_options()
        self.status.update(connected=True, mute=False)
        self.silent_since = None
        logging.info("%s: connected", self.status["name"])
        self.cb.on_status(self.index)
        return True

    def forget(self):
        """The device lost its volatile settings: write all of them again."""
        self.diverted, self.wheel_on, self.applied = {}, False, {}
        self.down, self.travel = set(), None
        self.fresh = True

    def read_battery(self):
        if BATTERY in self.feat:
            r = self.call(BATTERY, 1)
        elif BATTERY_OLD in self.feat:
            r = self.call(BATTERY_OLD, 0)
        else:
            return
        if r and r[0]:
            self.status["battery"] = min(100, r[0])

    def read_options(self):
        o = {}
        for key, feature, fn, args, pick in (
                ("dpi", DPI, 2, (0,), lambda r: r[1] << 8 | r[2]),
                ("smartshift", SMARTSHIFT, 0, (), lambda r: r[1]),
                ("invert", HIRES_WHEEL, 1, (), lambda r: bool(r[0] & 4)),
                ("fkeys", FN_KEYS, 0, (0xFF,), lambda r: not r[1]),
                ("light", BACKLIGHT, 0, (), lambda r: bool(r[0]))):
            r = self.call(feature, fn, *args) if feature in self.feat else None
            if r:
                o[key] = pick(r)
        self.status["options"] = o

    def read_hosts(self):
        r = self.call(HOST, 0) if HOST in self.feat else None
        if not r:
            return
        count, self.status["host"] = r[0], r[1]
        hosts = []
        for i in range(count):
            info = self.call(HOSTS, 1, i) if HOSTS in self.feat else None
            name = b""
            if info and info[1]:
                while len(name) < info[4]:
                    part = self.call(HOSTS, 3, i, len(name))
                    if not part or not part[2:].strip(b"\0"):
                        break
                    name += part[2:]
                name = name[:info[4]]
            hosts.append(dict(paired=bool(info and info[1]),
                              name=name.split(b"\0")[0].decode("utf-8", "replace")))
        self.status["hosts"] = hosts

    # --- settings ------------------------------------------------------------
    def divert(self, position, on, raw=False):
        cid = self.model["controls"][position]
        value = (0x03 if on else 0x02) | (0x30 if raw else 0x20 if self.index == 0 else 0)
        self.call(CONTROLS, 3, cid >> 8, cid & 0xFF, value, 0, 0)

    def clean_up(self, wanted):
        """Options+ (or a crash of ours) leaves controls taken when it dies, and nobody would
        listen to them any more: give back every one we do not want ourselves."""
        for pos, cid in enumerate(self.model["controls"]):
            if cid is not None and pos not in wanted:
                r = self.call(CONTROLS, 2, cid >> 8, cid & 0xFF)
                if r and r[2] & 0x01:
                    self.divert(pos, False)
        if THUMB_WHEEL in self.feat:
            r = self.call(THUMB_WHEEL, 1)
            self.wheel_on = bool(r and r[0])
        if HIRES_WHEEL in self.feat:
            r = self.call(HIRES_WHEEL, 1)
            if r and r[0] & 3:
                self.call(HIRES_WHEEL, 2, r[0] & ~3)

    def apply(self):
        want = self.want or dict(controls={}, wheel=False, options={})
        if self.fresh and self.want is not None:
            self.clean_up(want["controls"])
            self.fresh = False
        for pos in [p for p in self.diverted if p not in want["controls"]]:
            self.divert(pos, False)
            del self.diverted[pos]
        for pos, raw in want["controls"].items():
            if self.diverted.get(pos) != raw:
                self.divert(pos, True, raw)
                self.diverted[pos] = raw
        if THUMB_WHEEL in self.feat and want["wheel"] != self.wheel_on:
            self.call(THUMB_WHEEL, 2, int(want["wheel"]), 0)
            self.wheel_on = want["wheel"]
        for key, value in want["options"].items():
            if self.applied.get(key) != value:
                self.set_option(key, value)
                self.applied[key] = value

    def set_option(self, key, value):
        if key == "dpi" and DPI in self.feat:
            self.call(DPI, 3, 0, value >> 8, value & 0xFF)
        elif key == "smartshift" and SMARTSHIFT in self.feat:
            self.call(SMARTSHIFT, 1, 2, value, value)      # 2 = ratchet, 255 = never let go
        elif key == "invert" and HIRES_WHEEL in self.feat:
            mode = self.call(HIRES_WHEEL, 1)
            if mode:
                self.call(HIRES_WHEEL, 2, (mode[0] & ~4) | (4 if value else 0))
        elif key == "fkeys" and FN_KEYS in self.feat:
            self.call(FN_KEYS, 1, 0xFF, 0 if value else 1)
        elif key == "light" and BACKLIGHT in self.feat:
            now = self.call(BACKLIGHT, 0)
            if now:
                self.call(BACKLIGHT, 1, int(value), now[1], 0xFF, *now[5:12])

    # --- events ----------------------------------------------------------------
    def event(self, r):
        if len(r) < 8 or r[3] & 0x0F or not self.mine(r):      # events carry software id 0
            return
        fi, fn, data = r[2], r[3] >> 4, bytes(r[4:])
        if fi == self.feat.get(CONTROLS) and fn == 0:
            cids = struct.unpack(">4H", data[:8])
            now = {p for p, c in enumerate(self.model["controls"]) if c in cids and p in self.diverted}
            for p in now - self.down:
                if self.diverted[p]:
                    self.travel = [p, 0, 0]
                self.cb.on_button(self.index, p, True)
            for p in self.down - now:
                if self.travel and self.travel[0] == p:
                    self.travel = None
                self.cb.on_button(self.index, p, False)
            self.down = now
        elif fi == self.feat.get(CONTROLS) and fn == 1 and self.travel:
            dx, dy = struct.unpack(">2h", data[:4])
            t = self.travel
            t[1] += dx
            t[2] += dy
            if max(abs(t[1]), abs(t[2])) >= GESTURE_TRAVEL:
                self.travel = None      # one gesture per press
                horizontal = abs(t[1]) > abs(t[2])
                self.cb.on_gesture(self.index, t[0], (2 if t[1] < 0 else 3) if horizontal
                                   else (0 if t[2] < 0 else 1))
        elif fi == self.feat.get(THUMB_WHEEL) and fn == 0 and self.wheel_on:
            rotation = struct.unpack(">h", data[:2])[0]
            if rotation:
                self.cb.on_wheel(self.index, rotation)
        elif fi == self.feat.get(WIRELESS) and fn == 0:
            self.reapply = True

    # --- thread ----------------------------------------------------------------
    def command(self, name, arg):
        if name == "want":
            self.want = arg
            self.apply()
        elif name == "aside":
            self.want = None
            self.forget()
        elif name == "host":
            if 0 <= arg < len(self.status["hosts"]) and self.status["hosts"][arg]["paired"]:
                self.send(self.feat[HOST], 1, arg)      # the device leaves: no reply comes
                raise Gone("sent to another computer")
        elif name == "ratchet" and SMARTSHIFT in self.feat:
            r = self.call(SMARTSHIFT, 0)
            if r:
                self.call(SMARTSHIFT, 1, 1 if r[0] == 2 else 2, 0, 0)

    def lost(self):
        if self.h:
            self.h.close()
        self.h = None
        for p in self.down:
            self.cb.on_button(self.index, p, False)
        self.forget()
        if self.status["connected"]:
            self.status["connected"] = False
            self.cb.on_status(self.index)

    def listen_for_silence(self):
        """After a failure: a device that is away is normal, one that is here and does not answer is not."""
        now = time.monotonic()
        if not self.linked():
            self.silent_since = None
        elif self.silent_since is None:
            self.silent_since = now
        mute = self.silent_since is not None and now - self.silent_since >= SILENT
        if mute != self.status["mute"]:
            self.status["mute"] = mute
            logging.warning("%s: %s", self.status["name"], "connected to Windows, but does not answer" if mute
                            else "no longer connected to Windows")
            self.cb.on_status(self.index)

    def drain(self):
        """While disconnected only the newest settings matter; stale switches must not fire later."""
        while True:
            try:
                name, arg = self.commands.get_nowait()
            except queue.Empty:
                return
            if name in ("want", "aside"):
                self.want = arg

    def run(self):
        while not self.stopping.is_set():
            try:
                if not self.connect():
                    raise Gone("not found")
                self.drain()
                self.apply()
                checked = time.monotonic()
                while not self.stopping.is_set():
                    r = self.read(25)
                    if r:
                        self.event(r)
                    while not self.commands.empty():
                        self.command(*self.commands.get_nowait())
                    if self.reapply:
                        self.reapply = False
                        self.forget()
                        self.read_hosts()
                        self.apply()
                        self.cb.on_status(self.index)
                    if time.monotonic() - checked > CHECK:
                        checked = time.monotonic()
                        self.call(ROOT, 1, 0, 0, 0x5A)
                        self.read_battery()
                        self.cb.on_status(self.index)
                self.want = None       # give every button back before leaving
                self.apply()
                self.h.close()
            except Exception as e:      # whatever it was, this thread must go on
                if not isinstance(e, (Gone, OSError)):
                    logging.exception("%s: unexpected error", self.status["name"])
                elif self.status["connected"]:
                    logging.info("%s: lost (%s)", self.status["name"], e)
                self.lost()
                self.listen_for_silence()
                self.drain()
                self.stopping.wait(2)

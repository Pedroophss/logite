"""logite - configures the MX Master 3S and the MX Keys without Logi Options+ (Windows).

Run with pythonw. Closing the window keeps it working from the tray; --hidden starts there and
--quit ends the one that is running.
"""
import copy
import ctypes
import faulthandler
import json
import logging
import os
import sys
import threading
import time
from ctypes import wintypes

import psutil
from PySide6.QtCore import (QAbstractNativeEventFilter, QObject, Qt, QTimer, QUrl, Signal,
                            Slot)
from PySide6.QtGui import QColor, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import actions
import autostart
import edges
import notice
from devices import MODELS, THUMB, Device, scan
from hooks import Hooks
from paths import DATA, HERE
from ring import Ring
from styles import STYLES
from window import Window

SETTINGS = os.path.join(DATA, "settings.json")
OPTIONS_AGENT = "logioptionsplus_agent.exe"
SIDE_POSITION = {"back": 4, "fwd": 2}
KNOWN_APPS = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "devenv.exe": "Visual Studio",
              "code.exe": "VS Code", "explorer.exe": "Explorador de arquivos"}
WM_HOTKEY, MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0312, 1, 2, 0x4000
user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND


def default_settings():
    return dict(on=True, stay=[], names={}, edge=copy.deepcopy(edges.DEFAULTS), notice=dict(notice.DEFAULTS), style=0, o={},       # stay: devices that never switch along
                gest=["view", "desk", "dp", "dn"],
                items=["copy", "paste", "dn", "print", "play", "view", "dp", "calc"],
                # the first profile is the general one; the user adds the others
                profiles=[dict(name="Todos os apps", exe="", icon="grid", color="#e8e4f2", map=[{}, {}])])


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = {**default_settings(), **json.load(f)}
            saved["edge"] = {**copy.deepcopy(edges.DEFAULTS), **saved["edge"]}
            saved["notice"] = {**notice.DEFAULTS, **saved["notice"]}
            return saved
    except FileNotFoundError:
        return default_settings()
    except ValueError:
        logging.exception("settings.json is broken; starting fresh, old file kept as .bad")
        os.replace(SETTINGS, SETTINGS + ".bad")
        return default_settings()


def save_settings(settings):
    with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=1)
    os.replace(SETTINGS + ".tmp", SETTINGS)


def window_exe(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower() if pid.value else ""
    except psutil.Error:
        return ""


def open_windows():
    found = {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        hwnd = wintypes.HWND(hwnd)
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            exe = window_exe(hwnd.value)
            if exe and exe not in ("pythonw.exe", "python.exe", "textinputhost.exe",
                                   "applicationframehost.exe"):
                found[exe] = KNOWN_APPS.get(exe, exe[:-4].replace("_", " ").title())
        return True

    user32.EnumWindows(visit, 0)
    return sorted((dict(exe=e, name=n) for e, n in found.items()), key=lambda a: a["name"].lower())


def options_running():
    return any((p.info["name"] or "").lower() == OPTIONS_AGENT for p in psutil.process_iter(["name"]))


class Core(QObject):
    """Settings plus devices. Decides what every press means."""
    pressed = Signal(int, int, bool)
    gestured = Signal(int, int, int)
    wheeled = Signal(int, int)
    device_changed = Signal()
    device_found = Signal(object)
    options_found = Signal(bool)
    changed = Signal()          # status for the window
    paused = Signal(bool)

    def __init__(self, settings, device_class=Device):
        super().__init__()
        self.s = settings
        self.active = 0              # profile of the app in front
        self.front = None
        self.options_open = True     # until checked: never fight over the buttons
        self.sent = [None, None]
        self.held = {}
        self.turned = 0
        self.hooks = Hooks()
        self.ring = Ring(self.hooks, lambda item: self.do(item["id"]))
        self.edge = edges.EdgeWatch(self)
        self.notice = notice.Notice()
        self.hooks.side.connect(lambda name, down: self.on_press(0, SIDE_POSITION[name], down))
        self.pressed.connect(self.on_press)
        self.gestured.connect(self.on_gesture)
        self.wheeled.connect(self.on_wheel)
        self.device_changed.connect(self.refresh)      # names for the ring arrive with the devices
        self.device_changed.connect(self.changed)
        self.warned = set()          # devices already announced as not answering
        self.device_changed.connect(self.warn_silent)
        self.options_found.connect(self.on_options)
        # Device threads call these; the signals bring them to the main thread.
        self.device_class, self.places = device_class, []
        self.device_found.connect(self.add_device)
        self.callbacks = callbacks = type("Callbacks", (), dict(
            on_button=staticmethod(self.pressed.emit), on_gesture=staticmethod(self.gestured.emit),
            on_wheel=staticmethod(self.wheeled.emit),
            on_status=staticmethod(lambda _dev: self.device_changed.emit())))
        self.devices = [device_class(i, callbacks) for i in range(len(MODELS))]
        self.refresh()

    def start(self):
        self.hooks.start()
        self.edge.start()
        for d in self.devices:
            d.start()
        self.front_timer = QTimer(self, interval=250)
        self.front_timer.timeout.connect(self.check_front)
        self.front_timer.start()
        threading.Thread(target=self.watch_options, daemon=True).start()
        threading.Thread(target=self.watch_devices, daemon=True).start()

    def stop(self):
        self.edge.timer.stop()
        self.hooks.stop()
        for d in self.devices:
            d.stop()
        for d in self.devices:
            d.join(3)

    # --- what each control does --------------------------------------------
    def action(self, dev, pos):
        key = str(pos)
        for profile in (self.s["profiles"][self.active], self.s["profiles"][0]):
            if key in profile["map"][dev]:
                return profile["map"][dev][key]
        return MODELS[dev]["default"][pos]

    def wanted(self, dev):
        """What the device must hand over. Controls left at factory behaviour stay untouched."""
        if not self.s["on"]:
            return dict(controls={}, wheel=False, options={})
        controls, wheel = {}, False
        for pos, native in enumerate(MODELS[dev]["native"]):
            act = self.action(dev, pos)
            if act == native:
                continue
            if dev == 0 and pos == THUMB:
                wheel = True
            else:
                controls[pos] = act == "gest"
        o, options = self.s["o"], {}
        if dev == 0:
            if "dpi" in o:
                options["dpi"] = max(200, min(8000, int(o["dpi"])))
            if "smart" in o or "sens" in o:
                now = self.ui_options(self.devices[0])
                options["smartshift"] = (max(1, round(o.get("sens", now.get("sens", 24)) / 2))
                                         if o.get("smart", now.get("smart", True)) else 255)
            if "inv" in o:
                options["invert"] = bool(o["inv"])
        else:
            if "fn" in o:
                options["fkeys"] = bool(o["fn"])
            if "light" in o:
                options["light"] = bool(o["light"])
        return dict(controls=controls, wheel=wheel, options=options)

    def ui_options(self, device):
        """The device's own settings, in the window's terms."""
        raw = device.status["options"]
        names = (("dpi", "dpi"), ("inv", "invert"), ("fn", "fkeys"), ("light", "light"))
        out = {ui: raw[k] for ui, k in names if k in raw}
        if "smartshift" in raw:
            out["smart"] = raw["smartshift"] != 255
            if out["smart"]:
                out["sens"] = min(100, raw["smartshift"] * 2)
        return out

    def refresh(self):
        self.ring.set_style(list(STYLES)[self.s["style"]])
        if not self.hooks.ring_open:
            self.ring.items = [dict(id=i, label=self.ring_label(i), icon=actions.ACTIONS[i][3])
                               for i in self.s["items"]]
        for i, d in enumerate(self.devices[:len(MODELS)]):
            want = None if self.options_open else self.wanted(i)
            if want != self.sent[i]:
                self.sent[i] = want
                if want is None:
                    d.step_aside()
                else:
                    d.set_want(want)
        # While Options+ keeps the device, the side buttons may still reach Windows.
        self.hooks.side_buttons = {
            name for name, pos in SIDE_POSITION.items()
            if self.options_open and self.s["on"] and self.action(0, pos) != MODELS[0]["native"][pos]}

    def ring_label(self, act):
        if act in ("pc0", "pc1", "pc2"):       # the computer's own name, once a device told us
            return self.pc_label(int(act[2])) or f"PC\u00a0{int(act[2]) + 1}"
        return actions.ACTIONS[act][0]

    # --- events ----------------------------------------------------------------
    def on_press(self, dev, pos, down):
        if not down:
            if self.held.pop((dev, pos), None) == "ring":
                self.ring.on_event("up")
            return
        act = self.held[(dev, pos)] = self.action(dev, pos)
        if act == "ring":
            self.ring.on_event("down")
        elif act != "gest":
            self.do(act)

    def on_gesture(self, dev, pos, direction):
        self.do(self.s["gest"][direction])

    def on_wheel(self, dev, rotation):
        act = self.action(dev, THUMB)
        if self.s["o"].get("tinv"):
            rotation = -rotation
        if rotation * self.turned < 0:
            self.turned = 0
        self.turned += rotation
        step = 30 - 0.26 * self.s["o"].get("thumb", 50)     # 120 units = one full turn
        while abs(self.turned) >= step:
            direction = 1 if self.turned > 0 else -1
            self.turned -= direction * step
            self.guard(actions.turn, act, direction)

    def do(self, act):
        if act == "shift":
            self.devices[0].toggle_wheel_mode()
        elif act in ("pc0", "pc1", "pc2"):
            self.send_all(int(act[2]))
        elif act in ("bdn", "bup"):      # monitors answer slowly
            threading.Thread(target=self.guard, args=(actions.run, act), daemon=True).start()
        else:
            self.guard(actions.run, act)

    @staticmethod
    def guard(fn, *args):
        try:
            fn(*args)
        except Exception:
            logging.exception("action failed: %s", args)

    # --- surroundings ------------------------------------------------------------
    def warn_silent(self):
        """Once for each time a device stops answering; held back while an app covers the screen."""
        mute = {d.status["id"] or d.status["name"]: d for d in self.devices if d.status["mute"]}
        self.warned &= set(mute)
        new = [d for key, d in mute.items() if key not in self.warned]
        if not new or not self.s["on"] or self.options_open or self.notice.full():
            return
        self.warned |= set(mute)
        self.notice.tell(dict(state="mute", title=f"{self.kinds(new)} sem resposta", go=[],
                              stay=[d.status["kind"] for d in new],
                              detail="Desligue e ligue na chave do dispositivo"), self.s["notice"])

    def check_front(self):
        self.warn_silent()
        hwnd = user32.GetForegroundWindow()
        if hwnd != self.front:
            self.front = hwnd
            self.set_front(window_exe(hwnd))

    def set_front(self, exe):
        active = next((i for i, p in enumerate(self.s["profiles"]) if i and p["exe"] == exe), 0)
        if active != self.active:
            self.active = active
            self.refresh()
            self.changed.emit()

    def watch_options(self):
        while True:
            try:
                self.options_found.emit(options_running())
            except RuntimeError:
                return      # the app is closing
            time.sleep(3)

    def on_options(self, found):
        if found != self.options_open:
            self.options_open = found
            self.refresh()
            self.changed.emit()

    def set_on(self, on):
        self.s["on"] = on
        save_settings(self.s)
        self.refresh()
        self.paused.emit(on)
        self.changed.emit()

    def computers(self):
        """Names of every computer the devices know, each once, "" for an unnamed channel.
        The first device's channel order wins; others may keep the same ones elsewhere."""
        names, unnamed, extra = ["", "", ""], set(), []
        for d in self.devices:
            for i, h in enumerate(d.status["hosts"][:3]):
                if h["paired"] and not h["name"]:
                    unnamed.add(i)
                elif h["name"] and h["name"] not in names + extra:
                    if names[i]:
                        extra.append(h["name"])
                    else:
                        names[i] = h["name"]
        for name in extra:       # use up the empty places before adding more
            free = next((i for i, n in enumerate(names) if not n and i not in unnamed), None)
            if free is None:
                names.append(name)
            else:
                names[free] = name
        return names

    def pc_name(self, host):
        names = self.computers()
        return names[host] if host < len(names) else ""

    def pc_label(self, host):
        """What people see: the user's nickname, else the computer's own name, else ""."""
        name = self.pc_name(host)
        return self.s["names"].get(name or f"#{host + 1}") or name

    def channel(self, device, host):
        """Where this device keeps that same computer: it may be on another channel. None if
        they were never paired, since there the device would be unreachable."""
        hosts, name = device.status["hosts"], self.pc_name(host)
        if host < len(hosts) and hosts[host]["paired"] and hosts[host]["name"] in ("", name):
            return host
        return next((i for i, h in enumerate(hosts) if h["paired"] and name and h["name"] == name), None)

    def send_all(self, host):
        """Switch without the window open: the notice tells what happened."""
        self.notice.tell(self.move(host), self.s["notice"])

    def switch_pc(self, host, only=-1):
        return self.move(host, only)["text"]

    def move(self, host, only=-1):
        """Move one device (its own channel), or every one not marked to stay, to a computer.
        Returns what happened, as notice.Notice.tell wants it, plus the whole of it as text."""
        pc = self.pc_label(host) or f"PC {host + 1}"
        if only >= 0:
            chosen = [self.devices[only]]
        else:
            chosen = [d for d in self.visible() if d.status["hosts"] and d.status["id"] not in self.s["stay"]]
        here = [d for d in chosen if d.status["connected"]]
        if not here:
            return dict(state="no", title="Não foi", detail="Nenhum dispositivo conectado", go=[],
                        stay=[d.status["kind"] for d in chosen] or ["mouse", "keyboard"],
                        text="Nenhum dispositivo conectado pra mandar")
        moving, unpaired = [], []
        for d in here:
            channel = self.channel(d, host)
            if channel is None:
                unpaired.append(d)
            elif channel != d.status["host"]:
                moving.append((d, channel))
        for d, channel in moving:
            d.switch_host(channel)
        missing = f"Sem pareamento com {pc}: {', '.join(d.status['name'] for d in unpaired)}" if unpaired else ""
        go, stay = [d for d, _ in moving], unpaired
        if not moving:
            return dict(state="no" if unpaired else "here", title="Não foi" if unpaired else pc, go=[],
                        detail=f"Sem pareamento com {pc}" if unpaired else "Já está neste PC",
                        stay=[d.status["kind"] for d in unpaired or here], text=missing or f"Já está no {pc}")
        sent = f"Mandando pro {pc}: {', '.join(d.status['name'] for d, _ in moving)}"
        detail = self.kinds(go)
        if stay:
            only = {"Mouse": "o mouse", "Teclado": "o teclado"}.get(detail, detail)
            detail = f"Só {only}. {self.kinds(stay)} sem pareamento"
        return dict(state="part" if stay else "ok", title=pc, detail=detail,
                    go=[d.status["kind"] for d in go], stay=[d.status["kind"] for d in stay],
                    text=f"{sent}. {missing}" if missing else sent)

    @staticmethod
    def kinds(devices):
        """"Mouse e teclado", or the models when a kind repeats or is unknown."""
        kinds = [d.status["kind"] for d in devices]
        known = {"mouse": "Mouse", "keyboard": "Teclado"}
        if len(set(kinds)) < len(kinds) or not set(kinds) <= set(known):
            names = [d.status["name"] for d in devices]
        else:
            names = [known[k] if not i else known[k].lower() for i, k in enumerate(kinds)]
        return " e ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)

    def host_of(self, key):
        """The computer saved under its real name, or "#n" when it has none."""
        for i, name in enumerate(self.computers()):
            if key == (name or f"#{i + 1}"):
                return i
        return None

    def can_go(self, host):
        """Some device marked to go is here and knows that computer."""
        return any(d.status["connected"] and d.status["id"] not in self.s["stay"]
                   and self.channel(d, host) not in (None, d.status["host"]) for d in self.visible())

    def go_by_edge(self, host):
        logging.info("edge: %s", self.switch_pc(host))

    # --- other Logitech devices ----------------------------------------------------
    def watch_devices(self):
        while True:
            try:
                for found in scan(set(self.places)):
                    self.device_found.emit(found)
            except RuntimeError:
                return      # the app is closing
            except OSError:
                logging.exception("device scan failed")
            time.sleep(10)

    def add_device(self, place, opener=None):
        if place in self.places:
            return
        self.places.append(place)
        d = self.device_class(len(self.devices), self.callbacks, opener=opener, path=place[0], slot=place[1])
        self.devices.append(d)
        d.start()

    def visible(self):
        """Known models, plus found devices once they identified themselves, each only once."""
        out, ids = [], set()
        for d in self.devices:
            if d.status["id"] and d.status["id"] not in ids:
                ids.add(d.status["id"])
                out.append(d)
        return out

    def status(self):
        pcs = self.computers()       # pcs: names to show; real: names the devices report
        return dict(opts=self.options_open, active=self.active, real=pcs,
                    monitors=edges.describe(self.edge.monitors),
                    pcs=[self.pc_label(i) for i in range(len(pcs))],
                    dev=[{**d.status, "options": self.ui_options(d), "index": self.devices.index(d),
                          "channels": [self.channel(d, i) for i in range(len(pcs))]} for d in self.visible()])


class Bridge(QObject):
    """What the window's page can call."""
    status = Signal(str)
    paused = Signal(bool)

    def __init__(self, core):
        super().__init__()
        self.core = core
        core.changed.connect(lambda: self.status.emit(json.dumps(core.status())))
        core.paused.connect(self.paused)

    @Slot(result=str)
    def load(self):
        return json.dumps(dict(settings=self.core.s, status=self.core.status(),
                               actions={k: a[:3] for k, a in actions.ACTIONS.items()}))

    @Slot(str)
    def save(self, text):
        core = self.core
        new, was_on = json.loads(text), core.s["on"]
        core.s = new
        core.active = min(core.active, len(new["profiles"]) - 1)
        core.front = None        # profiles may have changed: look again
        save_settings(new)
        core.refresh()
        if new["on"] != was_on:
            core.paused.emit(new["on"])
        core.changed.emit()

    @Slot(int, int, result=str)
    def switchPc(self, host, dev):
        return self.core.switch_pc(host, dev)

    @Slot(str)
    def tryNotice(self, cfg):
        """Show the notice as it is set in the window, without moving anything."""
        core = self.core
        others = [i for i in range(len(core.computers())) if core.can_go(i)]
        core.notice.tell(dict(state="ok", title=core.pc_label(others[0]) if others else "Outro PC",
                              detail="Mouse e teclado", go=["mouse", "keyboard"], stay=[]),
                         {**notice.DEFAULTS, **json.loads(cfg)}, test=True)

    @Slot(result=str)
    def openApps(self):
        return json.dumps(open_windows())

    @Slot(result=str)
    def closeOptions(self):
        ours = [p for p in psutil.process_iter(["name"])
                if (p.info["name"] or "").lower().startswith(("logioptionsplus", "logipluginservice"))]
        killed = []
        for p in ours:
            try:
                p.kill()
                killed.append(p)
            except psutil.Error:     # its updater is a system service: harmless, leave it
                pass
        psutil.wait_procs(killed, timeout=2)
        found = options_running()
        self.core.on_options(found)
        return "O Options+ não deixou fechar." if found else "Options+ fechado. O logite assumiu."


class HotKeys(QAbstractNativeEventFilter):
    """Ctrl+Alt+1/2/3 move the devices to another computer, from any program."""

    def __init__(self, core):
        super().__init__()
        self.core = core
        for i in range(3):
            if not user32.RegisterHotKey(None, i + 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("1") + i):
                logging.warning("Ctrl+Alt+%d is taken by another program", i + 1)

    def nativeEventFilter(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if (msg.message == WM_HOTKEY and 1 <= msg.wParam <= 3
                and self.core.s["on"]):
            self.core.send_all(msg.wParam - 1)
        return False, 0


def app_icon():
    return QIcon(os.path.join(HERE, "logite.ico"))


def make_window(bridge):
    view = QWebEngineView()
    view.setContextMenuPolicy(Qt.NoContextMenu)
    view.page().setBackgroundColor(QColor("#0e0d12"))
    channel = QWebChannel(view.page())
    channel.registerObject("logite", bridge)
    view.page().setWebChannel(channel)
    view.load(QUrl.fromLocalFile(os.path.join(HERE, "ui", "index.html")))
    window = Window(view)
    window.setWindowTitle("logite")
    window.resize(1260, 900)
    return window


def tell_running(word):
    """Pass "show", "hidden" or "quit" to a logite that is already running. False if there is none.
    After "quit" it waits for the other one to end, which gives the buttons back to the devices."""
    other = QLocalSocket()
    other.connectToServer("logite")
    if not other.waitForConnected(300):
        return False
    other.write(word.encode())
    other.flush()
    # It must answer: one that was just killed can still accept the connection for a moment.
    if not other.waitForReadyRead(2000):
        return False
    if word == "quit":
        try:
            psutil.Process(int(bytes(other.readAll()))).wait(15)
        except (psutil.Error, ValueError):
            pass
    return True


def start_log():
    """Keep the log of the last run as logite.old.log: after a crash, that is the one that matters."""
    path = os.path.join(DATA, "logite.log")
    try:
        os.replace(path, os.path.join(DATA, "logite.old.log"))
    except OSError:
        pass        # first run
    logging.basicConfig(filename=path, filemode="w", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    sys.excepthook = lambda *e: logging.error("crash", exc_info=e)
    faulthandler.enable(logging.getLogger().handlers[0].stream)     # crashes Python cannot catch
    with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
        logging.info("logite %s started", f.read().strip())


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("logite")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())

    ask = "quit" if "--quit" in sys.argv else "hidden" if "--hidden" in sys.argv else "show"
    if tell_running(ask) or ask == "quit":
        return
    start_log()     # only now: a second start must not touch the log of the one running
    server = QLocalServer()
    server.removeServer("logite")
    server.listen("logite")

    core = Core(load_settings())
    bridge = Bridge(core)
    window = None

    def show():
        nonlocal window
        window = window or make_window(bridge)
        window.bring()


    def second_start():
        caller = server.nextPendingConnection()
        caller.waitForReadyRead(500)
        word = bytes(caller.readAll()).decode()
        caller.write(str(os.getpid()).encode())
        caller.waitForBytesWritten(500)
        caller.disconnectFromServer()
        if word == "quit":
            QTimer.singleShot(0, lambda: app.exit(0))
        elif word != "hidden":
            show()

    server.newConnection.connect(second_start)
    menu = QMenu()
    menu.addAction("Abrir o logite", show)
    pause = menu.addAction("Pausar", lambda: core.set_on(not core.s["on"]))
    core.paused.connect(lambda on: pause.setText("Pausar" if on else "Ligar"))
    pause.setText("Pausar" if core.s["on"] else "Ligar")
    login = menu.addAction("Abrir com o Windows")
    login.setCheckable(True)
    login.triggered.connect(autostart.enable)
    menu.aboutToShow.connect(lambda: login.setChecked(autostart.enabled()))
    menu.addSeparator()
    menu.addAction("Sair", lambda: app.exit(0))     # quit() would stop at the window, which only hides
    tray = QSystemTrayIcon(app_icon())
    tray.setToolTip("logite")
    tray.setContextMenu(menu)
    tray.activated.connect(lambda why: show() if why == QSystemTrayIcon.Trigger else None)
    tray.show()
    hot = HotKeys(core)
    app.installNativeEventFilter(hot)

    core.start()
    if "--hidden" not in sys.argv:
        show()
    app.exec()
    tray.hide()
    core.stop()


if __name__ == "__main__":
    main()

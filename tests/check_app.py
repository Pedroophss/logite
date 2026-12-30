"""Checks with a fake HID device, cursor, keys and monitors. Hooks never start and actions are only
recorded, so nothing touches the real mouse or keyboard.

    python tests/check_app.py core .              devices, ring, profiles, border switching
    python tests/check_app.py ui . tests/out      the window; also saves pictures as tests/out_*.png
"""
import sys, os, json, time, tempfile, struct, collections, threading
mode, src = sys.argv[1], sys.argv[2]
sys.path.insert(0, src)
import devices, actions
bad = 0
def check(n, ok, info=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", n, info if not ok else "")

class Fake:
    """Answers like the probed hardware."""
    def __init__(s, pid, slot=None):
        s.x = pid == 0xE; s.mouse = pid == 0xB034; s.q = collections.deque(); s.sets = []; s.dead = False; s.closed = False
        ids = ([0x1D4B, 0x1004, 0x1B04, 0x1814, 0x1815, 0x2201, 0x2110, 0x2121, 0x2150] if s.mouse
               else [0x1D4B, 0x1000, 0x1B04, 0x1814, 0x1815, 0x1982, 0x40A3])
        if s.x: ids = [0x0003, 0x0005, 0x1004, 0x1814, 0x1815]
        s.f = {k: i + 2 for i, k in enumerate(ids)}; s.r = {v: k for k, v in s.f.items()}
        s.taken = {0x53, 0xC4} if s.mouse else {0xE5, 0xEA}; s.wheel = 1; s.ss = [2, 12, 10]; s.dev = slot or (0xFF if s.mouse else 1); s.host = 1; s.names = [b"CASA1", b"NOTE2", b""] if not s.x else [b"NOTE2", b"", b"CASA1"]
    def close(s): s.closed = True
    def read(s, n, ms):
        if s.dead: raise OSError("read error")
        if s.q: return list(s.q.popleft())
        time.sleep(.002); return []
    def push(s, feat, fn, *d): s.q.append(bytes([0x11, s.dev, s.f[feat], fn << 4, *d]).ljust(20, b"\0"))
    def write(s, b):
        if s.dead: return -1
        if b[1] != s.dev: return 20
        fi, fn, a = b[2], b[3] >> 4, b[4:]
        def ok(*d): s.q.append(bytes([0x11, s.dev, fi, b[3], *d]).ljust(20, b"\0"))
        if fi == 0: return ok(s.f.get(a[0] << 8 | a[1], 0), 0, 0) or 20 if fn == 0 else ok(4, 5, a[2]) or 20
        f = s.r[fi]
        get = {(0x1004, 1): (70, 8), (0x1000, 0): (100, 50), (0x1814, 0): (3, 0 if s.x else 1), (0x0003, 0): (3, 1, 2, 3, 4), (0x0005, 0): (9,), (0x0005, 1): tuple(b"MX Anyw 3"), (0x0005, 2): (3,), (0x2201, 2): (0, 3, 0xE8), (0x2121, 1): (0,), (0x1982, 0): (1, 5, 5), (0x40A3, 0): (255, 1, 1, 1)}
        if (f, fn) in get: ok(*get[f, fn])
        elif (f, fn) == (0x2110, 0): ok(*s.ss)
        elif (f, fn) == (0x1B04, 2): ok(a[0], a[1], int((a[0] << 8 | a[1]) in s.taken))
        elif (f, fn) == (0x2150, 1): ok(s.wheel)
        elif (f, fn) == (0x1815, 1): ok(a[0], int(bool(s.names[a[0]])), 0, 0, len(s.names[a[0]]), 24)
        elif (f, fn) == (0x1815, 3): ok(a[0], a[1], *s.names[a[0]][a[1]:])
        else:
            s.sets.append((f, fn, bytes(a[:8])))
            if f == 0x1814: return 20      # switching host: no answer
            if f == 0x2150: s.wheel = a[0]
            if f == 0x1B04: (s.taken.add if a[2] & 1 else s.taken.discard)(a[0] << 8 | a[1])
            if f == 0x2110:
                s.ss[0] = a[0]
                if a[1]: s.ss[1] = a[1]
            ok()
        return 20
fakes = {}
def opener(pid):
    fakes[pid] = Fake(pid); return fakes[pid]
class FakeDevice(devices.Device):
    def __init__(s, i, cb, opener=None, path=None, slot=None):
        pid = devices.MODELS[i]["pid"] if path is None else None
        s.at_hand = False
        super().__init__(i, cb, opener or (lambda: globals()["opener"](pid)), path, slot)
        s.linked = lambda: s.at_hand
M, KB = 0xB034, 0xB35B

class SlowHid:
    """Notices two threads inside hidapi's searching or opening at once, which corrupts its memory."""
    inside = clashes = calls = 0
    def busy(s, *_):
        s.calls += 1; s.inside += 1; s.clashes += s.inside > 1; time.sleep(.003); s.inside -= 1
    def enumerate(s, vendor, pid):
        s.busy(); return [dict(path=b"x", usage_page=devices.USAGE_PAGE, usage=1, product_id=pid or 1)]
    def device(s):
        class D:
            def open_path(d, path): s.busy(); raise OSError("open failed")
        return D()
real_hid, devices.hid = devices.hid, SlowHid()
def search(find):
    for _ in range(10):
        try: find()
        except OSError: pass
searches = [threading.Thread(target=search, args=(f,)) for f in (lambda: devices.open_hid(1), lambda: devices.open_hid(2), lambda: list(devices.scan(set())), lambda: devices.open_path(b"x"))]
for t in searches: t.start()
for t in searches: t.join()
check("device searches never overlap", devices.hid.clashes == 0 and devices.hid.calls == 70, (devices.hid.clashes, devices.hid.calls))
devices.hid = real_hid
def cids(*c): return struct.pack(">4H", *(list(c) + [0] * 4)[:4])

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen") if mode == "core" else None
import logite, ring as ringmod
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
tmp = tempfile.mkdtemp(); logite.SETTINGS = tmp + "/settings.json"
class Cur:
    p = QPoint(400, 400)
    pos = classmethod(lambda c: QPoint(c.p)); setPos = classmethod(lambda c, x, y: setattr(c, "p", QPoint(x, y)))
ringmod.QCursor = Cur
app = QApplication([sys.argv[0]])
did = []; actions.run = did.append; actions.turn = lambda a, d: did.append((a, d))
import edges
from edges import Monitor
TWO = [Monitor("A", -1600, 0, 1600, 900, False), Monitor("B", 0, 0, 1600, 900, True)]
edges.EdgeWatch.read_monitors = staticmethod(lambda: list(TWO))
class In: at, down, full, now = (500, 400), set(), False, 0.0
edges.EdgeWatch.cursor = staticmethod(lambda: In.at); edges.EdgeWatch.down = staticmethod(lambda vk: vk in In.down)
edges.EdgeWatch.full = staticmethod(lambda: In.full); edges.EdgeWatch.clock = staticmethod(lambda: In.now)
import notice
class Seen: sounds, full = 0, False
notice.Notice.full = staticmethod(lambda: Seen.full); notice.Notice.animated = staticmethod(lambda: True)
notice.Notice.sound = staticmethod(lambda: setattr(Seen, "sounds", Seen.sounds + 1)); notice.Notice.cursor = staticmethod(lambda: QPoint(10, 10))
fresh = logite.default_settings()
check("border switching starts off", fresh["edge"]["on"] is False)
check("starts with only the general profile", [p["name"] for p in fresh["profiles"]] == ["Todos os apps"])
fresh["profiles"] += [dict(name=n, exe=e, icon="app", color="#c8dcff", map=[{}, {}]) for n, e in (("Chrome", "chrome.exe"), ("Edge", "msedge.exe"), ("Visual Studio", "devenv.exe"))]
core = logite.Core(fresh, FakeDevice)
for d in core.devices: d.start()
def wait(ms):   # sleeping releases the GIL, as the real event loop does
    end = time.perf_counter() + ms / 1000
    while time.perf_counter() < end:
        app.processEvents(); time.sleep(.002)
wait(1500)
mouse = lambda: fakes[M]
def new_sets(f):
    r = list(f.sets); f.sets.clear(); return r
def press(cid, f=None):
    f = f or mouse(); f.push(0x1B04, 0, *cids(cid)); wait(80); f.push(0x1B04, 0, *cids()); wait(80)

if mode == "core":
    st = core.status()
    check("connect, battery, names", st["dev"][0]["connected"] and st["dev"][1]["battery"] == 100 and st["dev"][0]["battery"] == 70 and st["dev"][0]["hosts"][1] == {"paired": True, "name": "NOTE2"} and not st["dev"][0]["hosts"][2]["paired"], st)
    check("reads options", st["dev"][0]["options"] == {"dpi": 1000, "inv": False, "smart": True, "sens": 24} and st["dev"][1]["options"] == {"fn": False, "light": True}, st)
    check("writes nothing while Options+ is open", not mouse().sets and not fakes[KB].sets)
    check("side button fallback", core.hooks.side_buttons == {"fwd"})
    core.on_options(False); wait(200)
    s = new_sets(mouse())
    check("frees what Options+ left taken", mouse().taken == {0x56, 0xC3} and not fakes[KB].taken and len(new_sets(fakes[KB])) == 2, (mouse().taken, fakes[KB].taken))
    s = [x for x in s if x[2][1:3] not in (bytes([0x53, 0x22]), bytes([0xC4, 0x22]))]
    check("takes only changed controls", s == [(0x1B04, 3, bytes([0, 0x56, 0x23, 0, 0, 0, 0, 0])), (0x1B04, 3, bytes([0, 0xC3, 0x33, 0, 0, 0, 0, 0]))], s)
    check("keyboard untouched by default", not fakes[KB].sets and core.hooks.side_buttons == set())
    # ring
    mouse().push(0x1B04, 0, *cids(0x56)); wait(120); check("ring opens", core.ring.is_open)
    Cur.p = QPoint(480, 400); wait(60); mouse().push(0x1B04, 0, *cids()); wait(250)
    check("ring runs its option", did == ["dn"] and not core.ring.isVisible(), did); did.clear(); Cur.p = QPoint(400, 400)
    # gestures
    for (dx, dy), want in {(0, -60): "view", (0, 60): "desk", (-60, 5): "dp", (60, 5): "dn"}.items():
        mouse().push(0x1B04, 0, *cids(0xC3))
        for _ in range(5): mouse().push(0x1B04, 1, *struct.pack(">2h", dx, dy))
        mouse().push(0x1B04, 0, *cids()); wait(150)
        check("gesture " + want, did == [want], did); did.clear()
    press(0xC3); check("gesture button alone does nothing", not did)
    # thumb wheel: 17 units per step at 50%
    for _ in range(4): mouse().push(0x2150, 0, *struct.pack(">h", 10))
    wait(100); check("wheel steps", did == [("tabs", 1)] * 2, did); did.clear()
    mouse().push(0x2150, 0, *struct.pack(">h", -20)); wait(100); check("wheel back", did == [("tabs", -1)], did); did.clear()
    # profile per app
    core.s["profiles"][1]["map"] = [{"2": "ntab", "4": "key:Ctrl + K"}, {"4": "rel"}]
    core.set_front("chrome.exe"); wait(150)
    s, k = new_sets(mouse()), new_sets(fakes[KB])
    check("profile takes extra controls", s == [(0x1B04, 3, bytes([0, 0x53, 0x23, 0, 0, 0, 0, 0]))] and k == [(0x1B04, 3, bytes([0, 0x6E, 3, 0, 0, 0, 0, 0]))], (s, k))
    press(0x56); press(0x53); press(0x6E, fakes[KB]); check("profile actions", did == ["ntab", "key:Ctrl + K", "rel"], did); did.clear()
    core.set_front("notepad.exe"); wait(150)
    s, k = new_sets(mouse()), new_sets(fakes[KB])
    check("leaving gives controls back", [x[2][1:3] for x in s] == [bytes([0x53, 0x22])] and [x[2][1:3] for x in k] == [bytes([0x6E, 2])], (s, k))
    # options
    core.s["o"] = dict(dpi=1600, sens=40, inv=True, fn=True, light=False); core.refresh(); wait(200)
    s, k = new_sets(mouse()), new_sets(fakes[KB])
    check("options written", (0x2201, 3, bytes([0, 6, 0x40, 0, 0, 0, 0, 0])) in s and (0x2110, 1, bytes([2, 20, 20, 0, 0, 0, 0, 0])) in s and any(x[0] == 0x2121 and x[2][0] == 4 for x in s) and any(x[0] == 0x40A3 and x[2][:2] == b"\xff\0" for x in k) and any(x[0] == 0x1982 and x[2][:3] == b"\0\5\xff" for x in k), (s, k))
    core.do("shift"); wait(120); check("wheel mode toggles", mouse().ss[0] == 1); core.do("shift"); wait(120); check("and back, keeping force", mouse().ss == [2, 20, 10], mouse().ss)
    new_sets(mouse())
    # reconnect without a new handle, then with one
    mouse().push(0x1D4B, 0, 1, 1, 1); wait(300); check("reapplies after waking", len(new_sets(mouse())) >= 5)
    old = mouse(); old.push(0x1B04, 0, *cids(0x56)); wait(100); old.dead = True; wait(300)
    check("lost: closes, releases the held button", not core.status()["dev"][0]["connected"] and not core.held and old.closed)
    check("lost device cannot be sent alone", "Nenhum" in core.switch_pc(0, 0))
    wait(2300); check("comes back by itself", core.status()["dev"][0]["connected"] and mouse() is not old and len(mouse().sets) >= 5)
    if core.ring.is_open: core.ring.on_event("cancel")
    # connected to Windows, but not answering
    d0 = core.devices[0]; devices.SILENT = 2.5; working = opener
    def silent(pid):
        f = working(pid)
        if pid == M: f.dev = 0x77      # hears nothing that is meant for it
        return f
    check("a device that is away is not a problem", not d0.status["mute"] and not core.notice.isVisible())
    d0.at_hand = True; opener = silent; Seen.full = True; mouse().dead = True; wait(1500); check("no alarm at once", not d0.status["mute"])
    wait(7000); check("notices the silence", d0.status["mute"] and not d0.status["connected"]); check("holds the alarm over a full-screen app", not core.notice.isVisible())
    Seen.full = False; core.warn_silent(); check("then raises it", core.notice.isVisible() and core.notice.what["state"] == "mute" and core.notice.what["title"] == "Mouse sem resposta" and core.notice.length == 6, core.notice.what)
    core.notice.timer.stop(); core.notice.hide(); wait(4500); core.warn_silent(); check("only once", not core.notice.isVisible())
    d0.at_hand = False; wait(4500); check("gone from Windows: no longer a problem", not d0.status["mute"] and not core.warned)
    d0.at_hand = True; core.s["notice"]["mute"] = False; wait(9000); check("alarm can be turned off", d0.status["mute"] and not core.notice.isVisible()); core.s["notice"]["mute"] = True
    opener = working; wait(5000); check("answers again", d0.status["connected"] and not d0.status["mute"] and not core.warned); d0.at_hand = False
    boom = d0.event; d0.event = lambda r: 1 / 0; mouse().push(0x1D4B, 0, 1, 1, 1); wait(200); d0.event = boom; wait(2600); check("survives an unexpected error", d0.is_alive() and d0.status["connected"])
    # pause / Options+ back / switch
    new_sets(mouse()); core.set_on(False); wait(150); check("pause gives all back", {x[2][1:3] for x in new_sets(mouse()) if x[0] == 0x1B04} == {bytes([0x56, 0x22]), bytes([0xC3, 0x22])})
    core.set_on(True); wait(150); new_sets(mouse())
    core.on_options(True); wait(150); check("steps aside silently", not new_sets(mouse()))
    core.on_options(False); wait(200); check("takes over again", len(new_sets(mouse())) >= 5)
    N = core.notice; core.do("pc2"); check("ring action refuses empty PC", N.isVisible() and N.what["state"] == "no" and "Sem pareamento" in N.what["detail"] and not new_sets(mouse()), N.what)
    core.do("pc1"); check("notice: same PC", (N.what["state"], N.what["title"], N.what["stay"]) == ("here", "NOTE2", ["mouse", "keyboard"]), N.what)
    core.s["notice"]["secs"] = 1.5; core.do("pc2"); wait(1800); check("notice ends by itself", not N.isVisible() and not N.timer.isActive())
    core.s["notice"]["on"] = False; core.do("pc2"); check("notice can be turned off", not N.isVisible()); core.s["notice"]["on"] = True
    Seen.full = True; core.do("pc2"); check("no notice over a full-screen app", not N.isVisible()); Seen.full = False; check("silent by default", Seen.sounds == 0)
    core.s["notice"]["sound"] = True; core.do("pc2"); check("sound", Seen.sounds == 1); core.s["notice"].update(sound=False, secs=2.5)
    from PySide6.QtCore import QRect
    area, inside = QRect(-1600, 0, 1600, 860), []
    for pos in ("tl", "tc", "tr", "mid", "bl", "bc", "br"): N.place(area, pos); inside.append(N.geometry().adjusted(32, 32, -32, -32))
    check("every place is inside its monitor", all(area.contains(r) for r in inside) and len({(r.x(), r.y()) for r in inside}) == 7 and inside[-1].right() == area.right() - 16 and inside[-1].bottom() == area.bottom() - 16, inside)
    D = lambda k, n: type("D", (), dict(status=dict(kind=k, name=n)))
    check("names what went", [core.kinds([D("mouse", "A"), D("keyboard", "B")]), core.kinds([D("keyboard", "B")]), core.kinds([D("mouse", "A"), D("mouse", "C"), D("keyboard", "B")]), core.kinds([D("other", "X")])] == ["Mouse e teclado", "Teclado", "A, C e B", "X"])
    core.devices[1].status["hosts"][0]["paired"] = False; r = core.move(0); wait(150); check("notice: only one went", (r["state"], r["title"], r["detail"], r["go"], r["stay"]) == ("part", "CASA1", "Só o mouse. Teclado sem pareamento", ["mouse"], ["keyboard"]), r); wait(2300); core.devices[1].status["hosts"][0]["paired"] = True; new_sets(mouse()); core.refresh()
    check("empty channel refused", "Sem pareamento" in core.switch_pc(2)); check("same PC", core.switch_pc(1) == "Já está no NOTE2")
    # ---- border switching: geometry
    O = lambda ms, i, s: edges.outer(ms[i], s, ms)
    check("shared border is not free", O(TWO, 0, "right") == [] and O(TWO, 1, "left") == [] and O(TWO, 0, "left") == [(0, 900)] and O(TWO, 1, "top") == [(0, 1600)])
    odd = [Monitor("A", 0, 0, 1920, 1080, True), Monitor("B", 1920, 300, 1280, 1024, False), Monitor("C", 200, -900, 1000, 900, False)]
    check("partly shared borders", O(odd, 0, "right") == [(0, 300)] and O(odd, 1, "left") == [(1080, 1324)] and O(odd, 0, "top") == [(0, 200), (1200, 1920)] and O(odd, 2, "bottom") == [], (O(odd, 0, "right"), O(odd, 1, "left"), O(odd, 0, "top")))
    check("free corners", [c for c in edges.CORNERS if edges.corner_free(TWO[0], c, TWO)] == ["tl", "bl"] and [c for c in edges.CORNERS if edges.corner_free(odd[0], c, odd)] == ["tl", "tr", "bl"] and [c for c in edges.CORNERS if edges.corner_free(odd[1], c, odd)] == ["tr", "bl", "br"], [c for c in edges.CORNERS if edges.corner_free(odd[1], c, odd)])
    cfg = dict(core.s["edge"], sides=dict(left="CASA1", right="CASA1"))
    F = lambda x, y, c=cfg, m=TWO: getattr(edges.find(x, y, c, m), "zone", None)
    check("sides", [F(-1600, 5), F(1599, 899), F(-1, 400), F(0, 400), F(-1599, 400), F(300, 0)] == ["left", "right", None, None, None, None])
    cc = dict(cfg, kind="corners", corner_size=40, corners=dict(tl="CASA1", tr="CASA1"))
    check("corners", [F(-1600, 30, cc), F(-1570, 0, cc), F(-1570, 20, cc), F(-1600, 60, cc), F(0, 0, cc), F(1599, 0, cc), F(-1, 0, cc)] == ["tl", "tl", None, None, None, "tr", None])
    sp = dict(cfg, kind="spot", spots=[dict(mon="B", side="right", pos=.5, r=100, pc="CASA1"), dict(mon="A", side="right", pos=.5, r=100, pc="CASA1"), dict(mon="gone", side="top", pos=.5, r=100, pc="CASA1"), dict(mon="A", side="top", pos=1.0, r=100, pc="CASA1")])
    check("semicircle", [F(1599, 450, sp), F(1520, 450, sp), F(1520, 380, sp), F(1490, 450, sp), F(-10, 450, sp), F(-5, 60, sp), F(5, 60, sp)] == ["spot0", "spot0", None, None, None, "spot3", None], [F(1599, 450, sp), F(1520, 450, sp), F(1520, 380, sp), F(1490, 450, sp), F(-10, 450, sp), F(-5, 60, sp), F(5, 60, sp)])
    # ---- border switching: behaviour
    w = core.edge; went = []; core.go_by_edge = went.append; E = core.s["edge"] = dict(cfg, on=True, mode="invisible", wait_on=True, wait=300)
    def go(x, y, ms=0): In.at = (x, y); In.now += ms / 1000; w.tick()
    go(-1600, 400); go(-1600, 400, 1000); check("already at the border: nothing until it leaves", went == [])
    go(-900, 400); go(-1600, 400); go(-1600, 400, 250); check("waits", went == []); go(-1600, 420, 60); check("then goes, without a light", went == [0] and not w.glow.isVisible(), went)
    go(-1600, 420, 5000); check("only once until it leaves", went == [0]); went.clear()
    go(-900, 400); go(-1600, 400); go(-1600, 400, 200); go(-1500, 400, 10); go(-1600, 400, 10); go(-1600, 400, 250); check("backing off restarts the wait", went == []); go(-900, 400)
    In.down = {1}; go(-1600, 400); go(-1600, 400, 900); check("not while dragging", went == []); In.down = set(); go(-1600, 400, 10); check("dragging then letting go still waits", went == []); go(-900, 400)
    In.full = True; go(-1600, 400); go(-1600, 400, 900); check("not over a full-screen app", went == []); In.full = False; go(-900, 400)
    E["wait_on"] = False; go(-1600, 400, 10); check("no wait: at once", went == [0]); went.clear(); go(-900, 400)
    E["mode"] = "key"; E["key_light"] = False; E["wait_on"] = True; go(-1600, 400); go(-1600, 400, 900); check("needs the shortcut", went == [])
    In.down = {0x11}; go(-1600, 400, 10); check("needs all of it", went == []); In.down = {0x11, 0x12}; go(-1600, 400, 10); check("cursor there, then keys: at once, no light", went == [0] and not w.glow.isVisible()); went.clear()
    In.down = set(); go(-900, 400); In.down = {0x11, 0x12}; go(-900, 400); go(-1600, 400, 10); check("keys, then cursor: at once", went == [0]); went.clear(); In.down = set(); go(-900, 400)
    # the same mode with its light: a reminder on arrival, the full light when it goes
    E["key_light"] = True; go(-1600, 400); go(-1600, 400, 300); check("reminds the shortcut on arrival", went == [] and w.glow.isVisible() and w.glow.text == "Ctrl + Alt: CASA1" and w.glow.t == .35, (w.glow.text, w.glow.t))
    go(-1600, 400, 3000); wait(400); check("reminder ends if the cursor rests there", not w.glow.isVisible() and went == []); go(-1600, 400, 100); check("and does not blink back", not w.glow.isVisible())
    In.down = {0x11, 0x12}; go(-1600, 400, 10); check("goes with the full light", went == [0] and w.glow.isVisible() and w.glow.t == 1.0 and w.glow.text == "CASA1", (went, w.glow.text)); went.clear(); In.down = set(); go(-900, 400, 10); wait(1300)
    go(-1600, 400, 10); go(-1600, 400, 100); go(-900, 400, 10); wait(400); check("reminder ends on leaving", not w.glow.isVisible() and went == [])
    In.down = {1}; go(-1600, 400, 10); check("no reminder while dragging", not w.glow.isVisible()); In.down = set(); go(-900, 400)
    E["mode"] = "visible"; go(-1600, 400); go(-1600, 400, 150); check("light grows", w.glow.isVisible() and .4 < w.glow.t < .6 and w.glow.text == "CASA1", (w.glow.t, w.glow.text)); go(-900, 400, 10); wait(400); check("and goes away if it backs off", not w.glow.isVisible() and went == [])
    go(-1600, 400); go(-1600, 400, 400); check("goes with the light on", went == [0] and w.glow.t == 1.0); wait(1300); check("light ends", not w.glow.isVisible()); went.clear(); go(-900, 400)
    E["sides"] = dict(left="NOTE2", right="NAOEXISTE"); go(-1600, 400); go(-1600, 400, 900); go(-900, 400); go(1599, 400); go(1599, 400, 900); check("never to this PC or an unknown one", went == [] and not w.glow.isVisible()); go(-900, 400)
    E["sides"] = dict(left="CASA1"); core.s["stay"] = ["m0", "m1"]; go(-1600, 400); go(-1600, 400, 900); check("nothing marked to go: stays quiet", went == []); core.s["stay"] = []; go(-900, 400)
    core.s["on"] = False; go(-1600, 400); go(-1600, 400, 900); core.s["on"] = True; check("paused app does nothing", went == []); go(-900, 400)
    core.s["names"] = {"CASA1": "MacBook"}; go(-1600, 400); go(-1600, 400, 900); check("nickname in the light, same computer", went == [0] and w.glow.text == "MacBook"); core.s["names"] = {}; wait(1300); go(-900, 400)
    del core.go_by_edge; new_sets(mouse()); new_sets(fakes[KB]); go(-1600, 400); go(-1600, 400, 400); wait(150); check("really sends both", mouse().sets[-1][:2] == (0x1814, 1) and fakes[KB].sets[-1][:2] == (0x1814, 1)); go(-900, 400); E["on"] = False; wait(2300); core.refresh(); wait(200)
    old = dict(core.s); old["edge"] = dict(on=True); old["notice"] = dict(pos="tc"); logite.save_settings(old); check("older settings gain the new fields", logite.load_settings()["edge"]["wait"] == 300 and logite.load_settings()["edge"]["on"] and logite.load_settings()["notice"] == dict(notice.DEFAULTS, pos="tc"))
    # a third device behind a receiver, whose channels are in another order
    rx = Fake(0xE, 2); core.add_device((b"rx", 2), lambda: rx); wait(400)
    x = core.status()["dev"][2]
    check("finds another device", x["name"] == "MX Anyw 3" and x["id"] == "01020304" and x["kind"] == "mouse" and x["battery"] == 70 and x["channels"] == [2, 0, None], x)
    rx.q.append(bytes([0x11, 3, rx.f[0x1004], 0x1B, 5] + [0] * 15)); core.devices[2].commands.put(("x", None)); wait(60)
    core.add_device((b"other", 1), lambda: Fake(0xE, 1)); wait(400); check("same device twice shows once", len(core.status()["dev"]) == 3)
    core.devices[2].status["hosts"][1] = dict(paired=True, name="TABLET"); check("extra PC takes the free place", core.computers() == ["CASA1", "NOTE2", "TABLET"], core.computers()); core.devices[2].status["hosts"][0] = dict(paired=True, name="QUARTO"); check("or a fourth", len(core.computers()) == 4); core.devices[2].read_hosts_pending = None; core.devices[2].status["hosts"] = [dict(paired=True, name="NOTE2"), dict(paired=False, name=""), dict(paired=True, name="CASA1")]
    check("nothing written to it", not rx.sets)
    core.s["stay"] = ["m1"]; mine, kb = mouse(), fakes[KB]; new_sets(kb)
    msg = core.switch_pc(0); wait(150)
    check("each goes to the same PC by its own channel", rx.sets[-1] == (0x1814, 1, bytes([2] + [0] * 7)) and mine.sets[-1] == (0x1814, 1, bytes(8)), (rx.sets, mine.sets[-1:]))
    check("one marked to stay stays", not kb.sets and "MX Keys" not in msg, msg)
    check("shows as gone at once", not core.status()["dev"][0]["connected"])
    wait(2300); core.s["stay"] = []; new_sets(mouse())
    core.devices[2].stop(); core.devices[3].stop()
    core.do("pc0"); check("notice: both went", (N.what["state"], N.what["title"], N.what["detail"], N.what["go"]) == ("ok", "CASA1", "MX Master 3S, MX Keys e MX Anyw 3", ["mouse", "keyboard", "mouse"]), N.what); wait(150)
    check("switches both", mouse().sets[-1][:2] == (0x1814, 1) and mouse().sets[-1][2][0] == 0 and fakes[KB].sets[-1][:2] == (0x1814, 1))
    new_sets(mouse())
    wait(2300); new_sets(mouse())
    for d in core.devices: d.stop()
    for d in core.devices: d.join(3)
    check("quit gives buttons back", any(x[0] == 0x2150 and x[2][0] == 0 for x in mouse().sets) and mouse().closed)
    logite.save_settings(core.s); check("settings round trip", logite.load_settings() == core.s)
    open(logite.SETTINGS, "w").write("{oops"); check("broken settings recover", logite.load_settings()["on"] and os.path.exists(logite.SETTINGS + ".bad"))
    K = actions.K
    check("shortcut parser", actions.parse_shortcut("Ctrl + Shift + K") == (K.ctrl, K.shift, "k") and actions.parse_shortcut("Ctrl + +") == (K.ctrl, "+") and actions.parse_shortcut("F5") == (K.f5,) and actions.parse_shortcut("Dead") is None)
else:
    out = sys.argv[3]
    from PySide6.QtGui import QPixmap, QPainter, QColor
    from styles import STYLES
    core.options_open = True
    bridge = logite.Bridge(core); w = logite.make_window(bridge)
    logs = []
    w.view.page().javaScriptConsoleMessage = lambda *a: logs.append(a[1:3])
    from PySide6.QtCore import Qt
    w.setAttribute(Qt.WA_ShowWithoutActivating); w.move(-3000, 100); w.show()
    def js(code):
        r = []; w.view.page().runJavaScript(code, r.append)
        for _ in range(100):
            if r: return r[0]
            wait(20)
        return "TIMEOUT"
    for _ in range(100):
        if js("document.body.dataset.ready||''") == "1": break
        wait(50)
    q = "document.querySelector"
    js("window.__e=[];addEventListener('error',e=>__e.push(e.message+' @'+e.lineno));addEventListener('unhandledrejection',e=>__e.push(String(e.reason)));1")
    js("setTimeout(()=>{throw Error('probe')});1"); wait(100); check("error trap works", "rror" in js("JSON.stringify(__e.splice(0))"))
    check("page ready with real status", js(f"{q}('nav small').textContent") == "Mouse, 70%", js("document.body.innerText.slice(0,300)"))
    ic = logite.app_icon(); check("icon has every size", {s.width() for s in ic.availableSizes()} >= {16, 24, 32, 48, 256}, ic.availableSizes()); check("logo loads", js(f"{q}('.logo').naturalWidth") > 0)
    pi = QPixmap(620, 150); pi.fill(QColor("#20202a")); pq = QPainter(pi); X = 10
    for n in (16, 20, 24, 32, 48, 64, 128): pq.drawPixmap(X, 10, ic.pixmap(n, n)); X += n + 20
    pq.end(); pi.save(out + "_ico.png")
    import ctypes; from ctypes import wintypes as W; u = ctypes.windll.user32; u.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; u.SendMessageW.restype = ctypes.c_ssize_t
    hw = int(w.winId()); rc = W.RECT(); k = w.devicePixelRatioF()
    def at(x, y):
        u.GetWindowRect(W.HWND(hw), ctypes.byref(rc)); return u.SendMessageW(hw, 0x84, 0, ((rc.top + int(y * k)) & 0xFFFF) << 16 | ((rc.left + int(x * k)) & 0xFFFF))
    B = lambda b: (b.geometry().center().x(), b.geometry().center().y())
    u.GetWindowRect(W.HWND(hw), ctypes.byref(rc)); check("client fills the window", abs((rc.right - rc.left) / k - w.width()) < 2 and abs((rc.bottom - rc.top) / k - w.height()) < 2 and w.width() == 1260, (rc.right - rc.left, w.width(), w.height()))
    got = [at(600, 20), at(*B(w.maximize)), at(*B(w.minimize)), at(*B(w.shut)), at(600, 300), at(1, 1), at(w.width() - 2, w.height() - 2), at(600, 1), at(1, 400)]
    check("title bar parts", got == [2, 9, 1, 1, 1, 13, 17, 12, 10], got)
    from PySide6.QtCore import QEvent
    for n, b in (("n", None), ("m", w.minimize), ("x", w.maximize), ("c", w.shut)):
        for z in (w.minimize, w.maximize, w.shut): z.forced = 1 if z is b else 0
        wait(60); w.bar.grab().save(out + f"_b{n}.png")
    for z in (w.minimize, w.maximize, w.shut): z.forced = None
    u.SendMessageW(hw, 0xA1, 9, 0); u.SendMessageW(hw, 0xA2, 9, 0); wait(500)
    mi = edges.MonitorInfo(size=ctypes.sizeof(edges.MonitorInfo)); u.MonitorFromWindow.restype = W.HANDLE; u.GetMonitorInfoW(W.HMONITOR(u.MonitorFromWindow(W.HWND(hw), 2)), ctypes.byref(mi)); cr = W.RECT(); u.GetClientRect(W.HWND(hw), ctypes.byref(cr)); pt = W.POINT(0, 0); u.ClientToScreen(W.HWND(hw), ctypes.byref(pt))
    check("maximizes to the work area exactly", w.isMaximized() and (pt.x, pt.y, cr.right, cr.bottom) == (mi.work.left, mi.work.top, mi.work.right - mi.work.left, mi.work.bottom - mi.work.top), ((pt.x, pt.y, cr.right, cr.bottom), (mi.work.left, mi.work.top, mi.work.right, mi.work.bottom))); w.bar.grab().save(out + "_bz.png")
    w.minimize.click(); wait(400); check("minimizes", w.isMinimized()); w.bring(); wait(400); check("comes back maximized", w.isMaximized() and not w.isMinimized())
    def frame():
        o, i, q = W.RECT(), W.RECT(), W.POINT(0, 0); u.GetWindowRect(W.HWND(hw), ctypes.byref(o)); u.GetClientRect(W.HWND(hw), ctypes.byref(i)); u.ClientToScreen(W.HWND(hw), ctypes.byref(q))
        return (o.left, o.top, o.right, o.bottom, q.x, q.y, i.right, i.bottom, w.width(), w.height(), bool(u.IsZoomed(W.HWND(hw))))
    before = frame(); w.shut.click(); wait(300); check("closing hides it", not u.IsWindowVisible(W.HWND(hw))); w.bring(); wait(400); check("reopened maximized from the tray, same place", u.IsWindowVisible(W.HWND(hw)) and frame() == before, (before, frame()))
    w.minimize.click(); wait(400); w.close(); wait(200); w.bring(); wait(400); check("also after minimize and close", frame() == before, (before, frame()))
    u.SendMessageW(hw, 0xA1, 9, 0); u.SendMessageW(hw, 0xA2, 9, 0); wait(400); check("restores its size", not w.isMaximized() and (w.width(), w.height()) == (1260, 900), (w.width(), w.height())); w.move(-3000, 100); wait(100); before = frame(); w.close(); wait(200); w.bring(); wait(300); check("normal size survives too", frame() == before, (before, frame()))
    check("dots sit on the drawing", js("(()=>{const m=document.querySelector('.mouse svg');return m.querySelectorAll('circle').length+'|'+MOUSE_DOTS.every(([x,y])=>{const p=m.querySelectorAll('path')[1],q=m.createSVGPoint();q.x=x;q.y=y;return p.isPointInFill(q)})})()") == "6|true")
    check("warns about Options+", js(f"!!{q}('.warn')")); wait(300); w.grab().save(out + "_1.png")
    core.on_options(False); wait(200); check("warning goes away", not js(f"!!{q}('.warn')"))
    js(f"{q}('.tag[data-k=\"4\"]').click();{q}('dialog').open&&{q}('[data-a=copy]').click();1"); wait(500)
    check("no side panel, modal instead", js(f"!{q}('aside')&&{q}('dialog').open&&{q}('.rr h2').textContent") == "Copiar"); w.grab(); wait(300); w.grab().save(out + "_k1.png")
    check("change is saved and applied", core.s["profiles"][0]["map"][0] == {"4": "copy"} and any(x[2][1:3] == bytes([0x53, 0x23]) for x in mouse().sets), core.s["profiles"][0])
    js(f"{q}('#undo').click();1"); wait(400); check("undo saved", core.s["profiles"][0]["map"][0] == {})
    js(f"{q}('.mk[data-mk=\"5\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(200)
    check("jump to another button in place", js(f"{q}('.stg h2').textContent+document.querySelectorAll('[data-ge]').length") == "Botão do polegar4"); w.grab(); wait(300); w.grab().save(out + "_k2.png")
    js(f"(()=>{{const e={q}('#ge0');e.value='lock';e.dispatchEvent(new Event('change',{{bubbles:true}}))}})();1"); wait(400); check("gesture saved", core.s["gest"][0] == "lock"); js(f"(()=>{{const e={q}('#ge0');e.value='view';e.dispatchEvent(new Event('change',{{bubbles:true}}))}})();1"); wait(300)
    js(f"{q}('.mk[data-mk=\"3\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(150); check("wheel offers wheel actions only", js("[...document.querySelectorAll('#rl .opt')].map(e=>e.innerText).join()") == "Trocar de aba,Rolar pros lados,Volume,Zoom,Não fazer nada")
    js(f"{q}('.mk[data-mk=\"2\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(150); w.grab(); wait(300); w.grab().save(out + "_k3.png")
    js(f"{q}('.rp [data-rb]').click();1"); wait(150); check("ring editor opens from the button", js(f"!!{q}('.sts')&&!!{q}('.bk')")); js(f"{q}('.bk').click();1"); wait(150); check("and goes back", js(f"{q}('.stg h2').textContent") == "Botão avançar")
    js(f"{q}('#cut').dispatchEvent(new KeyboardEvent('keydown',{{key:'k',ctrlKey:true,bubbles:true,cancelable:true}}));1"); wait(400); check("own shortcut", core.s["profiles"][0]["map"][0] == {"2": "key:Ctrl + K"} and js(f"{q}('#cut').value") == "Ctrl + K")
    js(f"(()=>{{const e={q}('#exe');e.value='notepad.exe';e.dispatchEvent(new Event('change',{{bubbles:true}}))}})();1"); wait(400); check("own program", core.s["profiles"][0]["map"][0] == {"2": "app:notepad.exe"})
    js(f"{q}('[data-reset]').click();1"); wait(400); check("reset", core.s["profiles"][0]["map"][0] == {})
    js(f"{q}('#no').click();1"); wait(150); check("closing clears the highlight", js("document.querySelectorAll('.row[aria-pressed=true]').length") == 0 and not js(f"{q}('dialog').open"))
    js(f"{q}('[data-pr=\"1\"]').click();{q}('.row[data-k=\"2\"]').click();{q}('[data-a=ntab]').click();1"); wait(400); js(f"{q}('#no').click();1"); wait(100)
    check("per-app change", core.s["profiles"][1]["map"][0] == {"2": "ntab"} and core.s["profiles"][0]["map"][0] == {})
    js(f"{q}('[data-pr=\"0\"]').click();{q}('[data-tab=feel]').click();1"); wait(100)
    check("shows the device's own DPI", js(f"{q}('#dpi').value") == "1000")
    js(f"(()=>{{const r={q}('#dpi');r.value=1600;r.dispatchEvent(new Event('input',{{bubbles:true}}));{q}('#smart').click()}})();1"); wait(500)
    check("options saved", core.s["o"] == {"dpi": 1600, "smart": False} and (0x2110, 1, bytes([2, 255, 255, 0, 0, 0, 0, 0])) in mouse().sets, core.s["o"])
    js(f"{q}('[data-tab=pcs]').click();1"); wait(100); check("real PC names, empty one off", js(f"[...document.querySelectorAll('.pc')].map(e=>e.innerText.replace(/\\s+/g,' ')+e.disabled).join('|')").startswith("1CASA1 Mandar 2 dispositivosfalse|2NOTE2 Você está aquifalse|3Vazio Nada pareadotrue".replace("1C","1 C").replace("2N","2 N").replace("3V","3 V")), js("[...document.querySelectorAll('.pc')].map(e=>e.innerText+e.disabled).join('|')"))
    h = core.devices[0].status["hosts"], core.devices[1].status["hosts"]; core.devices[0].status["hosts"] = core.devices[1].status["hosts"] = []; core.changed.emit(); wait(150)
    js(f"{q}('.row,.tag');{q}('[data-tab=keys]').click();{q}('.row[data-k=\"2\"]').click();1"); wait(200); a = js(f"{q}('#rl [data-a=pc0]').textContent"); core.devices[0].status["hosts"], core.devices[1].status["hosts"] = h; core.changed.emit(); wait(150)
    check("action list follows late connections", "Vazio" in a and "CASA1" in js(f"{q}('#rl [data-a=pc0]').textContent"), a); js(f"{q}('#no').click();{q}('[data-tab=pcs]').click();1"); wait(150)
    rx = Fake(0xE, 2); core.add_device((b"rx", 2), lambda: rx); wait(500)
    check("new device appears by itself", js("document.querySelectorAll('.go1').length") == 3 and "MX Anyw 3" in js(f"{q}('nav').textContent"))
    js(f"{q}('[data-send=m1]').click();1"); wait(400); check("choice saved", core.s["stay"] == ["m1"])
    key = lambda k: js(f"{q}('#pcn').dispatchEvent(new KeyboardEvent('keydown',{{key:'{k}',bubbles:true,cancelable:true}}));1")
    sent = len([x for x in mouse().sets if x[0] == 0x1814])
    js(f"{q}('[data-pen=\"0\"]').click();{q}('#pcn').value='MacBook da Sala';1"); core.changed.emit(); wait(150); check("editing survives an update", js(f"{q}('#pcn').value") == "MacBook da Sala")
    key("Enter"); wait(450); core.s["items"][3] = "pc0"; core.refresh()
    check("nickname saved and in the ring", core.s["names"] == {"CASA1": "MacBook da Sala"} and core.ring.items[3]["label"] == "MacBook da Sala", core.s["names"])
    check("nickname on the card, real name below", js(f"{q}('.pc').innerText").split() == "1 MacBook da Sala Mandar 2 dispositivos CASA1".split(), js(f"{q}('.pc').innerText"))
    check("nickname in the bar and actions", "MacBook da Sala" in js(f"{q}('footer').innerText") and "MacBook da Sala" in js(f"{q}('.go .n').title"))
    check("matching still uses the real name", core.channel(core.devices[2], 0) == 2)
    js(f"{q}('[data-pen=\"1\"]').click();{q}('#pcn').value='X';1"); key("Escape"); wait(350); check("Esc keeps the old name", core.s["names"] == {"CASA1": "MacBook da Sala"})
    check("naming never switches", len([x for x in mouse().sets if x[0] == 0x1814]) == sent)
    js(f"{q}('[data-pen=\"1\"]').click();{q}('#toast').hidden=true;1"); w.grab(); wait(300); w.grab().save(out + "_2.png"); key("Escape"); wait(100)
    pm = QPixmap(1680, 280); pm.fill(QColor("#77758a")); pp = QPainter(pm); core.ring.show_t = core.ring.mark_t = 1.0; core.ring.sel = 3; core.ring.mark_angle = 135; core.ring.hot = [float(i == 3) for i in range(8)]
    for n, st in enumerate(STYLES):
        core.ring.set_style(st); one = QPixmap(280, 280); one.fill(QColor(0, 0, 0, 0)); core.ring.render(one); pp.drawPixmap(280 * n, 0, one)
    pp.end(); pm.save(out + "_alias.png"); core.ring.show_t = 0
    js(f"{q}('[data-pen=\"0\"]').click();{q}('#pcn').value='  ';1"); key("Enter"); wait(450); check("empty goes back to the real name", core.s["names"] == {} and core.ring_label("pc0") == "CASA1"); core.s["items"][3] = "print"; core.refresh()
    js(f"{q}('[data-dev=\"2\"]').click();1"); wait(200); check("its own page", js(f"{q}('h1').textContent") == "MX Anyw 3" and js("document.querySelectorAll('.row').length") == 0); w.grab(); wait(300); w.grab().save(out + "_6.png")
    js(f"{q}('.n[data-one=\"2\"][data-ch=\"1\"]').click();1"); wait(200); check("sends only that one", rx.sets[-1][:2] == (0x1814, 1) and rx.sets[-1][2][0] == 2 and not any(x[0] == 0x1814 for x in mouse().sets))
    js(f"{q}('[data-send=m1]').click();{q}('[data-dev=\"0\"]').click();1"); wait(400)
    js(f"{q}('.pc[data-ch=\"1\"]').click();1"); wait(300); check("switch from the page", mouse().sets[-1][:2] == (0x1814, 1) and "CASA1" in js(f"{q}('#toast').textContent"))
    logite.open_windows = lambda: [dict(exe="spotify.exe", name="Spotify"), dict(exe="chrome.exe", name="Chrome")]
    js(f"{q}('#add').click();1"); wait(300); check("add app lists only new ones", js("document.querySelectorAll('dialog [data-exe]').length") == 1)
    js(f"{q}('dialog [data-exe]').click();1"); wait(400); check("profile added", core.s["profiles"][-1]["exe"] == "spotify.exe")
    js(f"{q}('#rm').click();1"); wait(400); check("profile removed", len(core.s["profiles"]) == 4)
    for _ in range(3):
        js(f"{q}('[data-pr=\"1\"]').click();{q}('#rm').click();1"); wait(300)
    check("works with no app at all", len(core.s["profiles"]) == 1 and js("document.querySelectorAll('nav [data-pr]').length") == 1); js(f"{q}('#toast').hidden=true;1"); w.grab(); wait(300); w.grab().save(out + "_p.png")
    core.set_on(False); wait(200); check("pause from tray reaches page", js("document.body.classList.contains('off')")); js(f"{q}('#power').click();1"); wait(400); check("power on, then no button", core.s["on"] and not js(f"!!{q}('#power')"))
    js(f"{q}('[data-dev=\"0\"]').click();{q}('[data-tab=keys]').click();{q}('main').scrollTop=0;{q}('#toast').hidden=true;1"); w.grab(); wait(300); w.grab().save(out + "_mouse.png"); w.resize(620, 860); wait(300); w.grab(); wait(300); w.grab().save(out + "_narrow.png"); w.resize(1260, 860); wait(200)
    js(f"{q}('[data-dev=\"1\"]').click();{q}('[data-tab=keys]').click();1"); wait(300); check("keyboard rows", js("document.querySelectorAll('.row').length") == 17 and js(f"!!{q}('[data-a=ldn]')") is False)
    js(f"{q}('.row[data-k=\"2\"]').click();{q}('#toast').hidden=true;1"); wait(200); w.grab(); wait(300); w.grab().save(out + "_3.png"); check("a key's own list", js("document.querySelectorAll('.caps button').length") == 17); js(f"{q}('#no').click();1"); wait(150); w.grab(); wait(300); w.grab().save(out + "_k4.png")
    # border switching in the window
    pick = lambda i, v: js(f"(()=>{{const e={q}('#{i}');e.value={json.dumps(v)};e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}))}})();1")
    js(f"{q}('nav [data-edge]').click();1"); wait(200); check("map shows free borders only", js("document.querySelectorAll('#desk .ez').length") == 6)
    js(f"{q}('#eon').click();1"); wait(100); check("asks for a destination", "Falta escolher" in js(f"{q}('#rl').innerText"))
    check("this PC is not a destination", js("[...document.querySelectorAll('#es-left option')].map(o=>o.textContent).join('|')") == "Não troca|CASA1", js("[...document.querySelectorAll('#es-left option')].map(o=>o.textContent).join('|')"))
    pick("es-left", "CASA1"); pick("ew", 500); wait(400); e = core.s["edge"]; check("sides saved", e["on"] and e["sides"]["left"] == "CASA1" and e["wait"] == 500 and "Falta" not in js(f"{q}('#rl').innerText"), e)
    w.grab(); wait(300); w.grab().save(out + "_e1.png")
    js(f"{q}('[data-em=key]').click();1"); wait(100)
    js("(()=>{const e=document.querySelector('#ekey'),k=(t,key,code)=>e.dispatchEvent(new KeyboardEvent(t,{key,code,bubbles:true,cancelable:true}));k('keydown','Shift','ShiftLeft');k('keydown','Control','ControlLeft');k('keydown','q','KeyQ');k('keyup','q','KeyQ');k('keyup','Shift','ShiftLeft')})();1"); wait(400)
    check("shortcut recorded", core.s["edge"]["key"] == "Ctrl + Shift + Q" and core.s["edge"]["mode"] == "key", core.s["edge"]["key"]); w.grab(); wait(300); w.grab().save(out + "_e2.png")
    js(f"{q}('#ekl').click();1"); wait(400); check("shortcut light can be turned off", core.s["edge"]["key_light"] is False); js(f"{q}('#ekl').click();1"); wait(400); check("and on", core.s["edge"]["key_light"] is True)
    js(f"{q}('[data-ek=corners]').click();1"); wait(100); check("four corners, none in the middle", js("document.querySelectorAll('#desk .ez').length") == 4); pick("ec-br", "CASA1"); pick("csz", 80); wait(300); check("corners saved", core.s["edge"]["corners"] == {"br": "CASA1"} and core.s["edge"]["corner_size"] == 80); w.grab(); wait(300); w.grab().save(out + "_e3.png")
    js(f"{q}('[data-ek=spot]').click();{q}('#eadd').click();1"); wait(600); s0 = dict(core.s["edge"]["spots"][0]); check("semicircle added on a free border", edges.spot_center(s0, TWO) and s0["pc"] == "CASA1", s0)
    drag = lambda x, y: js("(()=>{const s=document.querySelector('#desk'),m=s.getScreenCTM(),h=document.querySelector('.eh'),p=new DOMPoint(%d,%d).matrixTransform(m),f=(n,t)=>n.dispatchEvent(new PointerEvent(t,{bubbles:true,cancelable:true,button:0,clientX:p.x,clientY:p.y}));f(h,'pointerdown');f(document.body,'pointermove');f(document.body,'pointerup')})();1" % (x, y))
    drag(1000, 880); wait(400); s1 = core.s["edge"]["spots"][0]; check("drags along the border", s1["mon"] == "B" and s1["side"] == "bottom" and abs(s1["pos"] - .625) < .01, s1)
    drag(5, 450); wait(400); s2 = core.s["edge"]["spots"][0]; check("never lands between monitors", edges.spot_center(s2, TWO) is not None and s2["side"] in ("top", "bottom"), s2)
    drag(1590, 300); js(f"{q}('#eadd').click();1"); pick("er-0", 300); wait(400); check("radius saved", core.s["edge"]["spots"][0]["r"] == 300 and len(core.s["edge"]["spots"]) == 2); w.grab(); wait(300); w.grab().save(out + "_e4.png")
    edges.EdgeWatch.read_monitors = staticmethod(lambda: [TWO[1]]); core.edge.reload(); wait(300); check("a monitor unplugged updates the map", js("document.querySelectorAll('#desk rect').length") >= 1 and js("document.querySelectorAll('#desk text').length") < 5 and "Fora da borda livre" in js(f"{q}('#rl').innerText"), js(f"{q}('#rl').innerText"))
    edges.EdgeWatch.read_monitors = staticmethod(lambda: list(TWO)); core.edge.reload(); wait(200)
    js(f"{q}('[data-edel]').click();{q}('[data-edel]').click();{q}('#eon').click();{q}('#no').click();1"); wait(400); check("removed and off", core.s["edge"]["spots"] == [] and not core.s["edge"]["on"] and "Desligado" in js(f"{q}('nav [data-edge]').innerText"))
    # the notice
    js(f"{q}('nav [data-notice]').click();1"); wait(200); check("notice has seven places", js("document.querySelectorAll('.scr button').length") == 7 and js(f"{q}('.scr [aria-pressed=true]').dataset.np") == "br")
    w.grab(); wait(300); w.grab().save(out + "_n1.png")
    js(f"{q}('[data-np=tc]').click();{q}('#nsnd').click();1"); pick("nsec", 4); wait(400); check("notice settings saved", core.s["notice"] == dict(on=True, pos="tc", secs=4, sound=True, mute=True), core.s["notice"])
    core.notice.show = lambda: None; before = len(mouse().sets); js(f"{q}('#ntry').click();1"); wait(200); check("test button shows it and moves nothing", core.notice.timer.isActive() and core.notice.what["title"] == "CASA1" and core.notice.length == 4 and len(mouse().sets) == before and Seen.sounds == 1, core.notice.what)
    js(f"{q}('#non').click();1"); wait(400); check("notice off", core.s["notice"]["on"] is False and "Só se não responder" in js(f"{q}('nav [data-notice]').innerText")); js(f"{q}('#non').click();{q}('#no').click();1"); wait(300)
    N = core.notice; N.timer.stop(); at = [0.0]; N.clock = lambda: at[0]; N.began = 0.0; N.length = 2.5; cases = [dict(state="ok", title="CASA1", detail="Mouse e teclado", go=["mouse", "keyboard"], stay=[]), dict(state="mute", title="Mouse sem resposta", detail="Desligue e ligue na chave do dispositivo", go=[], stay=["mouse"]), dict(state="mute", title="Mouse e teclado sem resposta", detail="Desligue e ligue na chave do dispositivo", go=[], stay=["mouse", "keyboard"]), dict(state="part", title="CASA1", detail="Só o mouse. Teclado sem pareamento", go=["mouse"], stay=["keyboard"]), dict(state="no", title="Não foi", detail="Nenhum dispositivo conectado", go=[], stay=["mouse", "keyboard"]), dict(state="here", title="NOTE2", detail="Já está neste PC", go=[], stay=["mouse", "keyboard"]), dict(state="ok", title="NOTEBOOKGRANDE1 DO ESCRITORIO DE CIMA", detail="MX Master 3S, MX Anywhere 3 e MX Keys", go=["mouse", "mouse", "keyboard", "other"], stay=[])]
    sh = QPixmap(N.width() * 5, N.height() * 7); sh.fill(QColor("#e8eaee")); p = QPainter(sh)
    for y, N.what in enumerate(cases):
        for x, at[0] in enumerate((.12, .45, .8, 1.6, 2.4)): pm = QPixmap(N.size()); pm.fill(QColor(0, 0, 0, 0)); N.render(pm); p.drawPixmap(N.width() * x, N.height() * y, pm)
    p.end(); sh.save(out + "_n2.png"); del N.clock
    core.options_open = False; core.warned = {"m0"}; core.devices[0].status.update(connected=False, mute=True); js(f"{q}('[data-dev=\"0\"]').click();1"); core.device_changed.emit(); wait(300)
    check("the window says it does not answer", "não responde" in js(f"{q}('.warn.mute').innerText") and "sem resposta" in js(f"{q}('[data-dev=\"0\"]').innerText") and "sem resposta" in js(f"{q}('footer').innerText"))
    js(f"{q}('main').scrollTop=0;{q}('#toast').hidden=true;1"); w.grab(); wait(300); w.grab().save(out + "_mute.png")
    core.devices[0].status.update(connected=True, mute=False); core.device_changed.emit(); wait(300); check("and stops when it answers", js(f"!{q}('.warn.mute')&&!{q}('.bad')")); core.options_open = True; core.changed.emit(); wait(200)
    js(f"{q}('nav [data-rb]').click();1"); wait(200)
    check("ring modal opens", js(f"{q}('dialog').open&&document.querySelectorAll('.ri').length") == 8)
    js(f"{q}('.ri[data-ri=\"3\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));{q}('[data-ra=pc0]').click();{q}('[data-rs=\"3\"]').click();1"); wait(500)
    check("modal saves option and style", core.s["items"][3] == "pc0" and core.s["style"] == 3 and core.ring.items[3]["id"] == "pc0", core.s["items"])
    check("shows the PC's name", "CASA1" in js(f"{q}('[data-ra=pc0]').textContent") and "Vazio" in js(f"{q}('[data-ra=pc2]').textContent"))
    w.grab(); wait(300); w.grab().save(out + "_4.png")
    js(f"(()=>{{const f={q}('#rf');f.value='colar';f.dispatchEvent(new Event('input',{{bubbles:true}}))}})();1"); check("modal search", js("document.querySelectorAll('#rl .opt').length") == 1)
    tx = "[...document.querySelectorAll('dialog .ck')].map(e=>e.innerText).join()"
    js(f"(()=>{{const f={q}('#rf');f.value='';f.dispatchEvent(new Event('input',{{bubbles:true}}))}})();{q}('[data-ra=pc0]').click();1"); wait(300); both = js(tx)
    w.grab(); wait(300); w.grab().save(out + "_7.png")
    check("checkboxes sit under the PC cards", js(f"{q}('#rl .pcg').nextElementSibling.className") == "who" and js("document.querySelectorAll('.who').length") == 1)
    check("says who goes along", js("document.querySelectorAll('dialog [data-send]:checked').length") == 3)
    js(f"{q}('dialog [data-send=m1]').click();1"); wait(400)
    check("checkbox in the modal", core.s["stay"] == ["m1"] and js(tx).count("Fica aqui") == 1 and js(f"{q}('dialog').open") and js("document.activeElement.dataset.send") == "m1", js(tx))
    w.grab(); wait(300); w.grab().save(out + "_7.png")
    for n in (0, 1, 2, 4, 5):
        js(f"{q}('[data-rs=\"{n}\"]').click();{q}('.ri[data-ri=\"{n}\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(150); w.grab(); wait(250); w.grab().save(out + f"_m{n}.png")
    js(f"{q}('[data-rs=\"3\"]').click();{q}('.ri[data-ri=\"3\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(200)
    js(f"{q}('dialog [data-send=m1]').click();{q}('[data-ra=pc2]').click();1"); wait(300); check("unpaired cannot be ticked", js("document.querySelectorAll('dialog [data-send]:disabled').length") == 3 and core.s["stay"] == []); js(f"{q}('[data-ra=pc0]').click();1"); wait(300)
    js(f"{q}('#no').click();1"); check("modal closes", not js(f"{q}('dialog').open"))
    from PySide6.QtGui import QPixmap, QPainter, QColor
    from styles import STYLES
    sh = QPixmap(280 * 6, 280); sh.fill(QColor("#77758a")); p = QPainter(sh); core.ring.show_t = core.ring.mark_t = 1.0; core.ring.sel = 3; core.ring.mark_angle = 135; core.ring.hot = [float(i == 3) for i in range(8)]
    for n, st in enumerate(STYLES):
        core.ring.set_style(st); pm = QPixmap(280, 280); pm.fill(QColor(0, 0, 0, 0)); core.ring.render(pm); p.drawPixmap(280 * n, 0, pm)
    p.end(); sh.save(out + "_5.png")
    from styles import fit; from PySide6.QtGui import QFont, QFontMetricsF
    wide = []
    for px, room in ((13, 84), (12, 66), (13, 76), (12, 70)):
        f = QFont("Segoe UI Variable Text"); f.setPixelSize(px); f.setWeight(QFont.Medium); fm = QFontMetricsF(f)
        for text in ["NOTEBOOKGRANDE1", "DESKTOP-AB12CD3", "BIG-STATION", "A-B", "PC\u00a01", "X" * 40] + [a[0] for a in actions.ACTIONS.values()]:
            ls = fit(text, fm, room).split("\n"); wide += [(text, ls)] if any(fm.horizontalAdvance(l) > room + 1 for l in ls) or "".join(ls).replace(" ", "") != text.replace(" ", "") else []
    check("every label fits its line", not wide, wide)
    check("ring shows the PC's name", core.ring.items[3]["label"] == "CASA1", core.ring.items[3])
    sh = QPixmap(280 * 6, 280 * 3); sh.fill(QColor("#77758a")); p = QPainter(sh)
    for y, name in enumerate(("NOTEBOOKGRANDE1", "DESKTOP-AB12CD3", "BIG-STATION")):
        core.ring.items[3]["label"] = name
        for n, st in enumerate(STYLES):
            core.ring.set_style(st); pm = QPixmap(280, 280); pm.fill(QColor(0, 0, 0, 0)); core.ring.render(pm); p.drawPixmap(280 * n, 280 * y, pm)
    p.end(); sh.save(out + "_8.png")
    for d in core.devices[:2]: d.status["hosts"][0]["name"] = "NOTEBOOKGRANDE1"
    core.device_changed.emit(); wait(200); check("name follows the devices", core.ring.items[3]["label"] == "NOTEBOOKGRANDE1")
    js(f"{q}('nav [data-rb]').click();{q}('.ri[data-ri=\"3\"]').dispatchEvent(new MouseEvent('click',{{bubbles:true}}));1"); wait(200); w.grab(); wait(300); w.grab().save(out + "_9.png")
    check("and the modal too", js("[...document.querySelectorAll('.stg text')].map(e=>e.textContent).join('|')") == "NOTEBOO|KGRANDE1", js("[...document.querySelectorAll('.stg text')].map(e=>e.textContent).join('|')")); js(f"{q}('#no').click();1")
    check("no page errors", js("JSON.stringify(__e)") == "[]", js("JSON.stringify(__e)"))
print("failures", bad); sys.stdout.flush(); os._exit(bool(bad))

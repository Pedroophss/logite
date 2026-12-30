"""The notice that says where the devices went: a card where the mouse and the keyboard travel
from one computer to the other. It is drawn over everything and never takes focus or clicks."""
import ctypes
import os
import re
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from edges import full_screen
from paths import HERE

DEFAULTS = dict(on=True, pos="br", secs=2.5, sound=False, mute=True)
W, H, SHADE, GAP = 350, 150, 32, 16        # card, room for its shadow, distance to the screen's border
ROAD, TOP = 310, 16                         # the strip with the two computers
CARD, PLATE, INK, SOFT = QColor("#1d1b24"), QColor("#45414f"), QColor("#f5f3fa"), QColor("#b3aec2")
LIT = dict(ok=QColor("#a58bff"), part=QColor("#ffb627"), here=QColor("#a58bff"), mute=QColor("#ff6b5e"))
ENTER, START, TRIP, LEAVE = .34, .25, 1.05, .22       # seconds
SPI_GETCLIENTAREAANIMATION = 0x1042


def ease(t):
    """Slow, fast, slow."""
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)


def settle(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def animated():
    """Whether Windows is set to show animations."""
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(on), 0)
    return bool(on.value)


def play_sound():
    import winsound
    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)


def lighter(match):
    """The drawing was made for a light background: brighten it for the dark card."""
    return "#" + "".join(f"{min(255, round(int(match[1][i:i + 2], 16) * 1.55)):02x}" for i in (0, 2, 4))


def mouse_svg():
    """The mouse, and its outline filled: Qt ignores the clipping in the drawing, so the outline
    cuts off what sticks out."""
    with open(os.path.join(HERE, "ui", "mouse.js"), encoding="utf-8") as f:
        inside = f.read().split("`")[1]
    inside = re.sub(r"#([0-9a-f]{6})\b(?![0-9a-f])", lighter, inside)
    body = re.search(r'<clipPath id="mb">(<path d="[^"]+")/>', inside)[1]
    outline = f'{body} fill="#000" stroke="#000" stroke-width="1.6"/>'
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 420">{x}</svg>' for x in (inside, outline)]


class Notice(QWidget):
    # replaced by the tests
    clock = staticmethod(time.monotonic)
    full = staticmethod(full_screen)
    animated = staticmethod(animated)
    sound = staticmethod(play_sound)
    cursor = staticmethod(QCursor.pos)

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(W + 2 * SHADE, H + 2 * SHADE)
        self.mouse, self.outline = (QSvgRenderer(QByteArray(s.encode())) for s in mouse_svg())
        self.what = dict(state="ok", title="", detail="", go=[], stay=[])
        self.pictures = {}
        self.began, self.length, self.moves, self.slide = 0.0, 2.5, True, 24
        self.timer = QTimer(self, interval=15)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)

    def tell(self, what, cfg, test=False):
        """what: state (ok, part, no, here, mute), title, detail, and the kinds of device that go and stay."""
        trouble = what["state"] == "mute"
        if not test and (not cfg["mute" if trouble else "on"] or self.full()):
            return
        self.what, self.length = what, max(6 if trouble else 1.5, cfg["secs"])
        self.moves, self.began = self.animated(), self.clock()
        screen = QGuiApplication.screenAt(self.cursor()) or QGuiApplication.primaryScreen()
        self.place(screen.availableGeometry(), cfg["pos"])
        self.show()
        self.raise_()
        self.update()
        self.timer.start()
        if cfg["sound"]:
            self.sound()

    def place(self, area, pos):
        column = "c" if pos == "mid" else pos[1]
        x = {"l": area.left() + GAP, "c": area.center().x() - W // 2, "r": area.right() + 1 - GAP - W}[column]
        y = {"t": area.top() + GAP, "m": area.center().y() - H // 2, "b": area.bottom() + 1 - GAP - H}[pos[0]]
        self.slide = -24 if pos[0] == "t" else 24
        self.move(x - SHADE, y - SHADE)

    def step(self):
        now = self.clock() - self.began
        if now >= self.length:
            self.timer.stop()
            self.hide()
        elif now < START + TRIP + .1 or now > self.length - LEAVE - .1:      # in between nothing moves
            self.update()

    # --- drawing --------------------------------------------------------------------
    def paintEvent(self, _):
        now = self.clock() - self.began
        shown, away = settle(now / ENTER), max(0.0, now - (self.length - LEAVE)) / LEAVE
        trip = ease((now - START) / TRIP)
        if not self.moves:
            shown, away, trip = 1.0, 0.0, 1.0
        # painted whole first, so that it fades as one thing
        ratio = self.devicePixelRatioF()
        card = QPixmap(self.blank(ratio))
        p = QPainter(card)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.translate(SHADE, SHADE)
        self.draw_road(p, now, trip)
        self.draw_text(p, self.what["title"], 107, 21, QFont.Bold, INK)
        self.draw_text(p, self.what["detail"], 129, 14, QFont.Normal, SOFT)
        p.end()
        p = QPainter(self)
        p.setOpacity(max(0.0, shown * (1 - away)))
        p.drawPixmap(QPointF(0, self.slide * (1 - shown + away * away)), card)

    def blank(self, ratio):
        """The empty card with its shadow, which is slow to paint: once for each kind of screen."""
        if ratio not in self.pictures:
            pm = QPixmap(self.size() * ratio)
            pm.setDevicePixelRatio(ratio)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(SHADE, SHADE)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 3))
            for i in range(SHADE - 8, 0, -1):
                p.drawRoundedRect(QRectF(-i, 6 - i, W + 2 * i, H + 2 * i), 18 + i, 18 + i)
            p.setBrush(CARD)
            p.drawRoundedRect(QRectF(0, 0, W, H), 18, 18)
            p.end()
            self.pictures[ratio] = pm
        return self.pictures[ratio]

    def draw_text(self, p, text, middle, size, weight, color):
        font = QFont("Segoe UI Variable Display" if size > 16 else "Segoe UI Variable Text")
        font.setPixelSize(size)
        font.setWeight(weight)
        p.setFont(font)
        p.setPen(color)
        p.drawText(QRectF(20, middle - 16, ROAD, 32), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(font).elidedText(text, Qt.ElideRight, ROAD))

    def draw_road(self, p, now, trip):
        state = self.what["state"]
        p.save()
        p.translate(20, TOP)
        arrived = min(1.0, max(0.0, (now - START - TRIP * .75) / .25)) if self.moves else 1.0
        self.draw_pc(p, 0, LIT["here"] if state == "here" else PLATE)
        if state == "mute":         # this computer, a broken line, and the device that does not answer
            half = self.width_of(self.what["stay"])[1] / 2
            self.draw_group(p, self.what["stay"], 235, 33, 100, 1)
            self.draw_dots(p, 66, 235 - half - 10)
            middle = (66 + 235 - half - 10) / 2
            grown = settle((now - .2) / .3) if self.moves else 1
            p.setPen(Qt.NoPen)
            p.setBrush(CARD)
            p.drawEllipse(QPointF(middle, 33), 21, 21)
            p.setBrush(LIT["mute"])
            p.drawEllipse(QPointF(middle, 33), 14 * grown, 14 * grown)
            p.setPen(QPen(CARD, 3.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(middle, 26), QPointF(middle, 34))
            p.drawPoint(QPointF(middle, 40))
            p.restore()
            return
        self.draw_pc(p, ROAD - 58, PLATE)
        if state in ("ok", "part"):
            p.save()
            p.setOpacity(p.opacity() * arrived)
            self.draw_pc(p, ROAD - 58, LIT[state])
            p.restore()
        going, middle = self.what["go"], ROAD / 2
        if state in ("ok", "part"):
            middle = ROAD * (.26 + .24 * trip)
            if self.what["stay"]:
                self.draw_group(p, self.what["stay"], 29, 28, 54, .55)
        else:
            going = self.what["stay"]
            if state == "here":
                middle = 74 + self.width_of(going)[1] / 2
            if state == "no" and self.moves and START < now < START + .5:     # it tries and cannot
                t = (now - START) / .5
                middle += 14 * (1 - t) * [1, -1, 1, -1][min(3, int(t * 4))] * abs(1 - abs((t * 8) % 2 - 1))
        half = self.width_of(going)[1] / 2 + 10
        for start, end in ((66, middle - half), (max(66, middle + half), ROAD - 66)):     # not under the devices
            self.draw_dots(p, start, end)
        self.draw_group(p, going, middle, 33, 170, .4 if state == "no" else 1)
        p.restore()

    @staticmethod
    def draw_dots(p, start, end):
        if end - start > 3:
            pen = QPen(QColor("#575266"), 3, Qt.CustomDashLine, Qt.RoundCap)
            pen.setDashPattern([.01, 2])
            p.setPen(pen)
            p.drawLine(QPointF(start, 33), QPointF(end, 33))

    @staticmethod
    def draw_pc(p, x, color):
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(x + 1, 11, 56, 35), 6, 6)
        p.drawRoundedRect(QRectF(x + 18, 51, 22, 4), 2, 2)

    @staticmethod
    def width_of(kinds, room=170):
        """(sizes, total width) of the devices side by side, made smaller if they do not fit in `room`."""
        sizes = [dict(mouse=(29, 43.5), keyboard=(74, 26.4)).get(k, (44, 28)) for k in kinds]
        full = max(1, sum(w for w, _ in sizes) + 7 * (len(sizes) - 1))
        scale = min(1.0, room / full)
        return [(w * scale, h * scale) for w, h in sizes], full * scale

    def draw_group(self, p, kinds, middle, y, room, opacity):
        sizes, full = self.width_of(kinds, room)
        x = middle - full / 2
        p.save()
        p.setOpacity(p.opacity() * opacity)
        for kind, (w, h) in zip(kinds, sizes):
            pm = self.picture(kind, w, h, p.device().devicePixelRatioF())
            p.drawPixmap(QPointF(x, y - h / 2), pm)
            x += w + (full - sum(s[0] for s in sizes)) / max(1, len(sizes) - 1)
        p.restore()

    def picture(self, kind, width, height, ratio):
        """Each drawing is painted large once, then reduced smoothly to the size in use."""
        key = kind, round(width * ratio), round(height * ratio)
        if key not in self.pictures:
            w, h = dict(mouse=(116, 174), keyboard=(296, 106)).get(kind, (176, 112))
            pm = QPixmap(w, h)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            if kind == "mouse":
                self.mouse.render(p, QRectF(0, 0, w, h))
                cut = QPixmap(w, h)
                cut.fill(Qt.transparent)
                q = QPainter(cut)
                q.setRenderHint(QPainter.Antialiasing)
                self.outline.render(q, QRectF(0, 0, w, h))
                q.end()
                p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                p.drawPixmap(0, 0, cut)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#5b576d"))
                p.drawRoundedRect(QRectF(0, 0, w, h), 13, 13)
                p.setBrush(QColor("#908aa6"))
                if kind == "keyboard":
                    p.scale(w / 202, h / 72)
                    for row in range(4):
                        for column in range(13):
                            if row < 3 or not 3 < column < 8:
                                p.drawRoundedRect(QRectF(8 + column * 14.4, 9 + row * 14, 11.4, 11), 2.5, 2.5)
                    p.drawRoundedRect(QRectF(65.6, 51, 54.6, 11), 2.5, 2.5)
                else:
                    p.drawEllipse(QPointF(w / 2, h / 2), 26, 26)
            p.end()
            pm = pm.scaled(key[1], key[2], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(ratio)
            self.pictures[key] = pm
        return self.pictures[key]

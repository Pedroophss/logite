"""Pictures of the setup wizard, drawn from the app's own shapes. Writes installer/art/*.png."""
import math
import os
import sys

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
sys.path[:0] = [os.path.join(ASSETS, "logo", "src")]
from make_logo import INK, name, neck, roda, tile

SCALE = 3                 # pictures stay sharp up to 300 %
SIDE = (290, 530)         # left panel
BUTTON = (124, 38)
PAPER, PANEL = "#f5f3fa", "#2a2833"
PAINT = ("#2ec4b6", "#ff6b5e", "#ffb627", "#a58bff", "#f778b2", "#a8d82f", "#6b9dff", "#ff9a4a")
WORDS = {"pt": dict(next="Avançar", back="Voltar", cancel="Cancelar", install="Instalar", finish="Concluir", browse="Procurar"),
         "en": dict(next="Next", back="Back", cancel="Cancel", install="Install", finish="Finish", browse="Browse")}


def canvas(w, h):
    im = QImage(w * SCALE, h * SCALE, QImage.Format_ARGB32)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.scale(SCALE, SCALE)
    return im, p


def save(im, p, file):
    p.end()
    im.save(os.path.join(HERE, "art", file))


def paint_svg(p, body, box, x, y, w, h):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{body}</svg>'
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(x, y, w, h))


def brand(p):
    paint_svg(p, f'<g transform="translate(-30 2) scale(.5)">{roda()}</g><g transform="translate(112 -8)">{name(INK)}</g>',
              "-9 4 446 130", 24, 26, 150, 150 * 130 / 446)


def side_mouse():
    im, p = canvas(*SIDE)
    p.fillRect(0, 0, *SIDE, QColor("#cdbdff"))
    with open(os.path.join(ASSETS, "mouse", "dist", "mouse-flat.svg"), encoding="utf-8") as f:
        inner = f.read().split(">", 1)[1].rsplit("</svg>", 1)[0]
    outline = inner.split('<clipPath id="mb"><path d="')[1].split('"')[0]
    box = ("0 0 280 420", 18, 108, 262, 393)
    paint_svg(p, f'<path d="{outline}" transform="translate(7 9)" fill="#17161c" opacity=".22"/>', *box)
    # QtSvg ignores clip paths, so cut the drawing to its outline here
    layer, q = canvas(*SIDE)
    paint_svg(q, inner, *box)
    cut, c = canvas(*SIDE)
    paint_svg(c, f'<path d="{outline}" fill="#000" stroke="#000" stroke-width="1.6"/>', *box)
    c.end()
    q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    q.drawImage(QRectF(0, 0, *SIDE), cut)
    q.end()
    p.drawImage(QRectF(0, 0, *SIDE), layer)
    brand(p)
    save(im, p, "side-welcome.png")


def side_ring():
    im, p = canvas(*SIDE)
    p.fillRect(0, 0, *SIDE, QColor("#e2dcf3"))
    drops, picked = "", 1
    for i, color in enumerate(PAINT):
        t = math.radians(45 * i)
        x, y = 88 * math.sin(t), -88 * math.cos(t)
        if i == picked:
            drops += f'<path d="{neck(0, 0, 39, x, y, 31, 46, 52)}" fill="{color}"/>'
        drops += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{31 if i == picked else 26}" fill="{color}"/>'
    check = '<path d="M-15 1L-4 12L16 -11" fill="none" stroke="#17161c" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
    paint_svg(p, f'{drops}<circle r="39" fill="{PAINT[picked]}"/>{check}', "-124 -124 248 248", 16, 165, 258, 258)
    brand(p)
    save(im, p, "side-finished.png")


def button(file, text, main):
    im, p = canvas(*BUTTON)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(PAPER if main else PANEL))
    p.drawRoundedRect(QRectF(0, 0, *BUTTON), BUTTON[1] / 2, BUTTON[1] / 2)
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(15)
    font.setWeight(QFont.DemiBold)
    p.setFont(font)
    p.setPen(QColor(INK if main else PAPER))
    p.drawText(QRectF(0, -1, *BUTTON), Qt.AlignCenter, text)
    save(im, p, file)


app = QGuiApplication([])
os.makedirs(os.path.join(HERE, "art"), exist_ok=True)
side_mouse()
side_ring()
for lang, words in WORDS.items():
    for key, text in words.items():
        button(f"{key}-{lang}.png", text, key in ("next", "install", "finish"))
for state, track, x in (("on", "#ff6b5e", 38), ("off", "#5a5668", 16)):      # the app's switch
    im, p = canvas(54, 32)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(track))
    p.drawRoundedRect(QRectF(0, 1, 54, 30), 15, 15)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(QRectF(x - 12, 4, 24, 24))
    save(im, p, f"switch-{state}.png")
im, p = canvas(64, 64)
QSvgRenderer(QByteArray(tile(roda()).encode())).render(p, QRectF(0, 0, 64, 64))
save(im, p, "small.png")

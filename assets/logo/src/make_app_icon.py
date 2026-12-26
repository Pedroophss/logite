"""The chosen logo (D, roda) as the app uses it: logite.ico and ui/logo.svg."""
import io
import os
from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from make_logo import CORAL, INK, PAPER, VIOLET, name, roda, svg, tile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

# At tray size thin lines vanish: same drawing, heavier and larger in its tile.
SMALL = svg(f'<rect width="256" height="256" rx="52" fill="{INK}"/>'
            f'<rect x="60" y="30" width="136" height="196" rx="68" fill="none" stroke="{VIOLET}" stroke-width="34"/>'
            f'<rect x="108" y="72" width="40" height="66" rx="20" fill="{CORAL}"/>', "0 0 256 256")


def draw(text, size):
    im = QImage(size, size, QImage.Format_ARGB32)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(text.encode())).render(p)
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    im.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


app = QGuiApplication([])
images = [draw(SMALL if s <= 24 else tile(roda()), s) for s in SIZES]
images[-1].save(os.path.join(ROOT, "logite.ico"), sizes=[(s, s) for s in SIZES], append_images=images[:-1])
with open(os.path.join(ROOT, "ui", "logo.svg"), "w", encoding="utf-8", newline="\n") as f:
    f.write(svg(f'<g transform="translate(-30 2) scale(.5)">{roda()}</g><g transform="translate(112 -8)">{name(PAPER)}</g>', "-9 4 446 130"))

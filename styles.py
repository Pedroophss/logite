"""The ring styles. Each draw function paints one frame, centered on (0, 0), in a space
where the ring radius is 112. `s` is the Ring: it provides items, sel, hot (one 0..1
value per item, eased), mark_t, mark_angle, theme() and glyph(item)."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QRadialGradient

INK = QColor(29, 28, 34)
WHITE = QColor(255, 255, 255)
PAPER = QColor(250, 250, 252)
PAINT = [QColor(c) for c in ("#2ec4b6", "#ff6b5e", "#ffb627", "#a58bff",
                             "#f778b2", "#a8d82f", "#6b9dff", "#ff9a4a")]


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb(), b.getRgb())))


def polar(degrees, radius):
    """Clockwise from 12 o'clock."""
    a = math.radians(degrees)
    return QPointF(math.sin(a) * radius, -math.cos(a) * radius)


def spot(s, i, radius):
    return polar(i * 360 / len(s.items), radius)


def paint(i):
    return PAINT[i % len(PAINT)]


def disc(p, center, radius, fill, line=None):
    p.setPen(QPen(line, 1) if line else Qt.NoPen)
    p.setBrush(fill)
    p.drawEllipse(center, radius, radius)


def round_shadow(p, center, radius, spread, alpha):
    outer = radius + spread
    edge = radius / outer
    c = center + QPointF(0, spread * 0.16)
    g = QRadialGradient(c, outer)
    g.setColorAt(edge * 0.94, QColor(0, 0, 0, alpha))
    g.setColorAt(edge + (1 - edge) * 0.4, QColor(0, 0, 0, alpha // 4))
    g.setColorAt(1, QColor(0, 0, 0, 0))
    disc(p, c, outer, g)


def path_shadow(p, path):
    p.save()
    p.translate(0, 3)
    p.setBrush(Qt.NoBrush)
    for width in (14, 10, 6, 3):
        p.setPen(QPen(QColor(0, 0, 0, 16), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    p.restore()


def icon(p, s, i, center, size, color):
    font = QFont("Segoe Fluent Icons")
    font.setPixelSize(max(1, round(size)))
    p.setFont(font)
    p.setPen(color)
    glyph = s.glyph(s.items[i])
    p.drawText(QRectF(center.x() - 30, center.y() - 30, 60, 60), Qt.AlignCenter, glyph[:1])
    if glyph[1:]:       # a small number inside the screen icon
        font = QFont("Segoe UI")
        font.setPixelSize(max(1, round(size * 0.5)))
        font.setWeight(QFont.Bold)
        p.setFont(font)
        p.drawText(QRectF(center.x() - 30, center.y() - 30 - size * 0.09, 60, 60), Qt.AlignCenter, glyph[1:])


def fit(text, metrics, width):
    """Break text into lines no wider than `width`. Words that are too wide on their own,
    such as computer names, split at a hyphen, else evenly."""
    lines = []
    for word in text.split(" "):
        if metrics.horizontalAdvance(word) <= width:
            joined = f"{lines[-1]} {word}" if lines else word
            if lines and metrics.horizontalAdvance(joined) <= width:
                lines[-1] = joined
            else:
                lines.append(word)
            continue
        for part in word.replace("-", "-\n").replace("_", "_\n").split("\n"):
            n = math.ceil(metrics.horizontalAdvance(part) / width)
            lines += [part[len(part) * i // n:len(part) * (i + 1) // n] for i in range(n)]
    return "\n".join(lines)


def label(p, s, color, pill=None, y=0, px=13, width=84):
    if s.sel is None:
        return
    text = s.items[s.sel]["label"]
    font = QFont("Segoe UI Variable Text")
    font.setPixelSize(px)
    font.setWeight(QFont.Medium)
    flags = Qt.AlignCenter
    text = fit(text, QFontMetricsF(font), width)
    size = QFontMetricsF(font).boundingRect(QRectF(0, 0, 400, 100), int(flags), text)
    box = QRectF(-size.width() / 2 - 11, y - size.height() / 2 - 5, size.width() + 22, size.height() + 10)
    if pill:
        p.setPen(Qt.NoPen)
        p.setBrush(pill)
        p.drawRoundedRect(box, min(14, box.height() / 2), min(14, box.height() / 2))
    p.setFont(font)
    p.setPen(color)
    p.drawText(box.adjusted(-2, -2, 2, 2), flags, text)


def wedge(s, i, inner, outer, gap):
    """Ring slice. `gap` is the distance kept from the neighbours, in pixels per side."""
    step = 360 / len(s.items)
    mid, half = i * step, step / 2
    a = half - math.degrees(gap / inner)
    b = half - math.degrees(gap / outer)
    path = QPainterPath(polar(mid - a, inner))
    path.lineTo(polar(mid - b, outer))
    path.arcTo(QRectF(-outer, -outer, 2 * outer, 2 * outer), 90 - (mid - b), -2 * b)
    path.lineTo(polar(mid + a, inner))
    path.arcTo(QRectF(-inner, -inner, 2 * inner, 2 * inner), 90 - (mid + a), 2 * a)
    path.closeSubpath()
    return path


# --- the styles -----------------------------------------------------------
def draw_disco(p, s):
    th = s.theme()
    zero = QPointF(0, 0)
    round_shadow(p, zero, 112, 24, th["shadow"])
    disc(p, zero, 112, th["disc"], th["line"])
    mark = polar(s.mark_angle, 81)
    color = QColor(th["mark"])
    color.setAlphaF(max(0.0, min(1.0, s.mark_t)))
    disc(p, mark, 23, color)
    for i in range(len(s.items)):
        c = spot(s, i, 81)
        near = max(0.0, 1 - math.hypot(c.x() - mark.x(), c.y() - mark.y()) / 23) * s.mark_t
        icon(p, s, i, c, 20, mix(th["icon"], th["on_mark"], near))
    if s.sel is None:
        disc(p, zero, 2.5, th["dot"])
    label(p, s, th["text"])


def draw_bolhas(p, s):
    for i, hot in enumerate(s.hot):
        c, r = spot(s, i, 88), 23 * (1 + 0.28 * hot)
        round_shadow(p, c, r, 10, 80)
        disc(p, c, r, mix(INK, WHITE, hot), QColor(255, 255, 255, 64))
        icon(p, s, i, c, 18 * (1 + 0.28 * hot), mix(WHITE, INK, hot))
    label(p, s, WHITE, INK)


def draw_aro(p, s):
    band = QPainterPath()
    band.addEllipse(QPointF(0, 0), 113, 113)
    band.addEllipse(QPointF(0, 0), 67, 67)
    path_shadow(p, band)
    p.setPen(Qt.NoPen)
    p.setBrush(PAPER)
    p.drawPath(band)
    for i, hot in enumerate(s.hot):
        if hot > 0.01:
            color = QColor(INK)
            color.setAlphaF(min(1.0, hot))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPath(wedge(s, i, 68.5, 111.5, 0.5))
        icon(p, s, i, spot(s, i, 90), 18, mix(INK, WHITE, hot))
    label(p, s, INK, PAPER)


def draw_gotas(p, s):
    total = sum(s.hot)
    hub = INK
    if total > 0.001:
        rgb = [sum(paint(i).getRgb()[k] * h for i, h in enumerate(s.hot)) / total for k in range(3)]
        hub = mix(INK, QColor(*map(round, rgb)), s.mark_t)
    hub_r = 18 + 21 * max(0.0, min(1.0, s.mark_t))
    step = 360 / len(s.items)
    for i, hot in enumerate(s.hot):
        drop_r = 26 * (1 + 0.2 * hot)
        if hot > 0.02:   # liquid neck between the center drop and this one, drawn along +x
            a, b = math.radians(46 * hot), math.radians(52 * hot)
            x1, y1 = hub_r * math.cos(a), hub_r * math.sin(a)
            x2, y2 = 88 - drop_r * math.cos(b), drop_r * math.sin(b)
            k = (x2 - x1) * 0.5
            neck = QPainterPath(QPointF(x1, y1))
            neck.cubicTo(x1 + k * math.sin(a), y1 - k * math.cos(a),
                         x2 - k * math.sin(b), y2 - k * math.cos(b), x2, y2)
            neck.lineTo(x2, -y2)
            neck.cubicTo(x2 - k * math.sin(b), -y2 + k * math.cos(b),
                         x1 + k * math.sin(a), -y1 + k * math.cos(a), x1, -y1)
            neck.closeSubpath()
            p.save()
            p.rotate(i * step - 90)
            p.setPen(QPen(hub, 1))
            p.setBrush(hub)
            p.drawPath(neck)
            p.restore()
        disc(p, spot(s, i, 88), drop_r, paint(i))
    disc(p, QPointF(0, 0), hub_r, hub)
    for i, hot in enumerate(s.hot):
        icon(p, s, i, spot(s, i, 88), 18 * (1 + 0.15 * hot), INK)
    label(p, s, INK, px=12, width=66)


def draw_paleta(p, s):
    for i, hot in enumerate(s.hot):
        path = wedge(s, i, 58, 108, 5)
        p.save()
        p.translate(spot(s, i, 12 * hot))
        path_shadow(p, path)
        p.setPen(QPen(paint(i), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(paint(i))
        p.drawPath(path)
        icon(p, s, i, spot(s, i, 84), 20, INK)
        p.restore()
    if s.sel is not None:
        label(p, s, INK, paint(s.sel), width=76)


def draw_botao(p, s):
    zero = QPointF(0, 0)
    round_shadow(p, zero, 66, 24, 90)
    disc(p, zero, 66, QColor(24, 24, 27), QColor(255, 255, 255, 34))
    for i, hot in enumerate(s.hot):
        disc(p, spot(s, i, 55), 2.5 + 3 * hot, QColor(255, 255, 255, round(130 + 125 * hot)))
    if s.sel is not None:
        icon(p, s, s.sel, QPointF(0, -17), 23, WHITE)
        label(p, s, WHITE, y=17, px=12, width=70)


STYLES = {   # config name: (menu name, draw function)
    "disco": ("Disco", draw_disco),
    "bolhas": ("Bolhas", draw_bolhas),
    "aro": ("Aro", draw_aro),
    "gotas": ("Gotas", draw_gotas),
    "paleta": ("Paleta", draw_paleta),
    "botao": ("Botão", draw_botao),
}

"""Writes every logo idea to dist/: a symbol (256 x 256) and the name drawn from strokes."""
import math
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dist")
VIOLET, CORAL, INK, PAPER = "#a58bff", "#ff6b5e", "#1d1b24", "#f5f3fa"


def neck(ax, ay, ar, bx, by, br, spread_a=48, spread_b=52):
    """The liquid bridge between two drops, as a closed path."""
    turn, dist = math.atan2(by - ay, bx - ax), math.hypot(bx - ax, by - ay)
    a, b = math.radians(spread_a), math.radians(spread_b)
    x1, y1, x2, y2 = ar * math.cos(a), ar * math.sin(a), dist - br * math.cos(b), br * math.sin(b)
    k = (x2 - x1) * .5
    pts = [(x1, y1), (x1 + k * math.sin(a), y1 - k * math.cos(a)), (x2 - k * math.sin(b), y2 - k * math.cos(b)), (x2, y2),
           (x2, -y2), (x2 - k * math.sin(b), -y2 + k * math.cos(b)), (x1 + k * math.sin(a), -y1 + k * math.cos(a)), (x1, -y1)]
    p = [f"{ax + x * math.cos(turn) - y * math.sin(turn):.2f} {ay + x * math.sin(turn) + y * math.cos(turn):.2f}" for x, y in pts]
    return f"M{p[0]}C{p[1]} {p[2]} {p[3]}L{p[4]}C{p[5]} {p[6]} {p[7]}Z"


def anel():
    """Eight drops; the center runs to one of them, as in the app's ring."""
    out = ""
    for i in range(8):
        t = math.radians(45 * i)
        x, y = 128 + 84 * math.sin(t), 128 - 84 * math.cos(t)
        if i == 1:
            out += f'<path d="{neck(128, 128, 36, x, y, 26)}" fill="{CORAL}"/><circle cx="{x:.2f}" cy="{y:.2f}" r="26" fill="{CORAL}"/>'
        else:
            out += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="20" fill="{VIOLET}"/>'
    return out + f'<circle cx="128" cy="128" r="36" fill="{CORAL}"/>'


def gota():
    """A drop that is also a pointer, with the ring inside."""
    px, py, cx, cy, r = 42, 42, 144, 144, 74
    d, base = math.hypot(cx - px, cy - py), math.atan2(py - cy, px - cx)
    open_ = math.acos(r / d)
    a, b = base + open_, base - open_
    ax, ay, bx, by = cx + r * math.cos(a), cy + r * math.sin(a), cx + r * math.cos(b), cy + r * math.sin(b)
    return (f'<path d="M{px} {py}L{ax:.2f} {ay:.2f}A{r} {r} 0 1 1 {bx:.2f} {by:.2f}Z" fill="{VIOLET}" stroke="{VIOLET}" stroke-width="20" stroke-linejoin="round"/>'
            f'<circle cx="{cx}" cy="{cy}" r="46" fill="var(--bg,{INK})"/><circle cx="{cx}" cy="{cy}" r="21" fill="{CORAL}"/>')


def salto():
    """One drop leaping to another: devices going from one computer to the next."""
    a, b = (80, 166, 44), (172, 98, 60)
    return (f'<path d="{neck(*a, *b, 58, 50)}" fill="{VIOLET}"/><circle cx="{a[0]}" cy="{a[1]}" r="{a[2]}" fill="{VIOLET}"/>'
            f'<circle cx="{b[0]}" cy="{b[1]}" r="{b[2]}" fill="{VIOLET}"/><circle cx="{b[0]}" cy="{b[1]}" r="28" fill="{CORAL}"/>')


def roda():
    """The ring seen as a mouse, with its wheel."""
    return (f'<rect x="58" y="34" width="140" height="188" rx="70" fill="none" stroke="{VIOLET}" stroke-width="28"/>'
            f'<rect x="113" y="72" width="30" height="58" rx="15" fill="{CORAL}"/>')


def name(ink, accent=VIOLET, dot=CORAL):
    """logite, single-stroke geometric letters. The o is the ring; the dot of the i is a drop."""
    s = f'fill="none" stroke="{ink}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"'
    return (f'<g {s}><path d="M10 22V100"/><circle cx="60" cy="75" r="25" stroke="{accent}"/>'
            f'<circle cx="135" cy="75" r="25"/><path d="M160 52V103A25 25 0 0 1 117 121"/><path d="M186 52V100"/>'
            f'<path d="M220 32V86A14 14 0 0 0 234 100H239M210 52H238"/><path d="M259 75H308A25 25 0 1 0 300 94"/></g>'
            f'<circle cx="186" cy="27" r="9.5" fill="{dot}"/>')


IDEAS = {"a-anel": anel, "b-gota": gota, "c-salto": salto, "d-roda": roda}


def svg(body, box):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{body}</svg>'


def tile(symbol):
    """App icon: the symbol on a rounded dark tile."""
    return svg(f'<rect width="256" height="256" rx="58" fill="{INK}"/><g transform="translate(128 128) scale(.82) translate(-128 -128)">{symbol}</g>', "0 0 256 256")


if __name__ == "__main__":
    files = {}
    for key, draw in IDEAS.items():
        files[f"{key}-simbolo"] = svg(draw(), "0 0 256 256")
        files[f"{key}-icone"] = tile(draw())
    for tone, ink in (("escuro", PAPER), ("claro", INK)):
        files[f"nome-fundo-{tone}"] = svg(name(ink), "0 10 320 130")
    for f, text in files.items():
        with open(os.path.join(OUT, f + ".svg"), "w", encoding="utf-8", newline="\n") as out:
            out.write(text)

"""Writes dist/mouse-flat.svg (matches the keyboard drawing) and dist/mouse-shaded.svg."""
import os
from shapes import *

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dist")


def wheel(w, base, metal, line, across=True, gap=False, light=""):
    (cx, cy), (sx, sy), turn = w["c"], w["size"], w["turn"]
    x, y = cx - sx / 2, cy - sy / 2
    lines = "".join(f"M{x+2.5} {y+4+i*3.6:.1f}h{sx-5}" for i in range(int((sy - 6) / 3.6) + 1)) if across else \
            "".join(f"M{x+3+i*2.85:.1f} {y+3}v{sy-6}" for i in range(int((sx - 5) / 2.85) + 1))
    g = f'<g transform="rotate({turn} {cx} {cy})"><rect x="{x-3}" y="{y-3}" width="{sx+6}" height="{sy+6}" rx="6" fill="{base}"/>'
    g += f'<rect x="{x}" y="{y}" width="{sx}" height="{sy}" rx="4.5" fill="{metal}"/><path d="{lines}" stroke="{line}" stroke-width="1.3" fill="none"/>{light}'
    if gap:
        g += f'<rect x="{x}" y="{cy-2}" width="{sx}" height="4" fill="{base}"/>'
    return g + "</g>"


def flat():
    d = "#1b1a21"
    seam = "".join(f'<path d="{s}"/>' for s in SEAMS)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">
<defs><clipPath id="mb"><path d="{BODY}"/></clipPath></defs>
<path d="{BODY}" fill="#3b3846"/>
<g clip-path="url(#mb)"><path d="{REST}" fill="#2d2b35"/><path d="{WALL}" fill="#4d4a5a"/><path d="{RIM}" fill="#5f5b6e"/>
<g fill="none" stroke="#3a3743" stroke-width="5" stroke-linecap="round">{"".join(f'<path d="{s}"/>' for s in STREAKS[2:3])}</g>
<g fill="none" stroke="{d}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">{seam}</g>
<path d="M95 40C109 76 129 126 143 165C153 195 165 225 168 245" fill="none" stroke="#7b778a" stroke-width="1.6"/></g>
{wheel(WHEEL, d, "#c9c5d4", "#6d697c")}
<path d="{TOP}" fill="#25232c" stroke="{d}" stroke-width="1.6"/>
<path d="{FORWARD}" fill="#6a6679" stroke="{d}" stroke-width="1.6"/><path d="{BACK}" fill="#6a6679" stroke="{d}" stroke-width="1.6"/>
{wheel(THUMB, d, "#c9c5d4", "#6d697c", across=False, gap=True)}
<path d="M{LED[0][0]} {LED[0][1]}L{LED[1][0]} {LED[1][1]}" stroke="#a8d82f" stroke-width="3" stroke-linecap="round"/>
<path d="{BODY}" fill="none" stroke="#8d899c" stroke-width="1.6"/></svg>'''


def shaded():
    d = "#0f0e13"
    seam = "".join(f'<path d="{s}"/>' for s in SEAMS)
    metal = "url(#mm)"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">
<defs><clipPath id="sb"><path d="{BODY}"/></clipPath><clipPath id="sr"><path d="{REST}"/></clipPath>
<radialGradient id="mt" gradientUnits="userSpaceOnUse" cx="185" cy="190" r="235"><stop stop-color="#6a6779"/><stop offset=".45" stop-color="#4a4755"/><stop offset="1" stop-color="#24222b"/></radialGradient>
<radialGradient id="mr" gradientUnits="userSpaceOnUse" cx="62" cy="235" r="150"><stop stop-color="#211f27"/><stop offset=".6" stop-color="#312f3a"/><stop offset="1" stop-color="#46434f"/></radialGradient>
<linearGradient id="mw" gradientUnits="userSpaceOnUse" x1="92" y1="120" x2="140" y2="104"><stop stop-color="#45424f"/><stop offset=".55" stop-color="#8b8799"/><stop offset="1" stop-color="#4b4856"/></linearGradient>
<linearGradient id="mi" gradientUnits="userSpaceOnUse" x1="20" y1="320" x2="205" y2="400"><stop stop-color="#5c5969"/><stop offset=".55" stop-color="#a9a5b6"/><stop offset="1" stop-color="#4f4c5b"/></linearGradient>
<linearGradient id="mm"><stop stop-color="#7d798b"/><stop offset=".35" stop-color="#f1eff6"/><stop offset=".6" stop-color="#c3bfcd"/><stop offset="1" stop-color="#6a6778"/></linearGradient>
<linearGradient id="mb1" x1="0" x2="1"><stop stop-color="#807c8f"/><stop offset="1" stop-color="#3a3743"/></linearGradient>
<filter id="s6" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="6"/></filter><filter id="s2" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="1.6"/></filter></defs>
<path d="{BODY}" fill="url(#mt)"/>
<g clip-path="url(#sb)"><path d="{REST}" fill="url(#mr)"/>
<g clip-path="url(#sr)" fill="none" stroke-linecap="round" filter="url(#s2)">{"".join(f'<path d="{s}" stroke="#6b6779" stroke-width="5" opacity=".16"/><path d="{s}" transform="translate(-6 3)" stroke="#121117" stroke-width="5" opacity=".2"/>' for s in STREAKS)}</g>
<path d="{REST}" fill="none" stroke="#18171d" stroke-width="7" opacity=".4" filter="url(#s2)"/>
<path d="{WALL}" fill="url(#mw)"/><path d="{RIM}" fill="url(#mi)"/>
<path d="M20 309C58 343 108 374 150 388C174 396 191 394 205 387" fill="none" stroke="{d}" stroke-width="1.6"/>
<path d="M205 60C232 110 246 180 248 250C240 310 222 350 200 384" fill="none" stroke="#9490a3" stroke-width="10" opacity=".28" filter="url(#s6)"/>
<path d="M118 30C150 100 172 150 196 240" fill="none" stroke="#b1adc0" stroke-width="16" opacity=".2" filter="url(#s6)"/>
<g fill="none" stroke="#9a96a9" stroke-width="1" opacity=".55" transform="translate(1.6 1.2)">{seam}</g>
<g fill="none" stroke="{d}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">{seam}</g>
<path d="M95 38C109 76 129 126 143 165C153 195 165 225 168 245C170 262 162 270 153 269" fill="none" stroke="{d}" stroke-width="2.4"/>
<path d="M98 36C112 74 132 124 146 163C156 193 167 223 170 243" fill="none" stroke="#b6b2c4" stroke-width="1.6" opacity=".8"/>
<path d="M98 135C107 141 113 161 119 180L136 232C140 248 142 260 150 268" fill="none" stroke="{d}" stroke-width="1.6"/></g>
{wheel(WHEEL, d, metal, "#4a4756")}
<path d="{TOP}" fill="url(#mb1)" stroke="{d}" stroke-width="1.6"/>
<path d="{FORWARD}" fill="url(#mb1)" stroke="{d}" stroke-width="1.6"/><path d="{BACK}" fill="url(#mb1)" stroke="{d}" stroke-width="1.6"/>
{wheel(THUMB, d, metal, "#4a4756", across=False, gap=True)}
<path d="M{LED[0][0]} {LED[0][1]}L{LED[1][0]} {LED[1][1]}" stroke="#a8d82f" stroke-width="3" stroke-linecap="round"/>
<path d="{BODY}" fill="none" stroke="#a19db0" stroke-width="1.2" opacity=".7"/></svg>'''


for name, svg in (("flat", flat()), ("shaded", shaded())):
    with open(os.path.join(OUT, f"mouse-{name}.svg"), "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)

# The app draws the flat version inline, with its own clickable dots on top.
inner = flat().split(">", 1)[1].rsplit("</svg>", 1)[0].replace("\n", "")
shadow = f'<path d="{BODY}" transform="translate(6 8)" fill="#17161c40"/>'
with open(os.path.join(OUT, "..", "..", "..", "ui", "mouse.js"), "w", encoding="utf-8", newline="\n") as f:
    f.write("// Generated by assets/mouse/src/make_svg.py: do not edit.\n"
            f"const MOUSE = `{shadow}{inner}`;\nconst MOUSE_DOTS = {[list(d) for d in DOTS]};\n")

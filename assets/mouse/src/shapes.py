"""Geometry of the mouse, in one 280 x 420 space shared by the SVGs and the Blender model.
Original drawing, measured from a top view of the device."""
import re

W, H = 280, 420
BODY = ("M107 18C140 19 185 33 205 52C225 75 240 115 250 165C258 200 260 235 258 262C254 295 246 318 236 340"
        "C228 356 214 376 205 391C196 404 180 408 165 406C140 402 115 390 95 380C70 367 45 352 32 338"
        "C22 326 19 312 19 298C18 270 17 235 20 212C26 190 48 170 72 154C84 144 92 139 97 134"
        "C97 118 94 100 92 76C91 62 91 45 94 34C97 22 100 18 107 18Z")
# side wall under the left button, holding the thumb wheel
WALL = ("M94 38C108 75 128 125 142 165C152 195 164 225 167 245C169 262 160 270 152 268C143 266 140 250 135 232"
        "L118 180C112 160 106 140 97 134C97 118 94 100 92 76C91 62 91 48 94 38Z")
# rubber area where the thumb rests
REST = ("M97 134C106 140 112 160 118 180L135 232C140 250 143 262 147 276C153 312 146 352 128 393"
        "C70 380 10 340 10 298L10 200Z")
RIM = ("M20 309C58 343 108 374 150 388C174 396 191 394 205 387L215 420L0 420L0 309Z")
SEAMS = ["M149 26L165 57", "M153 57L190 147Q192 152 187 154L150 163Q144 165 142 170",
         "M153 57Q154 55 160 56L176 59Q181 60 183 66L217 150Q219 157 224 160L252 177"]
STREAKS = ["M58 176C70 250 104 322 166 384", "M78 168C88 244 122 318 186 382", "M40 196C50 262 78 322 132 374"]
FORWARD = "M99 176Q98 172 102 171L105 171Q107 171 108 174L118 204Q119 207 116 208L112 210Q109 211 108 208Z"
BACK = "M111 217Q110 214 113 213L117 211Q120 210 121 213L133 248Q134 252 131 253L127 254Q124 255 123 252Z"
TOP = "M201 154Q200 150 204 150L208 149Q211 149 212 152L220 173Q221 177 217 177L212 178Q209 178 208 175Z"
WHEEL = dict(c=(182, 95), size=(18, 54), turn=-23)
THUMB = dict(c=(138, 202), size=(23, 54), turn=-16)
LED = ((152, 240), (155, 250))
# where each control is, in the app's order: wheel, top, forward, thumb wheel, back, thumb
DOTS = [(182, 95), (210, 164), (108, 190), (139, 202), (122, 233), (50, 246)]


def flatten(path, steps=24):
    """M, L, C, Q, Z with absolute coordinates -> list of points."""
    out, pen = [], (0, 0)
    for cmd, args in re.findall(r"([MLCQZ])([^MLCQZ]*)", path):
        n = [float(v) for v in re.findall(r"-?[\d.]+", args)]
        p = list(zip(n[::2], n[1::2]))
        if cmd in "ML":
            out += p
        elif cmd == "C":
            for k in range(0, len(p), 3):
                a, b, c, d = pen, *p[k:k + 3]
                for i in range(1, steps + 1):
                    t = i / steps; u = 1 - t
                    out.append(tuple(u**3*a[j] + 3*u*u*t*b[j] + 3*u*t*t*c[j] + t**3*d[j] for j in (0, 1)))
                pen = d
        elif cmd == "Q":
            for k in range(0, len(p), 2):
                a, b, c = pen, *p[k:k + 2]
                for i in range(1, steps + 1):
                    t = i / steps; u = 1 - t
                    out.append(tuple(u*u*a[j] + 2*u*t*b[j] + t*t*c[j] for j in (0, 1)))
                pen = c
        if out:
            pen = out[-1]
    return out

"""Relief of the mouse body, written to height.npz for Blender."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapes import *

S = 3      # samples per unit
HERE = os.path.dirname(os.path.abspath(__file__))


def mask(path, blur=0):
    im = Image.new("L", (W * S, H * S))
    ImageDraw.Draw(im).polygon([(x * S, y * S) for x, y in flatten(path)], fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(blur * S)) if blur else im) / 255.0


def lines(paths, width, blur):
    im = Image.new("L", (W * S, H * S))
    for p in paths:
        ImageDraw.Draw(im).line([(x * S, y * S) for x, y in flatten(p)], fill=255, width=round(width * S), joint="curve")
    return np.asarray(im.filter(ImageFilter.GaussianBlur(blur * S))) / 255.0


def slot(w, grow):
    (cx, cy), (sx, sy), turn = w["c"], w["size"], np.radians(w["turn"])
    pts = [(cx + a * np.cos(turn) - b * np.sin(turn), cy + a * np.sin(turn) + b * np.cos(turn))
           for a, b in ((-sx/2-grow, -sy/2-grow), (sx/2+grow, -sy/2-grow), (sx/2+grow, sy/2+grow), (-sx/2-grow, sy/2+grow))]
    return mask("M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + "Z", 0.5)


def inflate(m):
    """Solve a membrane over the outline (coarse to fine); its square root is a soft dome."""
    h = None
    for k in (16, 8, 4, 2):
        size = (W * S // k, H * S // k)
        inside = np.asarray(Image.fromarray((m * 255).astype("uint8")).resize(size, Image.BOX)) > 127
        h = np.zeros(size[::-1]) if h is None else np.asarray(Image.fromarray(h.astype("float32")).resize(size, Image.BILINEAR)) * 1.0
        for _ in range(1500 if k == 16 else 500):
            n = np.zeros_like(h)
            n[1:-1, 1:-1] = (h[:-2, 1:-1] + h[2:, 1:-1] + h[1:-1, :-2] + h[1:-1, 2:] + (k / S) ** 2) / 4
            h = n * inside
    h = np.asarray(Image.fromarray(np.sqrt(h / h.max()).astype("float32")).resize((W * S, H * S), Image.BICUBIC))
    return h


body = mask(BODY)
wide = mask(BODY, 1.5) > .02      # a little larger: the outline is cut cleanly after rendering
z = 62 * inflate(wide * 1.0)
yy, xx = np.mgrid[0:H * S, 0:W * S] / S
z -= 9 * mask(WALL, 1.2) + 12 * mask(REST, 2.2)                       # step down to the side
z -= 9 * np.exp(-(((xx - 62) / 46) ** 2 + ((yy - 240) / 70) ** 2))     # hollow for the thumb
z -= 3.4 * lines(SEAMS, 1.5, 0.4) + 1.5 * lines(["M20 309C58 343 108 374 150 388C174 396 191 394 205 387"], 1.2, 0.35)
z -= 0.45 * lines(STREAKS, 4, 1.8) * mask(REST, 3) * (1 - mask(RIM, 2))
for b in (FORWARD, BACK, TOP):
    z += 3.4 * mask(b, 0.7) - 2.6 * (lines([b + "L" + b[1:].split("Q")[0]], 1.4, 0.4))
z -= 9 * slot(WHEEL, 2.4) + 9 * slot(THUMB, 2.4)
np.savez_compressed(os.path.join(HERE, "height.npz"), z=z.astype("float32"), body=wide.astype("float32"),
                    dark=mask(TOP, .3).astype("float32"), keys=np.maximum(mask(FORWARD, .3), mask(BACK, .3)).astype("float32"),
                    rest=mask(REST, .6).astype("float32"), rim=mask(RIM).astype("float32"), wall=mask(WALL, .6).astype("float32"))

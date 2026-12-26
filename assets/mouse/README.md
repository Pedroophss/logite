# MX Master 3S drawing

Original drawing of the mouse seen from above, measured from a reference screenshot. One geometry
(`src/shapes.py`, 280 x 420 units) feeds every version, so controls sit in the same place in all.

| File | Made by |
|---|---|
| `dist/mouse-flat.svg`, `dist/mouse-shaded.svg` | `python src/make_svg.py` |
| `dist/mouse-3d.png` (840 x 1260, transparent) | `python src/height.py`, `blender -b -P src/render.py`, `python src/cut.py` |
| `preview/compare.png` | `python src/preview.py` |

Needs Python with numpy, Pillow and PySide6, and Blender 5.0 (Cycles, 64 samples). `src/mouse.blend`
is the editable scene. `DOTS` in `shapes.py` lists the position of each control.

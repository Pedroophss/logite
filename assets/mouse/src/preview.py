"""Writes preview/compare.png: every version as the app shows it, large and small."""
import os, sys, time
from PySide6.QtCore import QUrl, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from shapes import DOTS
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
items = [("A", "Vetor chapado", "mouse-flat.svg"), ("B", "Vetor com luz", "mouse-shaded.svg"), ("C", "3D no Blender", "mouse-3d.png")]
dots = "".join(f'<circle cx="{x}" cy="{y}" r="6" fill="#fff" stroke="#17161c" stroke-width="1.5"/>' for x, y in DOTS)
html = "<style>body{margin:0;font:600 20px Segoe UI;display:grid;grid-template-columns:repeat(3,1fr);color:#17161c;background:#cdbdff}section{padding:16px;text-align:center}.d{background:#1d1b24;color:#fff}.w{position:relative;width:300px;height:450px;margin:auto}.w img,.w svg{position:absolute;inset:0;width:300px;height:450px}img.s{width:64px;height:96px}</style>"
for tag, name, f in items:
    if os.path.exists(f"{ROOT}/dist/{f}"):
        html += f'<section>{tag}: {name}<div class="w"><img src="dist/{f}"></div></section>'
for tag, name, f in items:
    if os.path.exists(f"{ROOT}/dist/{f}"):
        html += f'<section class="d"><div class="w"><img src="dist/{f}"><svg viewBox="0 0 280 420">{dots}</svg></div><img class="s" src="dist/{f}"></section>'
open(f"{ROOT}/preview/compare.html", "w", encoding="utf-8").write('<meta charset="utf-8"><base href="../">' + html)
app = QApplication([])
v = QWebEngineView(); v.setAttribute(Qt.WA_ShowWithoutActivating); v.resize(1140, 1130); v.move(-3000, 0)
v.setZoomFactor(.72); v.resize(860, 850); v.load(QUrl.fromLocalFile(f"{ROOT}/preview/compare.html")); v.show()
end = time.time() + 4
while time.time() < end: app.processEvents(); time.sleep(.01)
v.grab().save(f"{ROOT}/preview/compare.png"); os._exit(0)

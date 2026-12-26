"""Writes preview/ideas.png: each idea as icon, with the name on dark and light, and at 48/32/16 px."""
import os, time
from PySide6.QtCore import QUrl, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from make_logo import *
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
names = {"a-anel": "A: Anel", "b-gota": "B: Gota-cursor", "c-salto": "C: Salto", "d-roda": "D: Roda"}
row = ""
for k, draw in IDEAS.items():
    lock = lambda bg, ink: f'<div class="l" style="background:{bg};--bg:{bg}"><svg viewBox="0 0 256 256" width="78">{draw()}</svg><svg viewBox="0 10 320 130" width="170">{name(ink)}</svg></div>'
    small = "".join(f'<img src="../dist/{k}-icone.svg" width="{s}" height="{s}">' for s in (48, 32, 24, 16))
    row += f'<section><h2>{names[k]}</h2><img src="../dist/{k}-icone.svg" width="190"><div>{lock("#1d1b24", PAPER)}{lock("#ffffff", INK)}</div><div class="s">{small}</div></section>'
open(f"{ROOT}/preview/ideas.html", "w", encoding="utf-8").write('<meta charset="utf-8"><style>body{margin:0;background:#cdbdff;font:15px Segoe UI;color:#17161c}section{display:grid;grid-template-columns:150px 210px 300px 196px;gap:22px;align-items:center;padding:14px 24px;border-bottom:1px solid #0002}h2{margin:0;font-size:21px}.l{display:flex;gap:14px;align-items:center;padding:8px 16px;border-radius:12px;margin:6px 0}.s{display:flex;gap:14px;align-items:center;background:#0e0d12;padding:14px;border-radius:10px}</style>' + row)
app = QApplication([])
v = QWebEngineView(); v.setAttribute(Qt.WA_ShowWithoutActivating); v.resize(940, 880); v.move(-3000, 0)
v.setZoomFactor(.88); v.resize(880, 850); v.load(QUrl.fromLocalFile(f"{ROOT}/preview/ideas.html")); v.show()
end = time.time() + 3
while time.time() < end: app.processEvents(); time.sleep(.01)
v.grab().save(f"{ROOT}/preview/ideas.png"); os._exit(0)

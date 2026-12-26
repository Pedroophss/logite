"""Cuts the render along the exact outline, smoothly, and writes dist/mouse-3d.png."""
import os
from PIL import Image, ImageChops, ImageDraw
from shapes import *
HERE = os.path.dirname(os.path.abspath(__file__))
im = Image.open(os.path.join(HERE, "raw.png")).convert("RGBA")
k = 4
edge = Image.new("L", (im.width * k, im.height * k))
s = edge.width / W
ImageDraw.Draw(edge).polygon([(x * s, y * s) for x, y in flatten(BODY)], fill=255)
edge = edge.resize(im.size, Image.LANCZOS)
im.putalpha(ImageChops.multiply(im.getchannel("A"), edge))
im.save(os.path.join(HERE, "..", "dist", "mouse-3d.png"), optimize=True)

"""Draws ui/recast.ico: two offset sheets, one becoming the other."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024
im = Image.new("RGBA", (S, S))
d = ImageDraw.Draw(im)
d.rounded_rectangle((40, 40, S - 40, S - 40), 220, fill="#14694a")
d.rounded_rectangle((230, 210, 610, 650), 70, outline="#9fdcc2", width=56)
d.rounded_rectangle((400, 360, 794, 814), 70, fill="#ffffff")
d.polygon([(535, 480), (535, 694), (705, 587)], fill="#14694a")
im.save(Path(__file__).parent / "ui" / "recast.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

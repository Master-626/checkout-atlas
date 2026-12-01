"""Build the social cover from the actual browser screenshot and Relay report.

Developer-only: requires Pillow and Georgia/Segoe UI/Consolas or DejaVu fonts.
python tools/make_cover.py docs/demo.html docs/media/workbench.png docs/media/cover.png
"""
import argparse
from functools import lru_cache
from html.parser import HTMLParser
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


class Island(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "script" and dict(attrs).get("id") == "atlas-data"

    def handle_data(self, data):
        if self.inside:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.inside = False


def create(report: Path, screenshot: Path, dest: Path):
    parser = Island()
    parser.feed(report.read_text(encoding="utf-8"))
    data = json.loads("".join(parser.parts))
    commits = data["commits"]
    assert commits and data["run"]["ref"] == "main"
    w, h, scale = 1280, 640, 2
    bg, ink, mint, accent = "#102e3b", "#faf6e8", "#9ad6bd", "#f1aa73"
    paper = Image.new("RGB", (w * scale, h * scale), bg)
    d = ImageDraw.Draw(paper)

    @lru_cache()
    def font(kind, size):
        for name in {"title": ["georgia.ttf", "DejaVuSerif.ttf"],
                     "sans": ["segoeui.ttf", "DejaVuSans.ttf"],
                     "bold": ["segoeuib.ttf", "DejaVuSans-Bold.ttf"],
                     "mono": ["consola.ttf", "DejaVuSansMono.ttf"]}[kind]:
            try:
                return ImageFont.truetype(name, int(size * scale))
            except OSError:
                pass
        raise RuntimeError("Please install a supported font.")

    def line(points, color, width=1):
        d.line([(round(x * scale), round(y * scale)) for x, y in points],
               fill=color, width=max(1, round(width * scale)), joint="curve")

    def rect(box, fill, radius=0, outline=None):
        d.rounded_rectangle([round(v*scale) for v in box], radius=round(radius*scale),
                            fill=fill, outline=outline, width=scale)

    def text(x, y, s, kind, size, color=ink):
        d.text((int(x * scale), int(y * scale)), s, font=font(kind, size),
               fill=color, anchor="lt", stroke_width=0)

    def slash(x, y):
        line([(x, y+18), (x+8, y+2), (x+12, y+10), (x+18, y), (x+27, y+18)], mint, 2)
        line([(x+1, y+19), (x+8, y+13), (x+14, y+17), (x+19, y+9), (x+26, y+19)], mint, 1)

    # Contours are an original field-guide motif, not a synthetic product UI.
    for k in range(24):
        pts = []
        radius = 83 + 14 * k
        for n in range(257):
            a = math.tau*n/256
            r = radius*(1 + .10*math.sin(3*a+.5) + .08*math.sin(5*a+1.1))
            pts.append((1150+r*math.cos(a)*1.55, 247+r*math.sin(a)))
        line(pts, "#29505a" if k % 5 == 0 else "#1a414c", 1.15 if k % 5 == 0 else .65)

    slash(48, 39)
    text(89, 42, "GIT PORTABILITY WORKBENCH", "mono", 16, mint)
    line([(47, 80), (1233, 80)], "#3d5b61", 1)
    text(46, 122, "Checkout", "title", 87)
    text(46, 216, "Atlas", "title", 101)
    text(51, 349, "Trace filename risks", "sans", 31)
    text(51, 389, "through Git history.", "sans", 31)
    # A miniature route drawn directly from the indexed first-parent snapshots.
    counts = [c["finding_count"] for c in commits]
    xs = [55 + i*285/max(1,len(counts)-1) for i in range(len(counts))]
    ys = [505 - (n - min(counts))*26/max(1,max(counts)-min(counts)) for n in counts]
    line(list(zip(xs,ys)), accent, 2)
    for x,y in zip(xs,ys):
        d.ellipse([int(v*scale) for v in (x-3.3,y-3.3,x+3.3,y+3.3)], fill=bg, outline=accent,width=2*scale)
    text(51, 523, f"{len(counts)} commits  /  {counts[-1]} risk at tip", "mono", 15, "#b7ccc7")

    sx, sy, sw = 478, 124, 750
    with Image.open(screenshot) as raw:
        frame = raw.convert("RGB")
        sh = round(sw*frame.height/frame.width)
        shot = frame.resize((sw*scale,sh*scale),Image.Resampling.LANCZOS)
    # A real browser image inside a restrained figure frame, not a redraw.
    rect((sx-5,sy-5,sx+sw+5,sy+sh+5), "#709b95", 6)
    rect((sx-3,sy-3,sx+sw+3,sy+sh+3), "#c4d7ce", 4)
    paper.paste(shot,(sx*scale,sy*scale))
    text(sx, 98, "FIG. 01    RELAY / MAIN", "mono", 13, "#bbd0c9")
    line([(47, 607), (1233, 607)], "#3d5b61", 1)
    text(49, 620, "PR gate   /   History index   /   Offline report", "mono", 13, "#c2cec7")
    tip=commits[-1]["oid"][:9]
    text(1050, 620, "RELAY @ " + tip, "mono", 13, "#c2cec7")
    paper.resize((w,h),Image.Resampling.LANCZOS).save(dest,optimize=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("report","screenshot","output"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    create(args.report,args.screenshot,args.output)

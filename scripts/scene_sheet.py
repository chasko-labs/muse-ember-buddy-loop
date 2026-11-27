"""contact sheets for a scene batch: the pick per scene with Ember's score, and the full 4-seed grid per scene.
writes docs/img/scenes-<model>-picks.jpg and data/renders/.../sheet-<model>-all.jpg. usage: python3 scripts/scene_sheet.py <model>"""
import json, sys
from PIL import ImageDraw, ImageFont
from common import *

M = sys.argv[1]
REC, IMG = ROOT / "renders/txt2img+lora" / M, DATA / "renders/txt2img+lora" / M
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
rounds = sorted(d for d in REC.iterdir() if (d / "scores.json").exists())
tw = 340; cols = 3
picks = Image.new("RGB", (cols * tw, ((len(rounds) + cols - 1) // cols) * (tw + 30)), "#00002a"); d = ImageDraw.Draw(picks)
grid = Image.new("RGB", (4 * 256 + 150, len(rounds) * 256), "#111"); g = ImageDraw.Draw(grid)
for i, rd in enumerate(rounds):
    sc = json.load(open(rd / "scores.json")); best = sc[0]
    scene = best["file"].split("-txt2img")[0]
    im = Image.open(IMG / rd.name / best["file"]).convert("RGB"); im.thumbnail((tw - 6, tw - 6))
    x, y = (i % cols) * tw, (i // cols) * (tw + 30)
    picks.paste(im, (x + 3, y + 3))
    d.text((x + 8, y + tw + 4), f"{scene}  {best['score']}/7  r{rd.name[-2:]}", fill="#ff9900", font=F)
    g.text((8, i * 256 + 118), scene, fill="#ff9900", font=F)
    for k, r in enumerate(sorted(sc, key=lambda r: r["file"])):
        t = Image.open(IMG / rd.name / r["file"]).convert("RGB"); t.thumbnail((252, 252))
        grid.paste(t, (150 + k * 256, i * 256 + 2)); g.text((154 + k * 256, i * 256 + 4), f"{r['score']}/7", fill="#ffffff", font=F)
(ROOT / "docs/img").mkdir(parents=True, exist_ok=True)
picks.save(ROOT / f"docs/img/scenes-{M}-picks.jpg", quality=84)
grid.save(IMG / f"sheet-{M}-all.jpg", quality=80)
print("wrote", ROOT / f"docs/img/scenes-{M}-picks.jpg")

"""build the README figures in docs/img/ from a run's real outputs. every input is already exif-free; outputs are jpeg
saved without exif. usage: TREATMENT_PHOTO=<file name> python3 scripts/readme_figures.py"""
import json, os, re, sys, collections as C
from PIL import Image, ImageDraw, ImageFont
from common import *

OUT = ROOT / "docs/img"
NAVY, ORANGE, WHITE, GREY = "#00002a", "#ff9900", "#ffffff", "#9a9ab0"


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        try: return ImageFont.truetype(f, size)
        except OSError: pass
    return ImageFont.load_default()


def fit(im, w, h):
    im = im.convert("RGB"); im.thumbnail((w, h)); bg = Image.new("RGB", (w, h), NAVY)
    bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2)); return bg


def save(im, name):
    OUT.mkdir(parents=True, exist_ok=True); im.save(OUT / name, "JPEG", quality=84, optimize=True); print(name, im.size)


def labeled(cells, labels, w, h, title=None, sub=None):
    top = 70 if title else 0
    sheet = Image.new("RGB", (w * len(cells), h + top + 44), NAVY); d = ImageDraw.Draw(sheet)
    if title:
        d.text((20, 14), title, fill=WHITE, font=font(26))
        if sub: d.text((20, 46), sub, fill=GREY, font=font(16))
    for i, (im, lab) in enumerate(zip(cells, labels)):
        sheet.paste(fit(im, w - 8, h), (i * w + 4, top))
        d.text((i * w + 14, top + h + 10), lab, fill=ORANGE, font=font(18))
    return sheet


def best_of(track):
    sc = json.load(open(DATA / "checkpoints" / track / "scores.json"))
    st, r = max(((s, r) for s, v in sc.items() for r in v["renders"]), key=lambda x: (x[1]["score"], -int(x[0])))
    return st, r, DATA / "checkpoints" / track / "samples" / r["file"]

d_step, d_best, d_img = best_of("drawn"); r_step, r_best, r_img = best_of("real")

# hero: real buddy, the 7-point target, the trained render
hero = labeled([Image.open(DATA / "selected" / sorted(p.name for p in (DATA / "selected").glob("*.png"))[3]),
                Image.open(d_img), Image.open(r_img)],
               ["one of 987 real photos", f"drawn LoRA, step {d_step}: {d_best['score']}/7", f"real LoRA, step {r_step}: {r_best['score']}/7"],
               420, 420, "Ember trains Buddy", "987 photos of one cat, curated by Ember, trained into LoRAs that draw him and photograph him")
save(hero, "hero.jpg")

# treatment: original with Ember's boxes, then the training crop with the other cat cut out
tri = {json.loads(l)["file"]: json.loads(l) for l in open(DATA / "manifest/triage.jsonl")}
f = os.environ.get("TREATMENT_PHOTO") or sys.exit("set TREATMENT_PHOTO to a file name in data/manifest/triage.jsonl that has other_bboxes (photo names are private)"); r = tri[f]
src = Image.open(THUMBS / (Path(f).stem + ".jpg")).convert("RGB"); W, H = src.size; d = ImageDraw.Draw(src)
d.rectangle([r["bbox"][0] * W, r["bbox"][1] * H, r["bbox"][2] * W, r["bbox"][3] * H], outline="#33dd66", width=4)
for o in r["other_bboxes"]: d.rectangle([o[0] * W, o[1] * H, o[2] * W, o[3] * H], outline="#ff3344", width=4)
save(labeled([src, Image.open(DATA / "treated" / (Path(f).stem + ".png"))],
             ["Ember: green = Buddy, red = other cat and dog", "training crop, both removed"], 520, 420,
             "treat: one cat per image", "Ember boxes Buddy, every other animal and every person; the crop keeps only Buddy"), "treat.jpg")

# selection: the 25-photo training set
sel = sorted((DATA / "selected").glob("*.png")); cols, tw = 5, 240
sheet = Image.new("RGB", (cols * tw, ((len(sel) + cols - 1) // cols) * tw + 70), NAVY); d = ImageDraw.Draw(sheet)
d.text((16, 14), f"select: the {len(sel)}-photo training set", fill=WHITE, font=font(26))
d.text((16, 46), "ranked on Ember's scorecard; dark, blurry, gear-covered and burst duplicates dropped", fill=GREY, font=font(16))
for i, p in enumerate(sel): sheet.paste(fit(Image.open(p), tw - 6, tw - 6), ((i % cols) * tw + 3, (i // cols) * tw + 73))
save(sheet, "selected.jpg")

# progression: every checkpoint, three fixed prompts, Ember's score under each render, one sheet per track
def progression(track, base):
  samples = DATA / "checkpoints" / track / "samples"; scores = json.load(open(DATA / "checkpoints" / track / "scores.json"))
  by = C.defaultdict(list)
  for p in sorted(samples.glob("*.png")): by[int(re.search(r"_(\d{6})_", p.name).group(1))].append(p)
  steps = sorted(by); tw, th, lw = 300, 210, 120
  sheet = Image.new("RGB", (lw + 3 * tw, len(steps) * (th + 30) + 70), NAVY); d = ImageDraw.Draw(sheet)
  d.text((16, 14), f"train, {track} track ({base}): every checkpoint, scored by Ember", fill=WHITE, font=font(26))
  d.text((16, 46), "same three prompts and seeds each checkpoint; number = scorecard points passed out of 7", fill=GREY, font=font(16))
  for row, st in enumerate(steps):
      y = 70 + row * (th + 30); d.text((14, y + th // 2 - 10), f"step {st}", fill=ORANGE, font=font(20))
      sc = {x["file"]: x["score"] for x in scores.get(str(st), {}).get("renders", [])}
      for c, p in enumerate(by[st][:3]):
          sheet.paste(fit(Image.open(p), tw - 6, th), (lw + c * tw + 3, y))
          d.text((lw + c * tw + 10, y + th + 4), f"{sc.get(p.name, '-')}/7", fill=WHITE, font=font(18))
  save(sheet, f"progression-{track}.jpg")


progression("drawn", "Illustrious XL v2.0")
progression("real", "SDXL base 1.0")

loc = DATA / "local"
pairs = [("illustrious-buddy_cat_latest-s0.8-44.png", "Illustrious XL + drawn LoRA, 0.8"),
         ("sd_xl_base_1.0-buddy_cat_real_latest-s1.0-44.png", "SDXL base + real LoRA, 1.0"),
         ("DreamShaperXL_Turbo_V2-buddy_cat_real_latest-s0.9-44.png", "DreamShaper XL + real LoRA, 0.9")]
have = [(loc / f, l) for f, l in pairs if (loc / f).exists()]
if have:
    save(labeled([Image.open(f) for f, _ in have], [l for _, l in have], 420, 300, "local: the same LoRAs in ComfyUI on <host>",
                 "one prompt, seed 44; the drawn and real Buddy load on three bases"), "local.jpg")

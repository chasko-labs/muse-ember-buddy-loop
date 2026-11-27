"""dataset buddy-photo-v4 from v3, after the scene team's run-2 findings and Bryan's notes (2026-11-25):
- Ember scans every v3 image for text (watermark, timestamp, sign, name overlay); any image with text is dropped,
  because renders were painting "Buddy Cat" lettering
- identity block: `adult cat` (Buddy is 13; renders read as a young cat), `brown tabby and white cat` (renders came out
  grey), `hooded left eye`; `tabby markings on head` and one `ringed tail` kept, no tail-length word
- Ember's per-image scene and gear tags from v3 are kept verbatim; only the identity block changes
usage: python3 scripts/05b_dataset_v4.py"""
import json, shutil
from concurrent.futures import ThreadPoolExecutor
from common import *

V3, V4 = DATA / "datasets/buddy-photo-v3", DATA / "datasets/buddy-photo-v4"
OLD = ("buddy_cat, white and tabby cat, tabby markings on head, white inverted V blaze, pink nose, yellow-green eyes, "
       "white chest, white legs, ringed tail")
# coat and age words chosen by Prompt Rounds 1-6 on Illustrious XL v2.0 (scripts/word_test.py): "brown tabby" draws
# ginger on Illustrious; "mature cat, slim body" was the only age wording that read adult on all 3 seeds
NEW = ("buddy_cat, mature cat, slim body, dark brown and black tabby and white cat, tabby markings on head, "
       "white inverted V blaze, pink nose, yellow-green eyes, hooded left eye, white chest, white legs, ringed tail")
SCAN = """For each of {n} photos, preceded by 'PHOTO <k>', say whether ANY text is visible anywhere in the image: watermark,
date or time stamp, signature, logo, sign, printed words, name overlay, app interface. Reply ONLY a JSON array:
[{{"k": int, "text": bool, "what": short or ""}}]"""


def scan(b):
    parts = [{"type": "text", "text": SCAN.format(n=len(b))}]
    for k, p in enumerate(b, 1): parts += [{"type": "text", "text": f"PHOTO {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB")))]
    return [dict(r, file=b[r["k"] - 1]) for r in ember_json(parts, [p.name for p in b]) if 1 <= r.get("k", 0) <= len(b)]


if __name__ == "__main__":
    files = sorted(V3.glob("*/*.jpg"))
    batches = [files[i:i + 8] for i in range(0, len(files), 8)]
    cache = DATA / "manifest/text_in_image.json"
    if cache.exists():   # the scan already ran; reuse its answers instead of asking Ember again
        prev = json.load(open(cache)); texty = {p: prev[p.stem] for p in files if p.stem in prev}; res = files
    else:
        with ThreadPoolExecutor(8) as ex: res = [r for rs in ex.map(scan, batches) for r in rs]
        texty = {r["file"]: r.get("what", "") for r in res if r.get("text")}
    if V4.exists(): shutil.rmtree(V4)
    kept = 0
    for p in files:
        if p in texty: continue
        d = V4 / p.parent.name; d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d / p.name)
        cap = p.with_suffix(".txt").read_text()
        assert cap.startswith(OLD), p
        (d / p.with_suffix(".txt").name).write_text(NEW + cap[len(OLD):]); kept += 1
    json.dump({p.stem: w for p, w in texty.items()}, open(DATA / "manifest/text_in_image.json", "w"), indent=1)
    eff = sum(int(p.parent.name.split("_")[0]) for p in V4.glob("*/*.jpg"))
    print(f"scanned {len(res)} of {len(files)}; text found in {len(texty)}; buddy-photo-v4: {kept} images, {eff} per epoch")
    for p, w in list(texty.items())[:8]: print("  text:", p.name, "-", w)

"""stage 3: treatments. for every usable Buddy photo write a clean training crop to data/treated/ (exif stripped).
- solo Buddy: crop to bbox + margin, square-ish, min side 768 else flagged small
- other cat apart from Buddy: crop that excludes the other bbox when possible
- other cat overlapping Buddy or people: flagged 'needs_inpaint' -> data/manifest/inpaint_queue.txt (comfyui pass, manual)
"""
import json
from common import *

def inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))

def crop_box(b, others, W, H, margin=0.12):
    x0, y0, x1, y1 = b; w, h = x1 - x0, y1 - y0; m = max(w, h) * margin
    x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
    for o in others:                      # shrink margin edge-by-edge to exclude other cats
        if inter([x0, y0, x1, y1], o) > 0:
            if o[0] >= b[2]: x1 = min(x1, o[0])
            elif o[2] <= b[0]: x0 = max(x0, o[2])
            elif o[1] >= b[3]: y1 = min(y1, o[1])
            elif o[3] <= b[1]: y0 = max(y0, o[3])
    return [max(0, x0), max(0, y0), min(1, x1), min(1, y1)]

def trim_away(b, others, keep=0.75):
    """shrink Buddy's box edge by edge until it clears every other box; None if that loses more than (1 - keep) of him"""
    x0, y0, x1, y1 = b; area = (x1 - x0) * (y1 - y0)
    for o in others:
        if inter([x0, y0, x1, y1], o) <= 0: continue
        opts = [[o[2], y0, x1, y1], [x0, y0, o[0], y1], [x0, o[3], x1, y1], [x0, y0, x1, o[1]]]  # cut left, right, top, bottom
        opts = [c for c in opts if c[2] > c[0] and c[3] > c[1]]
        if not opts: return None
        x0, y0, x1, y1 = max(opts, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
    return [x0, y0, x1, y1] if (x1 - x0) * (y1 - y0) >= keep * area else None


def treat(r):
    if not r.get("buddy"): return ("skip", "not buddy")
    if not r.get("bbox"): return ("skip", "no bbox")
    others = (r.get("other_bboxes") or []) + (r.get("people_bboxes") or [])   # cats, dogs and people all get cropped out
    # overlap with another animal or a person: excluded, not inpainted (inpaint is a reserved method in RENDER-NAMING.md)
    if r.get("people") and not r.get("people_bboxes"): return ("queue", r["file"])
    bbox = r["bbox"]
    if any(inter(bbox, o) > 0 for o in others):
        bbox = trim_away(bbox, others)
        if bbox is None: return ("queue", r["file"])
        r = dict(r, bbox=bbox, margin=0.0)
    out = DATA / "treated" / (Path(r["file"]).stem + ".jpg")
    from PIL import ImageOps
    im = ImageOps.exif_transpose(Image.open(src_path(r["file"]))).convert("RGB")
    W, H = im.size; c = crop_box(r["bbox"], others, W, H, margin=r.get("margin", 0.12))
    if any(inter(c, o) > 0 for o in others): return ("queue", r["file"])
    t = im.crop((int(c[0] * W), int(c[1] * H), int(c[2] * W), int(c[3] * H)))
    if min(t.size) < 384: return ("skip", "crop under 384 px")
    t.thumbnail((1536, 1536))
    if not out.exists(): t.save(out, quality=95)   # saved without exif
    return ("ok", dict(file=r["file"], size=t.size, small=min(t.size) < 768))

if __name__ == "__main__":
    (DATA / "treated").mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in open(DATA / "manifest/triage.jsonl")]
    from multiprocessing import Pool
    with Pool(12) as pool: res = pool.map(treat, rows, chunksize=4)
    report = [x for k, x in res if k == "ok"]; queue = [x for k, x in res if k == "queue"]
    skips = {}
    for r, (k, x) in zip(rows, res):
        if k == "skip": skips[r["file"]] = x
    json.dump(skips, open(DATA / "manifest/treat_skips.json", "w"), indent=0)
    (DATA / "manifest/inpaint_queue.txt").write_text("\n".join(queue))
    json.dump(report, open(DATA / "manifest/treated.json", "w"))
    print(f"treated {len(report)} ({sum(x['small'] for x in report)} small), inpaint queue {len(queue)}")

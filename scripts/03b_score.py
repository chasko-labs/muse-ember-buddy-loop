"""stage 3b: Ember scores every treated crop against Buddy's 7-point scorecard (8 crops per request, 512px, minimal
reasoning, 2 reference crops first). this is Ember doing the curation judgment; 04_select ranks on it."""
import argparse, json
from concurrent.futures import ThreadPoolExecutor
from common import *

PROMPT = """You curate a LoRA training set for ONE cat, Buddy. First 2 images: reference crops of Buddy. Then {n} candidate
crops, each preceded by 'PHOTO <k>'. Buddy's scorecard:
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, pale yellow-green eyes
3 dark brown/black tabby cap and black M on forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only
5 white chest, belly, all four legs and paws
6 long charcoal tail with black rings and solid black tip
7 short coat, medium slim long body, large upright ears
For each photo list which points are clearly VISIBLE and match (not hidden by gear, angle, crop, shadow).
Reply ONLY a JSON array of {n} objects: {{"k": int, "visible": [ints], "is_buddy": bool, "exposure": "good|dark|blown",
"sharp": bool (cat in focus, no motion blur), "gear_hides_markings": bool, "cat_fills_frame": bool,
"quality": 1-5 overall training value, "other_animal_or_person": bool (any part of another animal or a person in the crop),
"framing": "full_body|upper_body|face_closeup|tail_closeup|partial", "pose": "sitting|standing|walking|lying|loaf|curled|crouching|other",
"note": short}}"""

def run(batch, ref):
    parts = [{"type": "text", "text": PROMPT.format(n=len(batch))}] + ref
    for k, p in enumerate(batch, 1):
        parts += [{"type": "text", "text": f"PHOTO {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB")))]
    try:
        return [dict(r, file=batch[r["k"] - 1].name) for r in ember_json(parts, [p.name for p in batch]) if 1 <= r.get("k", 0) <= len(batch)]
    except Exception as e:
        return [dict(file=p.name, error=str(e)[:120]) for p in batch]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=4); a = ap.parse_args()
    out = DATA / "manifest/scores.jsonl"
    prev = [json.loads(l) for l in open(out)] if out.exists() else []
    keep = [r for r in prev if "error" not in r]; out.write_text("".join(json.dumps(r) + "\n" for r in keep))
    done = {r["file"] for r in keep}
    files = [p for p in sorted((DATA / "treated").glob("*.jpg")) if p.name not in done]
    batches = [files[i:i + 8] for i in range(0, len(files), 8)]
    ref = [img_part(jpeg_b64(Image.open(ROOT / "data_ref" / n).convert("RGB"))) for n in ("cat-front.png", "cat-side.png")]
    with ThreadPoolExecutor(a.workers) as ex, open(out, "a") as f:
        for res in ex.map(lambda b: run(b, ref), batches):
            for r in res: f.write(json.dumps(r) + "\n")
            f.flush()
    print(f"scored {len(files)} crops in {len(batches)} requests -> {out}")

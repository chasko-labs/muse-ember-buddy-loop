"""stage 2: Ember triage, 8 photos per request at 512px, minimal reasoning, 16 parallel workers.
each request carries the Buddy reference images first so Ember can tell Buddy from other cats.
writes data/manifest/triage.jsonl. use --limit N first (cookbook pattern: sample, read, then fan out)."""
import argparse, csv, json
from concurrent.futures import ThreadPoolExecutor
from common import *

PROMPT = """You triage photos for a LoRA dataset of ONE cat, Buddy: a white cat with a dark brown/black mackerel
tabby cap and saddle, white inverted-V blaze, pink nose, white chest/belly/legs/paws, long black-ringed tail.
The first 2 images are reference crops of Buddy (not part of the batch). Then come {n} photos, each preceded by
a text label 'PHOTO <k>'. For each photo return one JSON object. Reply with ONLY a JSON array of {n} objects:
{{"k": int, "buddy": bool (Buddy is clearly in the photo), "other_cats": int (cats that are not Buddy),
"people": bool, "view": "front|three_quarter|profile|back|top_down|face_closeup|tail_closeup|none",
"pose": "sitting|lying|standing|walking|crouching|climbing|other|none",
"full_body": bool, "ears_cut": bool, "tail_cut": bool, "occluded": bool, "gear": "none|collar|harness|other",
"setting": "indoor|outdoor", "bbox": [x0,y0,x1,y1] of Buddy in 0-1 coordinates or null,
"other_bboxes": [[x0,y0,x1,y1],...] for every other animal (cats and dogs), "people_bboxes": [[x0,y0,x1,y1],...] for every person or body part, "usable": bool, "why": short string}}"""

def refs():
    out = []
    for n in ("cat-front.png", "cat-side.png"):
        out.append(img_part(jpeg_b64(Image.open(ROOT / "data_ref" / n).convert("RGB"))))
    return out

def run(batch, ref):
    parts = [{"type": "text", "text": PROMPT.format(n=len(batch))}] + ref
    for k, name in enumerate(batch, 1):
        parts.append({"type": "text", "text": f"PHOTO {k}"})
        parts.append(img_part(jpeg_b64(Image.open(THUMBS / (Path(name).stem + ".jpg")), 512)))
    try:
        res = ember_json(parts, list(batch))
        return [dict(r, file=batch[r["k"] - 1]) for r in res if 1 <= r.get("k", 0) <= len(batch)]
    except Exception as e:
        return [dict(file=n, error=str(e)[:120]) for n in batch]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--shard", default="0/1"); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(DATA / "manifest/inventory.csv")) if r["ok"] == "1"]   # near-duplicates triaged too; 04_select caps each cluster
    names = [r["file"] for r in rows][: a.limit or None]
    out = DATA / "manifest" / (f"triage.shard{a.shard.split(chr(47))[0]}.jsonl" if a.shard != "0/1" else "triage.jsonl")
    prev = [json.loads(l) for l in open(out)] if out.exists() else []
    keep = [r for r in prev if "error" not in r]
    if len(keep) != len(prev): out.write_text("".join(json.dumps(r) + "\n" for r in keep))
    done = {r["file"] for r in keep}
    i, n_ = map(int, a.shard.split("/")); names = [x for k, x in enumerate(names) if k % n_ == i]
    names = [n for n in names if n not in done]
    batches = [names[i:i + a.batch] for i in range(0, len(names), a.batch)]
    ref = refs()
    with ThreadPoolExecutor(a.workers) as ex, open(out, "a") as f:
        for res in ex.map(lambda b: run(b, ref), batches):
            for r in res: f.write(json.dumps(r) + "\n")
            f.flush()
    print(f"triaged {len(names)} photos in {len(batches)} requests -> {out}")

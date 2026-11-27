"""stage 5: Ember captions every image in a dataset. caption = identity block + `photo` + Ember's variable tags.
identity block (dataset v3, from the scene team's feedback): `tabby markings on head` not `cap` (Illustrious draws a
hat), `yellow-green eyes` in every caption, `ringed tail` as the only tail tag, `white and tabby cat` not `white cat`.
Ember names every visible collar, harness or clothing item so gear binds to its own words, and never describes coat,
colours or markings, so identity stays on buddy_cat. 8 images per request, 512 px, minimal reasoning, 8 workers.
usage: python3 scripts/05_caption.py buddy-photo-v3"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from common import *

NAME = sys.argv[1] if len(sys.argv) > 1 else "buddy-photo-v3"
IDENT = ("buddy_cat, white and tabby cat, tabby markings on head, white inverted V blaze, pink nose, yellow-green eyes, "
         "white chest, white legs, ringed tail")
PROMPT = """Write LoRA training tags for {n} photos of the same cat, each preceded by 'PHOTO <k>'.
Tags, in this order:
1. framing, one of: full body, upper body, face close-up, partial view
2. one pose tag, one of: sitting, standing, walking, lying, loaf, curled up, crouching
3. camera view and what the cat is doing
4. any gear the cat wears, named exactly with colour, for example: blue collar, red and black plaid harness, leash,
   bow tie, shirt. If the cat wears nothing, write: no collar
5. setting, background, lighting, props
Do NOT describe the cat's fur, colours, markings, eyes, nose, tail or breed. 6 to 12 short comma tags, lowercase.
Reply ONLY a JSON array: [{{"k": int, "tags": "comma, separated, tags"}}]"""


def run(b):
    parts = [{"type": "text", "text": PROMPT.format(n=len(b))}]
    for k, p in enumerate(b, 1):
        parts += [{"type": "text", "text": f"PHOTO {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB")))]
    out = {}
    for r in ember_json(parts, [p.name for p in b]):
        if not 1 <= r.get("k", 0) <= len(b): continue
        p = b[r["k"] - 1]; cap = f"{IDENT}, photo, {r['tags'].strip().strip(',')}"
        p.with_suffix(".txt").write_text(cap); out[p.stem] = cap
    return out


if __name__ == "__main__":
    files = sorted((DATA / "datasets" / NAME).glob("*/*.jpg"))
    todo = [p for p in files if not p.with_suffix(".txt").exists()]
    batches = [todo[i:i + 8] for i in range(0, len(todo), 8)]
    caps = {}
    with ThreadPoolExecutor(8) as ex:
        for res in ex.map(run, batches): caps.update(res)
    allcaps = {p.stem: p.with_suffix(".txt").read_text() for p in files if p.with_suffix(".txt").exists()}
    json.dump(allcaps, open(DATA / "manifest/captions.json", "w"), indent=1)
    missing = [p.name for p in files if not p.with_suffix(".txt").exists()]
    print(f"{len(allcaps)} of {len(files)} captioned ({len(caps)} this pass); missing {len(missing)}")
    for v in list(caps.values())[:3]: print(" ", v[len(IDENT) + 2:])
    sys.exit(1 if missing else 0)

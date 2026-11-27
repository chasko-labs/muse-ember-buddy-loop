"""regularization set for the drawn track: Illustrious XL v2.0 alone (no LoRA) draws generic adult tabby-and-white
cats in storybook style. kohya trains against them (reg_data_dir) so Buddy LoRA keeps the base model's drawn style
instead of learning the photo look of the dataset. captions carry no trigger word. Ember drops any reg image that is
not an illustration, has more than one cat or tail, or has lettering.
usage: COMFY_URL=http://127.0.0.1:18188 python3 scripts/08_reg_set.py [count]"""
import itertools, json, os, random, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
from count_tokens import count, LIMIT
from local_render import graph, render

N = int(sys.argv[1]) if len(sys.argv) > 1 else 160
URL = os.environ.get("COMFY_URL", "http://127.0.0.1:18188")
OUT = DATA / "datasets/buddy-reg-illustrious-v1/1_cat"
POSES = ["sitting upright", "standing on all fours", "walking", "lying down", "loaf", "curled up"]
PLACES = ["living room", "garden path", "forest trail", "kitchen floor", "window sill", "wooden porch", "bookshelf",
          "meadow", "stone steps", "cozy rug", "night street", "snowy yard", "beach", "attic"]
STYLE = "full body, storybook illustration, best quality, amazing quality, very aesthetic, absurdres"
CHECK = """Each of {n} images, preceded by 'IMAGE <k>', should be a drawn illustration of exactly one adult cat.
Reply ONLY a JSON array of {n} objects: {{"k": int, "style": "illustration|photo|3d", "cats": int, "tails": int,
"lettering": bool, "adult": bool}}"""

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(2026); combos = list(itertools.product(POSES, PLACES)); rnd.shuffle(combos)
    jobs = []
    for i in range(N):
        pose, place = combos[i % len(combos)]
        cap = f"cat, solo, no humans, animal focus, mature cat, slim body, {pose}, {place}, {STYLE}"   # no coat words
        assert count(cap) < LIMIT, cap
        jobs.append((i, cap, 4000 + i))

    def go(j):
        i, cap, seed = j; p = OUT / f"reg-{i:03d}-s{seed}-1024x1024.jpg"
        if not p.exists():
            render(graph(cap, seed, lora=None, ckpt="illustriousXL_v2.safetensors", prefix=f"reg-{i:03d}"), url=URL).convert("RGB").save(p, quality=95)
        p.with_suffix(".txt").write_text(cap)
        return p
    with ThreadPoolExecutor(2) as ex: files = list(ex.map(go, jobs))
    drop = []
    for b in range(0, len(files), 8):
        batch = files[b:b + 8]; parts = [{"type": "text", "text": CHECK.format(n=len(batch))}]
        for k, p in enumerate(batch, 1): parts += [{"type": "text", "text": f"IMAGE {k}"}, img_part(jpeg_b64(Image.open(p)))]
        for r in ember_json(parts, [p.name for p in batch]):
            p = batch[r["k"] - 1]
            if r.get("style") != "illustration" or r.get("cats") != 1 or (r.get("tails") or 0) > 1 or r.get("lettering") or not r.get("adult"):
                drop.append((p.name, r)); p.unlink(); p.with_suffix(".txt").unlink()
    json.dump(drop, open(DATA / "manifest/reg_dropped.json", "w"), indent=1)
    print(f"reg set: {len(files) - len(drop)} kept of {len(files)}; dropped {len(drop)}")

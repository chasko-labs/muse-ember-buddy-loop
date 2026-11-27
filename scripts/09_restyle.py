"""stage 9: drawn pictures of Buddy for dataset v6. every LoRA so far learned Buddy only from photos, so a drawn render
falls back to the base model's generic storybook tabby (saddle to the belly, dark legs, plain tail: v0.5 and v0.6).
here each full-body photo of dataset v5 goes through img2img on base Illustrious XL v2.0 (no LoRA), so the marking
layout comes from the photo itself, and Ember keeps only restyles that are drawn and still Buddy.
  sample <n> <denoise> ...   n photos at each denoise, scored, summary per denoise (pick the strength)
  run <denoise>              every full- and upper-body photo, 2 seeds, scored, keepers in data/restyle/keep-d<denoise>[-id].txt
  dataset <denoise>          build data/datasets/buddy-photo-v6 from v5 + the keepers
env: COMFY_URL (default http://127.0.0.1:18188), RUN_ID. outputs data/restyle/d<denoise>/<stem>.png + .txt caption"""
import io, json, os, sys, uuid, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import *
from count_tokens import count, LIMIT
from local_render import render

URL = os.environ.get("COMFY_URL", "http://127.0.0.1:18188")
SRC = DATA / "datasets/buddy-photo-v5"
OUT = DATA / "restyle"
CKPT = "illustriousXL_v2.safetensors"
SEED = 1798496666
BATCH, EFFORT = 4, "high"   # small batches, deep reasoning: the keep decision decides what the next LoRA learns
PT = {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 7}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["pictures"], "properties": {"pictures": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
    "required": ["k", "pass", "fail", "hidden", "style", "cats", "extra_limbs", "lettering", "gear", "note"],
    "properties": {"k": {"type": "integer"}, "pass": PT, "fail": PT, "hidden": PT,
                   "style": {"type": "string", "enum": ["illustration", "photo", "3d"]}, "cats": {"type": "integer"},
                   "extra_limbs": {"type": "boolean"}, "lettering": {"type": "boolean"},
                   "gear": {"type": "string", "enum": ["none", "collar", "harness", "leash", "other"]},
                   "note": {"type": "string"}}}}}}
# identity block of the v5 captions: constant on every image, so it is not repeated in the restyle prompt
IDENTITY = {"ohwx cat", "mature cat", "slim body", "dark brown and black tabby and white cat", "tabby markings on head",
            "white inverted V blaze", "pink nose", "yellow-green eyes", "hooded left eye", "white chest", "white legs",
            "ringed tail", "photo"}
HEAD = "solo, no humans, animal focus, cat"
# RESTYLE_ID=1: name the coat in the prompt too. without it, denoise 0.45 smoothed the tabby stripes into solid dark fur
# (run 7: saddle failed on 628 and the M on 681 of 873) and the eyes drifted. outputs go to d<denoise>-id
ID_WORDS = "mature cat, dark brown and black mackerel tabby and white cat, striped fur, yellow-green eyes"
USE_ID = os.environ.get("RESTYLE_ID") == "1"
STYLE = "storybook illustration, best quality, amazing quality, very aesthetic, absurdres"

SCORE = """You judge drawn pictures of ONE cat, Buddy. First 2 images: reference photos of Buddy. Then {n} pictures,
each preceded by 'PICTURE <k>'. Each picture was made from a real photo of Buddy, so its pose and framing are fixed.
Scorecard; for each point say pass, fail, or hidden (not visible in this framing):
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, yellow-green eyes, both eyes the same colour
3 tabby markings on head and a black M on the forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only (belly and lower flanks white)
5 white chest, belly, all four legs and paws (no dark legs, no striped legs)
6 charcoal tail with black rings and a solid black tip
7 short coat, medium slim long body, large upright ears, a grown adult cat, not a kitten
Also judge the art style: "illustration" only if it clearly reads as a drawn or painted storybook picture, "photo" if it
still looks photographic. And: number of cats, extra or missing legs, lettering or signatures, gear on the cat.
Reply with {{"pictures": [...]}}, one object per picture, k = its number; note in one short sentence."""


def sources():
    """full-body and upper-body photos of v5 (both show the saddle and chest), stable order"""
    out = []
    for t in sorted(SRC.glob("*/*.txt")):
        tags = [x.strip() for x in t.read_text().split(",")]
        if ({"full body", "upper body"} & set(tags)) and t.with_suffix(".jpg").exists(): out.append((t.with_suffix(".jpg"), tags))
    return out


def prompt(tags):
    """head + the caption's variable tags (pose, view, gear, setting) + style, trimmed from the end to stay under LIMIT"""
    var = [x for x in tags if x and x not in IDENTITY]
    head = [HEAD, ID_WORDS] if USE_ID else [HEAD]
    while var:
        p = ", ".join(head + var + [STYLE])
        if count(p) < LIMIT: return p
        var.pop()
    return ", ".join(head + [STYLE])


def upload(img, name):
    """multipart POST to ComfyUI /upload/image; returns the stored name"""
    buf = io.BytesIO(); img.save(buf, "PNG")
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\nContent-Type: image/png\r\n\r\n"
            .encode() + buf.getvalue() + f"\r\n--{b}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{b}--\r\n".encode())
    req = urllib.request.Request(URL + "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"})
    return json.load(urllib.request.urlopen(req, timeout=120))["name"]


def graph(image_name, text, denoise, prefix, seed=SEED):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "2": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": text}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": ""}},   # no negatives
        "5": {"class_type": "VAEEncode", "inputs": {"pixels": ["2", 0], "vae": ["1", 2]}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["3", 0], "negative": ["4", 0],
                                                 "latent_image": ["5", 0], "seed": seed, "steps": 28, "cfg": 5.5,
                                                 "sampler_name": "euler_ancestral", "scheduler": "normal", "denoise": denoise}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}},
    }


def fit(img):
    """long side 1024, both sides multiples of 64 (SDXL buckets)"""
    w, h = img.size; s = 1024 / max(w, h)
    return img.convert("RGB").resize((max(64, round(w * s / 64) * 64), max(64, round(h * s / 64) * 64)), Image.LANCZOS)


def restyle(items, denoise, seeds=(SEED,)):
    d = OUT / (f"d{denoise}-id" if USE_ID else f"d{denoise}"); d.mkdir(parents=True, exist_ok=True)

    def go(it):
        src, tags, seed = it
        png = d / (f"{src.stem}.png" if seed == SEED else f"{src.stem}-s{seed}.png")
        if not (png.exists() and png.with_suffix(".json").exists()):   # a render cut off before its sidecar is redone
            name = upload(fit(Image.open(src)), f"restyle-{src.stem}.png")
            text = prompt(tags)
            render(graph(name, text, denoise, f"restyle_{src.stem}", seed), url=URL).save(png)
            json.dump(dict(source=str(src.relative_to(DATA)), prompt=text, tokens=count(text), negative="empty",
                           checkpoint=CKPT, lora="none", method="img2img", denoise=denoise, seed=seed, steps=28, cfg=5.5,
                           sampler="euler_ancestral", scheduler="normal"), open(png.with_suffix(".json"), "w"), indent=1)
        side = json.load(open(png.with_suffix(".json")))
        if "tags" not in side: side["tags"] = tags; json.dump(side, open(png.with_suffix(".json"), "w"), indent=1)
        return png
    with ThreadPoolExecutor(2) as ex:
        return list(ex.map(go, [(s, t, sd) for s, t in items for sd in seeds]))


def score(pngs):
    """Ember judges every picture, BATCH per call, 6 calls in flight (the team allows about 60 requests a minute).
    each batch's verdicts are saved as they land, so a restart re-asks only unscored batches"""
    ref = [img_part(jpeg_b64(Image.open(ROOT / "data_ref" / x).convert("RGB"), 768)) for x in ("cat-front.png", "cat-side.png")]

    def one(batch):
        sj = batch[0].parent / f"scores-{batch[0].stem}.json"
        if sj.exists(): return json.load(open(sj))
        parts = [{"type": "text", "text": SCORE.format(n=len(batch))}] + ref
        for k, p in enumerate(batch, 1):
            parts += [{"type": "text", "text": f"PICTURE {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB"), 768))]
        out = {}
        for r in ember_json(parts, [p.name for p in batch], effort=EFFORT, schema=SCHEMA, cache_key="buddy-restyle-v1", seed=SEED)["pictures"]:
            if not 1 <= r.get("k", 0) <= len(batch): continue
            ok = set(r.get("pass", [])) & set(range(1, 8)); bad = set(r.get("fail", [])) & set(range(1, 8))
            out[batch[r["k"] - 1].name] = dict(r, passed=sorted(ok), failed=sorted(bad))
        json.dump(out, open(sj, "w"), indent=1)
        return out
    res_all = {}
    with ThreadPoolExecutor(6) as ex:
        for out in ex.map(one, [pngs[i:i + BATCH] for i in range(0, len(pngs), BATCH)]): res_all.update(out)
    for r in res_all.values(): r["keep"] = keep(r)
    return res_all


def keep(r):
    """what a drawn picture must get right is the body layout every LoRA so far missed: drawn, one whole cat, no lettering,
    the saddle passes, and the blaze (1), white legs (5, may be hidden in an upper-body view) and adult build (7) do not
    fail. no gear: the scenes are gear-free, and 52 of the first 76 keepers wore a harness, leash or collar. the eyes (2), M (3) and tail (6) may fail: the photos teach those, and caption() drops the matching tag"""
    bad = set(r["failed"])
    return (r.get("style") == "illustration" and r.get("cats") == 1 and not r.get("extra_limbs") and not r.get("lettering")
            and 4 in r["passed"] and not (bad & {1, 4, 5, 7}) and r.get("gear") == "none")


DROP = {2: "yellow-green eyes", 3: "tabby markings on head", 6: "ringed tail"}


def caption(png, r):
    """the photo's caption, `photo` -> `storybook illustration`, minus the tag of every point Ember failed (DROP), so a
    wrong drawn eye, head or tail is not bound to the word for the right one"""
    tags = json.load(open(png.with_suffix(".json")))["tags"]
    tags = ["storybook illustration" if x == "photo" else x for x in tags]
    gone = {DROP[p] for p in r["failed"] if p in DROP}
    png.with_suffix(".txt").write_text(", ".join(x for x in tags if x not in gone))


def summary(res, label):
    n = len(res) or 1
    ill = sum(r.get("style") == "illustration" for r in res.values())
    p = {i: sum(i in r["passed"] for r in res.values()) for i in (3, 4, 5, 6)}
    keep = sum(r["keep"] for r in res.values())
    print(f"{label}: {len(res)} scored, illustration {ill}, saddle {p[4]}, white legs {p[5]}, ringed tail {p[6]}, "
          f"M {p[3]}, keep {keep} ({keep * 100 // n}%)")


if __name__ == "__main__" and sys.argv[1] in ("sample", "run"):
    cmd = sys.argv[1]; items = sources()
    print(f"{len(items)} full- and upper-body photos in {SRC.name}")
    if cmd == "sample":
        n = int(sys.argv[2]); pick = items[::max(1, len(items) // n)][:n]
        for dn in map(float, sys.argv[3:]):
            summary(score(restyle(pick, dn)), f"denoise {dn}")
    elif cmd == "run":
        dn = float(sys.argv[2]); res = score(restyle(items, dn, (SEED, SEED + 1))); summary(res, f"denoise {dn}")
        keep = sorted(k for k, r in res.items() if r["keep"])
        sub = f"d{dn}-id" if USE_ID else f"d{dn}"
        for k in keep: caption(OUT / sub / k, res[k])
        (OUT / f"keep-{sub}.txt").write_text("".join(f"{sub}/{k}\n" for k in keep))
        print(f"keep list: {OUT / f'keep-{sub}.txt'} ({len(keep)})")


def build_dataset(dn):
    """buddy-photo-v6 = every v5 folder (hard links) + <R>_buddy_cat_drawn: the kept restyles as jpg q95 with their
    captions, R repeats so drawn Buddy is about 30% of each epoch (R capped at 5). writes docs/datasets/buddy-photo-v6.md"""
    import shutil
    v6 = DATA / "datasets/buddy-photo-v6"
    if v6.exists(): shutil.rmtree(v6)
    for d in SRC.iterdir():
        (v6 / d.name).mkdir(parents=True)
        for f in d.iterdir(): os.link(f, v6 / d.name / f.name)
    keep = [l.strip() for f in sorted(OUT.glob("keep-*.txt")) for l in open(f) if l.strip()]
    photos = sum(len(list(d.glob("*.jpg"))) * int(d.name.split("_")[0]) for d in SRC.iterdir())
    R = max(1, min(5, round(0.3 * photos / 0.7 / max(1, len(keep)))))
    drawn = v6 / f"{R}_buddy_cat_drawn"; drawn.mkdir()
    for k in keep:
        png = OUT / k
        Image.open(png).convert("RGB").save(drawn / f"drawn-{png.stem}.jpg", quality=95)
        shutil.copy(png.with_suffix(".txt"), drawn / f"drawn-{png.stem}.txt")
    n = len(keep); notail = sum("ringed tail" not in (drawn / f"drawn-{Path(k).stem}.txt").read_text() for k in keep)
    rec = f"""# dataset buddy-photo-v6

buddy-photo-v5 (572 photos, {photos} per epoch) plus `{R}_buddy_cat_drawn`: {n} storybook restyles of v5's full- and
upper-body photos, {R} repeats ({R * n} per epoch, {R * n * 100 // (photos + R * n)}% of each epoch).

| step | what |
| --- | --- |
| restyle | `scripts/09_restyle.py run {dn}`: img2img on base Illustrious XL v2.0, no LoRA, denoise {dn}, 2 seeds per photo, prompt = the caption's pose, view, gear and setting tags + `storybook illustration, ...`, empty negative |
| strength | sampled 8 photos at denoise 0.35, 0.40, 0.45, 0.55, 0.65; 0.45 kept the most saddle, white legs and M (Ember) |
| judge | Ember (`muse-ember-1.0`, high effort, JSON schema), 4 pictures per call against the 2 reference photos, 7 points with pass, fail or hidden |
| keep | drawn, one cat, no extra limbs, lettering or gear, the saddle (4) passes, and the blaze (1), white legs (5) and adult build (7) do not fail |
| caption | the photo's caption with `photo` -> `storybook illustration`, minus `yellow-green eyes`, `tabby markings on head` or `ringed tail` where Ember failed that point ({notail} without `ringed tail`) |

Restyles, sidecars and Ember verdicts: `data/restyle/d{dn}/` (archived to s3 under run-7). Keep list: `data/restyle/keep.txt`.
"""
    (ROOT / "docs/datasets/buddy-photo-v6.md").write_text(rec)
    print(f"{v6}: {n} drawn ({notail} without ringed tail), {photos} photos per epoch")


if __name__ == "__main__" and sys.argv[1] == "dataset":
    build_dataset(float(sys.argv[2]))

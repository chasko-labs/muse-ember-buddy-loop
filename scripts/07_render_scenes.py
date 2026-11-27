"""stage 7: the steamos-sata scene batch from CONCEPT-SHEET.md, one LoRA Round per scene per model, named per
RENDER-NAMING.md. each round: renders/txt2img+lora/<model-code>/txt2img+lora-rNN/ with record.md, prompt file, empty
negative file, workflow json, and per seed <id>-txt2img+lora-rNN-s<seed>-1024x1024.png + .json sidecar.
renders go to data/renders (gitignored, archived to s3, delivered to the article); records are committed.
then Ember scores every render: 7 points, anatomy, gear, style, and the sheet's composition rules.
usage: COMFY_URL=http://127.0.0.1:18188 python3 scripts/07_render_scenes.py <model-code> <lora file> <lora version>"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
from count_tokens import count, LIMIT
from local_render import graph, render
from scene_prompts import scenes, prompt, CKPT, TRIGGER

MODEL, LORA, VERSION = sys.argv[1], sys.argv[2], sys.argv[3]
R0 = int(sys.argv[4]) if len(sys.argv) > 4 else 1   # first round number; numbers are never reused per method and model
URL = os.environ.get("COMFY_URL", "http://127.0.0.1:18188")
SEEDS = [1798496666, 1798496667, 1798496668, 1798496669]   # the seeds of the article's current picks
STRENGTH = 0.8
LABEL = {"illustrious-xl-v2.0": "Illustrious XL v2.0", "sdxl-base-1.0": "SDXL Base 1.0"}[MODEL]
REC_ROOT = ROOT / "renders/txt2img+lora" / MODEL
IMAGE_ROOT = DATA / "renders/txt2img+lora" / MODEL

SCORE = """You judge scene renders of ONE cat, Buddy, for an article. First 2 images: reference photos of Buddy. Then {n}
renders, each preceded by 'RENDER <k>'. Scorecard (a point passes only if visible and correct):
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, yellow-green eyes, both eyes the same colour
3 tabby markings on head and a black M on the forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only
5 white chest, belly, all four legs and paws
6 charcoal tail with black rings and a solid black tip, natural length (about as long as the body, not longer)
7 short coat, medium slim long body, large upright ears, reads as a grown adult cat (Buddy is 13), not a kitten
Also judge: number of cats, number of tails, extra or missing legs, gear on the cat, art style, whether the cat sits
in the {side} half of the frame, whether the top-right of the frame is plain enough for a text plate, any lettering,
logos or signs, and whether the pose is natural (no standing on hind legs, no holding objects).
Reply ONLY a JSON array of {n} objects: {{"k": int, "pass": [ints], "fail": [ints], "full_body": bool, "cats": int,
"tails": int, "tail_too_long": bool (much longer than the body), "age": "kitten|young|adult|senior", "extra_limbs": bool, "gear": "none|collar|harness|hat|clothing|other", "style": "illustration|photo|3d",
"cat_side_ok": bool, "top_right_plain": bool, "lettering": bool, "natural_pose": bool, "note": short}}"""


def record(n, row, ptxt, toks, rd):
    sheet_cut = "" if row["scene"] == row["sheet_scene"] else (
        f"\nSheet cut:     scene tags trimmed from CONCEPT-SHEET.md to fit under {LIMIT} tokens; sheet text: {row['sheet_scene']}")
    return f"""# LoRA Round {n} — {LABEL}, Buddy LoRA {VERSION} — {row['id']} scene from CONCEPT-SHEET.md

```
Round:         LoRA Round {n} — {LABEL}, Buddy LoRA {VERSION}
Method:        txt2img+lora — prompt only with a LoRA active, no image input, no IP-Adapter, no ControlNet
Model:         {MODEL} ({CKPT[MODEL]})
LoRA:          {LORA}, Buddy LoRA {VERSION}, trigger {TRIGGER[MODEL]}, weight {STRENGTH}, trained on dataset {os.environ.get("DATASET", "?")} (meta-ember-make-my-cat)
Base:          CONCEPT-SHEET.md prompt template (<source-repo> 358118c), scene {row['id']}; no canonical version is locked yet
Change:        first round for this scene with Buddy LoRA {VERSION}
Prompt:        {ptxt}
Negative:      empty
Token count:   {toks}, CLIP (openai/clip-vit-large-patch14 tokenizer, scripts/count_tokens.py), counted before rendering, under {LIMIT}{sheet_cut}
Seed:          sweep, {', '.join(map(str, SEEDS))}
Size:          1024x1024
Sampler:       euler_ancestral, scheduler normal
Steps / CFG:   28 steps, CFG 5.5
Workflow:      workflow.json in this directory (ComfyUI API format)
Comparability: Not comparable — method changed (first LoRA round for this scene)
Score:         see scores.json in this directory, point by point
Status:        Rendered
```
"""


if __name__ == "__main__":
    REC_ROOT.mkdir(parents=True, exist_ok=True)
    rows = scenes(); jobs = []
    for n, row in enumerate(rows, R0):
        ptxt = prompt(MODEL, row); toks = count(ptxt)
        if toks >= LIMIT: raise SystemExit(f"{row['id']}: {toks} tokens, not rendered")
        slug = f"txt2img+lora-r{n:02d}"; rd = REC_ROOT / slug; idir = IMAGE_ROOT / slug
        rd.mkdir(parents=True, exist_ok=True); idir.mkdir(parents=True, exist_ok=True)
        (rd / f"{slug}-prompt.txt").write_text(ptxt + "\n"); (rd / f"{slug}-negative.txt").write_text("")
        json.dump(graph(ptxt, SEEDS[0], lora=LORA, strength=STRENGTH, ckpt=CKPT[MODEL]), open(rd / "workflow.json", "w"), indent=1)
        (rd / "record.md").write_text(record(n, row, ptxt, toks, rd))
        for seed in SEEDS: jobs.append((n, row, slug, idir, rd, ptxt, toks, seed))

    def go(j):
        n, row, slug, idir, rd, ptxt, toks, seed = j
        name = f"{row['id']}-{slug}-s{seed}-1024x1024"
        if (idir / f"{name}.png").exists(): return name
        img = render(graph(ptxt, seed, lora=LORA, strength=STRENGTH, ckpt=CKPT[MODEL], prefix=name), url=URL)
        img.save(idir / f"{name}.png")
        side = dict(round=f"LoRA Round {n} — {LABEL}, Buddy LoRA {VERSION}", scene=row["id"], prompt=ptxt, negative="empty",
                    tokens=toks, lora=LORA, lora_version=VERSION, strength=STRENGTH, checkpoint=CKPT[MODEL], seed=seed,
                    size="1024x1024", sampler="euler_ancestral", scheduler="normal", steps=28, cfg=5.5)
        json.dump(side, open(rd / f"{name}.json", "w"), indent=1)
        return name
    with ThreadPoolExecutor(2) as ex:          # comfyui queues; 2 in flight keeps the gpu busy
        for name in ex.map(go, jobs): print("rendered", name)

    ref = [img_part(jpeg_b64(Image.open(ROOT / "data_ref" / x).convert("RGB"))) for x in ("cat-front.png", "cat-side.png")]
    for n, row in enumerate(rows, R0):
        slug = f"txt2img+lora-r{n:02d}"; rd = REC_ROOT / slug; idir = IMAGE_ROOT / slug
        if (rd / "scores.json").exists(): continue
        files = sorted(idir.glob("*.png"))
        parts = [{"type": "text", "text": SCORE.format(n=len(files), side="right" if row["id"] == "cover" else "left")}] + ref
        for k, p in enumerate(files, 1):
            parts += [{"type": "text", "text": f"RENDER {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB"), 768))]
        res = ember_json(parts, [p.name for p in files])
        out = []
        for r in res:
            if not 1 <= r.get("k", 0) <= len(files): continue
            ok = set(r.get("pass", [])) & set(range(1, 8))
            anat = r.get("cats") == 1 and (r.get("tails") or 0) <= 1 and not r.get("extra_limbs") and not r.get("tail_too_long") and r.get("age") in ("adult", "senior")  # hidden tail: not judgeable
            brief = bool(r.get("cat_side_ok")) and bool(r.get("top_right_plain")) and not r.get("lettering") and bool(r.get("natural_pose"))
            out.append(dict(r, file=files[r["k"] - 1].name, score=len(ok), passed=sorted(ok), anatomy_ok=anat, brief_ok=brief,
                            blocking_ok={1, 5, 6} <= ok and bool(r.get("full_body"))))
        out.sort(key=lambda x: (x["anatomy_ok"], x["blocking_ok"], x["brief_ok"], x["score"]), reverse=True)
        json.dump(out, open(rd / "scores.json", "w"), indent=1)
        best = out[0]
        txt = (rd / "record.md").read_text().replace("Status:        Rendered", "Status:        Scored — not locked")
        txt += "\n## scores (Ember, muse-ember-1.0)\n\n| render | points | passed | anatomy | blocking | brief | style | gear | note |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        for x in out:
            txt += (f"| {x['file']} | {x['score']}/7 | {','.join(map(str, x['passed']))} | {'ok' if x['anatomy_ok'] else 'FAIL'} | "
                    f"{'ok' if x['blocking_ok'] else 'FAIL'} | {'ok' if x['brief_ok'] else 'FAIL'} | {x.get('style')} | {x.get('gear')} | {x.get('note', '')} |\n")
        txt += f"\npick: {best['file']}\n"
        (rd / "record.md").write_text(txt)
        print(f"{row['id']:15} pick {best['file']}  {best['score']}/7 anatomy {best['anatomy_ok']} brief {best['brief_ok']}")

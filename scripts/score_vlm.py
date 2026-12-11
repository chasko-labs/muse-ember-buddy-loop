"""stage 6 fallback: local VLM scores checkpoint samples with the same
7-point scorecard as 06_score_checkpoints.py (Ember), for when the Meta
API is unavailable (billing 402). Same prompt, refs, and scoring math;
model is Qwen2.5-VL-7B-Instruct local weights (bf16, CUDA). One render
per request (local 7B models garble batched arrays), refs repeated.
Writes <CK>/scores-vlm.json; --merge fills only steps missing from
scores.json (existing Ember steps untouched).

usage (on a CUDA host):
  TRACK=buddy-lora-illustrious-xl-v2.0-v0.6 STEPS=5,6 python3 scripts/score_vlm.py [--merge]
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACK = os.environ.get("TRACK", "")
CK = ROOT / "data" / "checkpoints" / TRACK
SAMPLES = CK / "samples"
BLOCKING = {1, 5, 6}
MODEL_ID = os.environ.get("VLM_MODEL", "Qwen/Qwen2.5-VL-7B-Instruct")

# copied verbatim from 06_score_checkpoints.py PROMPT (keep in sync there)
PROMPT = """You judge whether an illustrated cat is Buddy. First 2 images: reference photos of Buddy. Then {n} renders
from one LoRA checkpoint (drawn or photographic; judge the markings, not the art style), each preceded by 'RENDER <k>'. Scorecard:
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, pale yellow-green eyes
3 dark brown/black tabby cap and black M on forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only
5 white chest, belly, all four legs and paws
6 charcoal tail with black rings and a solid black tip, natural length (about as long as the body, not longer)
7 short coat, medium slim long body, large upright ears, reads as a grown adult cat (Buddy is 13), not a kitten
Be strict: a point passes only if it is visible and correct. Also count anatomy: number of cats or cat bodies,
number of tails, any extra or missing legs. Reply ONLY a JSON array of {n} objects:
{{"k": int, "pass": [ints that pass], "fail": [ints that fail or are not visible], "full_body": bool,
"cats": int, "tails": int, "tail_too_long": bool, "age": "kitten|young|adult|senior", "extra_limbs": bool, "gear": "none|collar|harness|hat|clothing|other",
"style": "illustration|photo|3d", "lettering": bool (any text, letters, watermark or signature in the image),
"artifacts": short string or "none", "note": short}}"""
FORMAT_NOTE = "\nFill EVERY field. \"pass\" lists the scorecard points (1-7) that visibly pass in THIS render. Judge only the render image against the 2 reference photos."


def step_of(name):
    m = re.search(r"_e?(\d{6})_", name)
    return int(m.group(1)) if m else -1


def load_img(path, max_side=768):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((max_side, max_side))
    return im


def main():
    import torch
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    only = None
    if os.environ.get("STEPS"):
        only = {int(s) for s in os.environ["STEPS"].split(",") if s.strip()}
    merge = "--merge" in sys.argv

    by = {}
    for p in sorted(SAMPLES.glob("*.png")):
        if p.name.startswith("._"):  # macOS AppleDouble sidecars from tar
            continue
        by.setdefault(step_of(p.name), []).append(p)
    steps = sorted(s for s in by if only is None or s in only)
    print(f"model {MODEL_ID} steps={steps} track={TRACK}", flush=True)

    if "Qwen3" in MODEL_ID:
        from transformers import Qwen3VLForConditionalGeneration, Qwen3VLProcessor
        model = Qwen3VLForConditionalGeneration.from_pretrained(
            MODEL_ID, torch_dtype=torch.bfloat16, device_map="auto")
        processor = Qwen3VLProcessor.from_pretrained(MODEL_ID)
    else:
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            MODEL_ID, torch_dtype=torch.bfloat16, device_map="auto")
        try:
            # direct class: AutoProcessor also resolves a video processor,
            # which hard-requires torchvision (may be absent on DL AMI base env)
            from transformers import Qwen2VLProcessor
            processor = Qwen2VLProcessor.from_pretrained(MODEL_ID)
        except Exception:
            processor = AutoProcessor.from_pretrained(MODEL_ID)

    refs = [load_img(ROOT / "data_ref" / n) for n in ("cat-front.png", "cat-side.png")]
    out_path = CK / "scores-vlm.json"
    scores = json.load(open(out_path)) if out_path.exists() else {}
    failed = []

    def score_one(p):
        content = [{"type": "text", "text": PROMPT.format(n=1) + FORMAT_NOTE},
                   {"type": "image", "image": refs[0]},
                   {"type": "image", "image": refs[1]},
                   {"type": "text", "text": "RENDER 1"},
                   {"type": "image", "image": load_img(p)}]
        messages = [{"role": "user", "content": content}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        image_inputs = [c["image"] for c in content if c.get("type") == "image"]
        # nested per-example list: flat list is silently dropped by
        # Qwen2VLProcessor (model then scores text-only, pass=[])
        inputs = processor(text=[text], images=[image_inputs],
                           padding=True, return_tensors="pt").to("cuda")
        gen = model.generate(**inputs, max_new_tokens=1200, do_sample=False)
        trimmed = [o[len(i):] for i, o in zip(inputs.input_ids, gen)]
        reply = processor.batch_decode(trimmed, skip_special_tokens=True)[0]
        print(f"reply[{p.name}]: {reply[:400]}", flush=True)
        body = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        res = None
        try:
            res = json.loads(body)
        except Exception:
            m = re.search(r"\[.*\]|\{.*\}", body, re.S)
            if m:
                res = json.loads(m.group(0))
        if isinstance(res, dict):
            res = [res]
        if not isinstance(res, list) or not res:
            raise ValueError(f"empty/non-list reply: {res!r}")
        return res[0]

    for step in steps:
        files = by[step]
        rows = []
        step_failed = False
        for k, p in enumerate(files, 1):
            try:
                r = score_one(p)
            except Exception as e:
                failed.append((f"{step}/{k}", f"{type(e).__name__}: {e}"))
                step_failed = True
                continue
            ok = set(r.get("pass", [])) & set(range(1, 8))
            rows.append(dict(file=p.name, score=len(ok), passed=sorted(ok), full_body=r.get("full_body"),
                             blocking_ok=BLOCKING <= ok and bool(r.get("full_body")),
                             anatomy_ok=r.get("cats") == 1 and (r.get("tails") or 0) <= 1 and not r.get("extra_limbs") and not r.get("tail_too_long"),
                             age=r.get("age"), age_ok=r.get("age") in ("adult", "senior"),
                             cats=r.get("cats"), tails=r.get("tails"), lettering=r.get("lettering"), gear=r.get("gear"), style=r.get("style"),
                             artifacts=r.get("artifacts"), note=r.get("note")))
        if step_failed or len(rows) != len(files):
            continue
        lock = bool(rows) and all(x["score"] >= 6 and x["blocking_ok"] and x["anatomy_ok"] and not x.get("lettering") and x.get("age_ok") for x in rows)
        scores[str(step)] = dict(min=min(x["score"] for x in rows), mean=round(sum(x["score"] for x in rows) / len(rows), 2),
                                 lock=lock, renders=rows, scorer=f"local:{MODEL_ID}")
        json.dump(scores, open(out_path, "w"), indent=1)
        print(f"step {step} scored min={scores[str(step)]['min']} mean={scores[str(step)]['mean']} lock={lock}", flush=True)

    for s, v in sorted(scores.items(), key=lambda kv: int(kv[0])):
        print(f"{s:>6} {v['min']:>3} {v['mean']:>5} {'LOCK' if v['lock'] else '    '}  " +
              " ".join(f"{x['score']}{'' if x['blocking_ok'] else '*'}{'' if x.get('anatomy_ok', True) else '!'}" for x in v["renders"]))
    if failed:
        print("FAILED:", failed, flush=True)

    if merge:
        main_path = CK / "scores.json"
        existing = json.load(open(main_path)) if main_path.exists() else {}
        added = []
        for s, v in scores.items():
            if s not in existing:
                existing[s] = v
                added.append(s)
        json.dump(existing, open(main_path, "w"), indent=1)
        print(f"merged steps {added} into scores.json (existing steps untouched)", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

"""stage 6: Ember scores every checkpoint's sample renders against the 7-point scorecard.
pulls new samples from the gpu host over the tunnel (http://127.0.0.1:18765/out/sample/), one Ember request per
checkpoint (all its samples + 2 reference crops), writes data/checkpoints/scores.json and a per-checkpoint verdict.
lock rule: >= 6/7 on every sample with blocking points 1 (blaze), 5 (white chest/belly/legs/paws), 6 (ringed tail)
passing and the full body in frame."""
import json, re, urllib.error, urllib.request, collections as C
from common import *

import os
HOST = f"http://127.0.0.1:{os.environ.get('TUNNEL_PORT', '18765')}"
TRACK = os.environ.get("TRACK", "")
CK = DATA / "checkpoints" / TRACK; SAMPLES = CK / "samples"
PROMPTS = Path(os.environ["PROMPTS_FILE"]) if os.environ.get("PROMPTS_FILE") else ROOT / "config" / (f"sample_prompts_{TRACK}.txt" if TRACK else "sample_prompts.txt")
BLOCKING = {1, 5, 6}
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


def pull():
    SAMPLES.mkdir(parents=True, exist_ok=True)
    try:
        html = urllib.request.urlopen(HOST + "/out/sample/", timeout=30).read().decode()
    except urllib.error.HTTPError as e:
        if e.code == 404: return []        # no checkpoint has written samples yet
        raise
    names = sorted(set(re.findall(r'href="([^"]+\.png)"', html)))
    for n in names:
        if not (SAMPLES / n).exists():
            (SAMPLES / n).write_bytes(urllib.request.urlopen(f"{HOST}/out/sample/{n}", timeout=120).read())
    return names


def step_of(name):
    m = re.search(r"_e?(\d{6})_", name)
    return int(m.group(1)) if m else -1   # kohya writes e000000 / 000000 for the pre-train baseline


if __name__ == "__main__":
    if not os.environ.get("NO_PULL"): pull()   # NO_PULL=1 prints the table from cached scores, no tunnel needed
    out = CK / "scores.json"
    scores = json.load(open(out)) if out.exists() else {}
    by = C.defaultdict(list)
    for p in sorted(SAMPLES.glob("*.png")): by[step_of(p.name)].append(p)
    ref = [img_part(jpeg_b64(Image.open(ROOT / "data_ref" / n).convert("RGB"))) for n in ("cat-front.png", "cat-side.png")]
    for step, files in sorted(by.items()):
        n_prompts = sum(1 for l in open(PROMPTS) if l.strip())
        if str(step) in scores or len(files) < n_prompts: continue   # skip until kohya has written every sample
        parts = [{"type": "text", "text": PROMPT.format(n=len(files))}] + ref
        for k, p in enumerate(files, 1):
            parts += [{"type": "text", "text": f"RENDER {k}"}, img_part(jpeg_b64(Image.open(p).convert("RGB"), 768))]
        res = ember_json(parts, [p.name for p in files])
        rows = []
        for r in res:
            ok = set(r.get("pass", [])) & set(range(1, 8))
            rows.append(dict(file=files[r["k"] - 1].name, score=len(ok), passed=sorted(ok), full_body=r.get("full_body"),
                             blocking_ok=BLOCKING <= ok and bool(r.get("full_body")),
                             anatomy_ok=r.get("cats") == 1 and (r.get("tails") or 0) <= 1 and not r.get("extra_limbs") and not r.get("tail_too_long"),
                             age=r.get("age"), age_ok=r.get("age") in ("adult", "senior"),  # hidden tail: not judgeable
                             cats=r.get("cats"), tails=r.get("tails"), lettering=r.get("lettering"), gear=r.get("gear"), style=r.get("style"),
                             artifacts=r.get("artifacts"), note=r.get("note")))
        lock = bool(rows) and all(x["score"] >= 6 and x["blocking_ok"] and x["anatomy_ok"] and not x.get("lettering") and x.get("age_ok") for x in rows)
        scores[str(step)] = dict(min=min(x["score"] for x in rows), mean=round(sum(x["score"] for x in rows) / len(rows), 2),
                                 lock=lock, renders=rows)
        json.dump(scores, open(out, "w"), indent=1)
    print(f"{'step':>6} {'min':>3} {'mean':>5} lock  per-render")
    for s, v in sorted(scores.items(), key=lambda kv: int(kv[0])):
        print(f"{s:>6} {v['min']:>3} {v['mean']:>5} {'LOCK' if v['lock'] else '    '}  " +
              " ".join(f"{x['score']}{'' if x['blocking_ok'] else '*'}{'' if x.get('anatomy_ok', True) else '!'}" for x in v["renders"]))
    print("* = a blocking point failed or the body is cropped, ! = anatomy (cats, tails, limbs) failed")

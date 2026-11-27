"""Prompt Rounds on the base model (no LoRA) to choose coat and age words before they go into captions: each variant
renders the same 3 seeds, Ember judges coat colour, age and style. one variant = one round, named per RENDER-NAMING.md
(txt2img, model code), records in renders/txt2img/<model>/txt2img-rNN/. usage: python3 scripts/word_test.py <model> <first round>"""
import json, os, sys
from common import *
from count_tokens import count, LIMIT
from local_render import graph, render

MODEL = sys.argv[1]; R0 = int(sys.argv[2])
URL = os.environ.get("COMFY_URL", "http://127.0.0.1:18188")
CK = {"illustrious-xl-v2.0": "illustriousXL_v2.safetensors", "sdxl-base-1.0": "sd_xl_base_1.0.safetensors"}[MODEL]
STYLE = "full body, storybook illustration, best quality, amazing quality, very aesthetic, absurdres"
BASE = "cat, solo, no humans, animal focus, {words}, sitting upright, living room, " + STYLE
VARIANTS = ["brown tabby and white cat", "dark brown and black tabby and white cat", "grey-brown tabby and white cat",
            "adult cat, dark brown and black tabby and white cat", "old cat, dark brown and black tabby and white cat",
            "mature cat, slim body, dark brown and black tabby and white cat"]
SEEDS = [5101, 5102, 5103]
JUDGE = """{n} drawn cats, each preceded by 'IMAGE <k>'. For each: the colour of the tabby parts of the coat, the age the
cat reads as, and the style. Reply ONLY a JSON array: [{{"k": int, "coat": "orange|ginger|brown|dark brown|grey|black|grey-brown|other",
"age": "kitten|young|adult|senior", "style": "illustration|photo|3d"}}]"""

if __name__ == "__main__":
    out = []
    for i, w in enumerate(VARIANTS):
        n = R0 + i; slug = f"txt2img-r{n:02d}"; p = BASE.format(words=w); t = count(p)
        assert t < LIMIT, (t, p)
        rd = ROOT / "renders/txt2img" / MODEL / slug; idir = DATA / "renders/txt2img" / MODEL / slug
        rd.mkdir(parents=True, exist_ok=True); idir.mkdir(parents=True, exist_ok=True)
        files = []
        for s in SEEDS:
            f = idir / f"{slug}-s{s}-1024x1024.png"
            if not f.exists(): render(graph(p, s, lora=None, ckpt=CK, prefix=slug), url=URL).save(f)
            files.append(f)
        parts = [{"type": "text", "text": JUDGE.format(n=len(files))}]
        for k, f in enumerate(files, 1): parts += [{"type": "text", "text": f"IMAGE {k}"}, img_part(jpeg_b64(Image.open(f).convert("RGB")))]
        res = ember_json(parts, [f.name for f in files])
        (rd / f"{slug}-prompt.txt").write_text(p + "\n"); (rd / f"{slug}-negative.txt").write_text("")
        (rd / "record.md").write_text(
            f"# Prompt Round {n} — {MODEL} — coat and age words: \"{w}\"\n\n```\nRound:         Prompt Round {n} — {MODEL}\n"
            f"Method:        txt2img — no image input, no LoRA\nModel:         {MODEL} ({CK})\nBase:          word test series for Buddy LoRA captions\n"
            f"Change:        coat and age words: {w}\nPrompt:        {p}\nNegative:      empty\nToken count:   {t}, CLIP, under {LIMIT}\n"
            f"Seed:          sweep, {', '.join(map(str, SEEDS))}\nSize:          1024x1024\nSampler:       euler_ancestral, scheduler normal\n"
            f"Steps / CFG:   28 steps, CFG 5.5\nComparability: Comparable within this series, only the coat and age words differ\n"
            f"Score:         Ember coat / age / style per seed: {json.dumps([(r.get('coat'), r.get('age'), r.get('style')) for r in res])}\n"
            f"Status:        Scored — not locked\n```\n")
        out.append((n, w, [(r.get("coat"), r.get("age")) for r in res]))
        print(f"r{n:02d} {w:62} {[(r.get('coat'), r.get('age')) for r in res]}")

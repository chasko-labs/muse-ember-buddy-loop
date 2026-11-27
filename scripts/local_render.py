"""one LoRA check render on a ComfyUI (local <host> by default, or COMFY_URL). defaults follow the scene team's
feedback and CONCEPT-SHEET.md: square 1024, `cat, solo, no humans, animal focus` first, one pose tag, LoRA strength 0.8,
empty negative, euler_ancestral / normal / 28 steps / cfg 5.5. the prompt is CLIP-counted first and refused at 75+.
usage: python3 scripts/local_render.py <lora file> [strength]  env: CKPT, POS, SEED, COMFY_URL, OUT
writes <OUT or data/local>/<ckpt>-<lora>-s<strength>-s<seed>-1024x1024.png and a .json sidecar"""
import io, json, os, sys, time, urllib.parse, urllib.request, uuid
from common import *

URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
LORA = "buddy_cat_drawn_latest.safetensors"   # defaults; argv is read only when run as a script
STRENGTH = 0.8
CKPT = os.environ.get("CKPT", "illustriousXL_v2.safetensors")
SEED = int(os.environ.get("SEED", 1798496666))
W = H = 1024
STYLE = ("storybook illustration, best quality, amazing quality, very aesthetic, absurdres" if "illustrious" in CKPT.lower()
         else "photo, best quality, natural light, sharp focus")
POS = os.environ.get("POS") or (
    "cat, solo, no humans, animal focus, buddy_cat, white and tabby cat, tabby markings on head, yellow-green eyes, "
    f"ringed tail, sitting upright, wooden desk, handheld game console, lamp light, full body, {STYLE}")
NEG = ""  # no negatives (Bryan's rule); style is carried by the positive prompt


def graph(prompt, seed, lora=LORA, strength=STRENGTH, ckpt=CKPT, w=W, h=H, prefix="buddy_check"):
    g = _graph(prompt, seed, lora, strength, ckpt, w, h, prefix)
    if lora is None:   # base model only: clip and model straight from the checkpoint
        del g["2"]
        for n in ("3", "4"): g[n]["inputs"]["clip"] = ["1", 1]
        g["6"]["inputs"]["model"] = ["1", 0]
    return g


def _graph(prompt, seed, lora, strength, ckpt, w, h, prefix):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "LoraLoader", "inputs": {"model": ["1", 0], "clip": ["1", 1], "lora_name": lora,
                                                     "strength_model": strength, "strength_clip": strength}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 1], "text": prompt}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 1], "text": NEG}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "positive": ["3", 0], "negative": ["4", 0],
                                                 "latent_image": ["5", 0], "seed": seed, "steps": 28, "cfg": 5.5,
                                                 "sampler_name": "euler_ancestral", "scheduler": "normal", "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}},
    }


def post(path, body, url=URL):
    req = urllib.request.Request(url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def render(g, url=URL, limit=900):
    """queue a graph, wait (bounded), return the PIL image"""
    pid = post("/prompt", {"prompt": g, "client_id": str(uuid.uuid4())}, url)["prompt_id"]
    deadline = time.time() + limit
    while time.time() < deadline:
        h = json.load(urllib.request.urlopen(f"{url}/history/{pid}", timeout=60))
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error": raise RuntimeError(f"comfyui error: {json.dumps(st)[:400]}")
            img = h[pid]["outputs"]["8"]["images"][0]
            q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
            return Image.open(io.BytesIO(urllib.request.urlopen(f"{url}/view?{q}", timeout=120).read()))
        time.sleep(3)
    raise TimeoutError(pid)


if __name__ == "__main__":
    if len(sys.argv) > 1: LORA = sys.argv[1]
    if len(sys.argv) > 2: STRENGTH = float(sys.argv[2])
    from count_tokens import count, LIMIT
    n = count(POS)
    if n >= LIMIT: raise SystemExit(f"prompt is {n} CLIP tokens, at or over {LIMIT}: not rendered")
    out_dir = Path(os.environ.get("OUT", DATA / "local")); out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{Path(CKPT).stem}-{Path(LORA).stem}-s{STRENGTH}-s{SEED}-{W}x{H}"
    render(graph(POS, SEED, lora=LORA, strength=STRENGTH)).save(out_dir / f"{stem}.png")
    json.dump(dict(prompt=POS, negative="empty", tokens=n, lora=LORA, strength=STRENGTH, checkpoint=CKPT, seed=SEED,
                   size=f"{W}x{H}", sampler="euler_ancestral", scheduler="normal", steps=28, cfg=5.5),
              open(out_dir / f"{stem}.json", "w"), indent=1)
    print(out_dir / f"{stem}.png", f"({n} tokens)")

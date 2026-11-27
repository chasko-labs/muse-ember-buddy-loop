"""post one tiny graph to a ComfyUI and print its answer or error body; lists checkpoints it can see.
usage: python3 scripts/comfy_probe.py <url> <ckpt> <lora>"""
import json, sys, urllib.request, urllib.error
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from local_render import graph

url, ckpt, lora = sys.argv[1], sys.argv[2], sys.argv[3]
info = json.load(urllib.request.urlopen(f"{url}/object_info/CheckpointLoaderSimple", timeout=30))
print("checkpoints:", info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0])
req = urllib.request.Request(f"{url}/prompt", json.dumps({"prompt": graph("test", 1, lora=lora, ckpt=ckpt)}).encode(),
                             {"Content-Type": "application/json"})
try:
    print(urllib.request.urlopen(req, timeout=30).read()[:300])
except urllib.error.HTTPError as e:
    print(e.code, e.read()[:800])

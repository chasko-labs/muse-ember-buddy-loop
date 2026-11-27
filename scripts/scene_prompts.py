"""scene prompts for the steamos-sata article, from CONCEPT-SHEET.md (<source-repo> 358118c).
template: cat, solo, no humans, animal focus, buddy_cat, <identity phrase>, yellow-green eyes, ringed tail, <pose>,
<scene>, full body, <style>. empty negative. every prompt is CLIP-counted; usage: python3 scripts/scene_prompts.py"""
import csv
from common import *

IDENTITY = "mature cat, dark brown and black tabby and white cat, tabby markings on head"   # dataset v4 identity, same words as the captions
# trigger per model: Illustrious LoRAs from v0.5 use `ohwx cat` (buddy_cat printed as a signature on Illustrious);
# SDXL Base LoRAs keep buddy_cat, which never printed as text there
import os
TRIGGER = {"illustrious-xl-v2.0": "ohwx cat", "sdxl-base-1.0": "buddy_cat"}
if os.environ.get("TRIGGER"): TRIGGER = {k: os.environ["TRIGGER"] for k in TRIGGER}   # e.g. buddy_cat for LoRAs before v0.5
STYLE = {"illustrious-xl-v2.0": "full body, storybook illustration, best quality, amazing quality, very aesthetic, absurdres",
         "sdxl-base-1.0": "full body, photo, best quality, sharp focus"}
CKPT = {"illustrious-xl-v2.0": "illustriousXL_v2.safetensors", "sdxl-base-1.0": "sd_xl_base_1.0.safetensors"}


def scenes():
    return list(csv.DictReader(open(ROOT / "config/scenes-steamos-sata.tsv"), delimiter="\t"))


def prompt(model, row):
    return (f"solo, no humans, animal focus, {TRIGGER[model]}, {IDENTITY}, yellow-green eyes, ringed tail, "
            f"{row['pose']}, {row['scene']}, {STYLE[model]}")


if __name__ == "__main__":
    from count_tokens import count, LIMIT
    for r in scenes():
        for m in STYLE:
            c = count(prompt(m, r)); print(f"{c:3} {'OVER' if c >= LIMIT else 'ok  '} {m:20} {r['id']}")

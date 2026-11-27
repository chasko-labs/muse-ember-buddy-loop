"""stage 3c: exposure lift for crops Ember scored dark but otherwise usable (Buddy, sharp, no other animal or person).
the lift: per-channel autocontrast with 1% clipping, then a gamma that brings mean luminance to 0.45. writes
data/treated/<stem>-lift.jpg; 03b_score then scores the lifted crop like any other, so Ember confirms the coat reads
true before 04 can use it. 04_build_dataset maps <stem>-lift back to its source for clusters and the ledger."""
import json
import numpy as np
from PIL import ImageOps
from common import *

if __name__ == "__main__":
    sc = [json.loads(l) for l in open(DATA / "manifest/scores.jsonl")]
    todo = [s for s in sc if s.get("exposure") == "dark" and s.get("is_buddy") and s.get("sharp")
            and not s.get("other_animal_or_person") and not Path(s["file"]).stem.endswith("-lift")]
    n = 0
    for s in todo:
        out = DATA / "treated" / (Path(s["file"]).stem + "-lift.jpg")
        if out.exists(): continue
        im = ImageOps.autocontrast(Image.open(DATA / "treated" / s["file"]).convert("RGB"), cutoff=1)
        a = np.asarray(im).astype(np.float32) / 255
        lum = float((0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]).mean())
        g = np.log(0.45) / np.log(max(min(lum, 0.95), 0.02))
        Image.fromarray((np.clip(a ** g, 0, 1) * 255).astype(np.uint8)).save(out, quality=95)
        n += 1
    print(f"{len(todo)} dark, sharp crops; {n} lifted -> data/treated/*-lift.jpg")

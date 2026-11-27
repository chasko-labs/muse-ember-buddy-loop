"""stage 4: pick ~25 from Ember's scores. rank = visible scorecard points + quality; drop dark, blurry, not-buddy,
gear that hides markings; one photo per 90s burst; harness capped at 30%; view/pose quotas; contact sheet + thin buckets."""
import csv, json, sys
from datetime import datetime
from common import *
TARGET = {"front": 4, "three_quarter": 5, "profile": 5, "sitting": 4, "lying": 3, "walking": 3, "tail_closeup": 2}
N = int(sys.argv[1]) if len(sys.argv) > 1 else 25

def ts(s):
    try: return datetime.strptime(s, "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception: return None

if __name__ == "__main__":
    inv = {Path(r["file"]).stem: r for r in csv.DictReader(open(DATA / "manifest/inventory.csv"))}
    tri = {Path(json.loads(l)["file"]).stem: json.loads(l) for l in open(DATA / "manifest/triage.jsonl")}
    cand = []
    for l in open(DATA / "manifest/scores.jsonl"):
        s = json.loads(l); st = Path(s["file"]).stem; t = tri.get(st, {})
        if "error" in s or not s.get("is_buddy") or s.get("exposure") != "good" or not s.get("sharp") or s.get("gear_hides_markings"): continue
        if t.get("ears_cut") or t.get("occluded"): continue
        rank = len(set(s.get("visible", [])) & set(range(1, 8))) + s.get("quality", 0) - (1 if t.get("gear") not in ("none", None) else 0)
        cand.append(dict(stem=st, rank=rank, t=ts(inv.get(st, {}).get("taken", "")), view=t.get("view"), pose=t.get("pose"), gear=t.get("gear")))
    cand.sort(key=lambda c: -c["rank"])
    chosen, got, times, harness = [], {k: 0 for k in TARGET}, [], 0
    def ok(c):
        if c in chosen: return False
        if c["t"] and any(abs(c["t"] - x) < 90 for x in times): return False
        if c["gear"] == "harness" and harness >= int(N * 0.3): return False
        return True
    def take(c, why):
        global harness
        chosen.append(c); c["why"] = why; c["t"] and times.append(c["t"]); harness += c["gear"] == "harness"
    for key in ("view", "pose"):
        for c in cand:
            k = c[key]
            if k in TARGET and got[k] < TARGET[k] and ok(c): take(c, k); got[k] += 1
    for c in cand:
        if len(chosen) >= N: break
        if ok(c): take(c, "fill")
    chosen = chosen[:N]
    SEL = DATA / "selected"
    for p in SEL.glob("*"): p.unlink()
    for c in chosen: (SEL / (c["stem"] + ".jpg")).write_bytes((DATA / "treated" / (c["stem"] + ".jpg")).read_bytes())
    thin = {k: TARGET[k] - got[k] for k in TARGET if got[k] < TARGET[k]}
    json.dump(dict(candidates=len(cand), chosen=chosen, thin_buckets=thin), open(DATA / "manifest/selected.json", "w"), indent=1)
    cols, tw = 5, 256; sheet = Image.new("RGB", (cols * tw, ((len(chosen) + cols - 1) // cols) * tw), "#222")
    for i, c in enumerate(chosen):
        im = Image.open(SEL / (c["stem"] + ".jpg")).convert("RGB"); im.thumbnail((tw, tw))
        sheet.paste(im, ((i % cols) * tw + (tw - im.width) // 2, (i // cols) * tw + (tw - im.height) // 2))
    (DATA / "contact").mkdir(exist_ok=True); sheet.save(DATA / "contact/selected.jpg", quality=85)
    import time; sheet.save(DATA / f"contact/selected-{time.strftime('%Y%m%dT%H%M%S')}.jpg", quality=85)   # history for the story
    print(f"{len(cand)} candidates, selected {len(chosen)} (harness {harness}); thin buckets: {thin or 'none'}")

"""stage 4 (dataset v3 onward): the whole usable library, not a hand-sized sample.
gates, all from Ember's scores: is Buddy, exposure good, sharp, no other animal or person in the crop, quality >= 2.
gear that hides markings is kept when quality >= 3, because 05_caption names the gear so it binds to its own words.
near-duplicate clusters (phash <= 6, 01_inventory) keep their 3 best crops.
repeats (kohya folder prefix): walking 3, standing 2, everything else 1, because walking and standing on all fours are
the poses the scene renders break on and the library is thin there.
writes data/datasets/<name>/<repeats>_buddy_cat/<stem>.jpg, data/manifest/dataset.json, a contact sheet, and the
dataset record docs/datasets/<name>.md. usage: python3 scripts/04_build_dataset.py buddy-photo-v3"""
import csv, json, sys, collections as C
from common import *

NAME = sys.argv[1] if len(sys.argv) > 1 else "buddy-photo-v3"
REPEATS = {"walking": 3, "standing": 2}

if __name__ == "__main__":
    inv = {Path(r["file"]).stem: r for r in csv.DictReader(open(DATA / "manifest/inventory.csv"))}
    sc = [json.loads(l) for l in open(DATA / "manifest/scores.jsonl")]
    why = {}
    keep = []
    for s in sc:
        st = Path(s["file"]).stem
        if not s.get("is_buddy"): why[st] = "not buddy (score)"
        elif s.get("exposure") != "good": why[st] = f"exposure {s.get('exposure')}"
        elif not s.get("sharp"): why[st] = "not sharp"
        elif s.get("other_animal_or_person"): why[st] = "other animal or person in crop"
        elif s.get("quality", 0) < 2: why[st] = "quality 1"
        elif s.get("gear_hides_markings") and s.get("quality", 0) < 3: why[st] = "gear hides markings, quality < 3"
        else: keep.append(s)
    # near-duplicate clusters: root = the first photo of the cluster in inventory order
    root = {}
    for st, r in inv.items():
        d = Path(r["dup_of"]).stem if r.get("dup_of") else st
        root[st] = root.get(d, d)
    by = C.defaultdict(list)
    src = lambda st: st[:-5] if st.endswith("-lift") else st
    for s in keep: by[root.get(src(Path(s["file"]).stem), src(Path(s["file"]).stem))].append(s)
    chosen = []
    for cl, ms in by.items():
        ms.sort(key=lambda s: (-s.get("quality", 0), -len(s.get("visible", []))))
        chosen += ms[:3]
        for s in ms[3:]: why[Path(s["file"]).stem] = "near-duplicate cluster over 3"
    out = DATA / "datasets" / NAME
    if out.exists():
        for p in out.rglob("*"):
            if p.is_file(): p.unlink()
    rows = []
    for s in chosen:
        st = Path(s["file"]).stem; rep = REPEATS.get(s.get("pose"), 1)
        d = out / f"{rep}_buddy_cat"; d.mkdir(parents=True, exist_ok=True)
        (d / f"{st}.jpg").write_bytes((DATA / "treated" / f"{st}.jpg").read_bytes())
        rows.append(dict(stem=st, repeats=rep, pose=s.get("pose"), framing=s.get("framing"), quality=s.get("quality"),
                         visible=s.get("visible"), gear_hides=s.get("gear_hides_markings")))
    json.dump(dict(name=NAME, images=len(rows), rows=rows, excluded=why), open(DATA / "manifest/dataset.json", "w"), indent=1)
    eff = sum(r["repeats"] for r in rows)
    rec = ROOT / "docs/datasets"; rec.mkdir(parents=True, exist_ok=True)
    fr = C.Counter(r["framing"] for r in rows); po = C.Counter(r["pose"] for r in rows)
    (rec / f"{NAME}.md").write_text(
        f"# {NAME}\n\nsource: Buddy's Google Photos export, 1001 files (00_ingest -> 969 working images). every image passed "
        f"Ember's crop score before inclusion; gates in scripts/04_build_dataset.py\n\n"
        f"| measure | value |\n| --- | --- |\n| images | {len(rows)} |\n| images x repeats per epoch | {eff} |\n"
        f"| with gear hiding markings (gear captioned) | {sum(1 for r in rows if r['gear_hides'])} |\n"
        f"| framing | {', '.join(f'{k} {v}' for k, v in fr.most_common())} |\n| pose | {', '.join(f'{k} {v}' for k, v in po.most_common())} |\n"
        f"| repeats | walking 3, standing 2, others 1 |\n\n"
        f"excluded crops and why: {', '.join(f'{k} {v}' for k, v in C.Counter(why.values()).most_common())}. "
        f"per-image scores: data/manifest/dataset.json (archived to s3 with the run)\n")
    cols, tw = 20, 96; sheet = Image.new("RGB", (cols * tw, ((len(rows) + cols - 1) // cols) * tw), "#111")
    for i, r in enumerate(rows):
        im = Image.open(out / f"{r['repeats']}_buddy_cat" / f"{r['stem']}.jpg").convert("RGB"); im.thumbnail((tw - 2, tw - 2))
        sheet.paste(im, ((i % cols) * tw + 1, (i // cols) * tw + 1))
    (DATA / "contact").mkdir(exist_ok=True); sheet.save(DATA / f"contact/{NAME}.jpg", quality=82)
    print(f"{NAME}: {len(rows)} images, {eff} per epoch with repeats; excluded {len(why)}: {dict(C.Counter(why.values()))}")
    print("pose", dict(po)); print("framing", dict(fr))

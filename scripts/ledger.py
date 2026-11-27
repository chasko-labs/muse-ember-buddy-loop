"""the photo ledger: one row per working image (and one per source file that produced none), with the furthest stage it
reached and why it stopped. every number this project reports about the library comes from this file.
exits non-zero if any source file in Inbox or any working image has no row, or a row has no disposition.
writes data/manifest/ledger.csv and prints the funnel. usage: python3 scripts/ledger.py"""
import csv, json, sys, collections as C
from common import *

src_rows = list(csv.DictReader(open(DATA / "manifest/sources.csv")))
inv = {r["file"]: r for r in csv.DictReader(open(DATA / "manifest/inventory.csv"))}
tri = {r["file"]: r for r in (json.loads(l) for l in open(DATA / "manifest/triage.jsonl"))}
queue = set((DATA / "manifest/inpaint_queue.txt").read_text().split())
skips = json.load(open(DATA / "manifest/treat_skips.json"))
scores = {Path(r["file"]).stem: r for r in (json.loads(l) for l in open(DATA / "manifest/scores.jsonl"))}
ds = json.load(open(DATA / "manifest/dataset.json"))
in_ds = {r["stem"]: r for r in ds["rows"]}
excl = ds["excluded"]
caps = json.load(open(DATA / "manifest/captions.json")) if (DATA / "manifest/captions.json").exists() else {}
# dataset v4 = v3 minus Ember's text scan; v5 = the same images with the trigger ohwx cat (Illustrious)
texty = json.load(open(DATA / "manifest/text_in_image.json")) if (DATA / "manifest/text_in_image.json").exists() else {}
FINAL = "buddy-photo-v4/v5" if texty else ds["name"]

out = []
for s in src_rows:
    base = dict(source=s["source"], kind=s["kind"], working=s["produced"])
    if not s["produced"]:
        out.append(dict(base, stage="00_ingest", disposition="no working image", reason=s["note"])); continue
    f = s["produced"]; st = Path(f).stem
    if f not in inv or inv[f]["ok"] != "1":
        out.append(dict(base, stage="01_inventory", disposition="unreadable", reason=inv.get(f, {}).get("taken", "missing"))); continue
    if f not in tri:
        out.append(dict(base, stage="02_triage", disposition="not triaged", reason="")); continue
    t = tri[f]
    if f in skips:
        out.append(dict(base, stage="03_treat", disposition="excluded", reason=skips[f])); continue
    if f in queue:
        out.append(dict(base, stage="03_treat", disposition="excluded",
                        reason="another animal or person overlaps Buddy; no inpainting (reserved method)")); continue
    for variant in (st, st + "-lift"):
        if variant not in scores: continue
        if variant in in_ds and variant in texty:
            out.append(dict(base, crop=variant + ".jpg", stage="05b_text_scan", disposition="excluded", reason=f"text in image: {texty[variant]}"))
        elif variant in in_ds:
            r = in_ds[variant]
            out.append(dict(base, crop=variant + ".jpg", stage="04_dataset", disposition=f"in {FINAL}",
                            reason=f"repeats {r['repeats']}, pose {r['pose']}, framing {r['framing']}" + (", exposure lifted" if variant.endswith("-lift") else ""),
                            captioned="yes" if variant in caps else "no"))
        else:
            out.append(dict(base, crop=variant + ".jpg", stage="04_dataset", disposition="excluded", reason=excl.get(variant, "not selected")))
    if st not in scores:
        out.append(dict(base, stage="03b_score", disposition="not scored", reason="crop missing"))

cols = ["source", "kind", "working", "crop", "stage", "disposition", "reason", "captioned"]
with open(DATA / "manifest/ledger.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, cols, extrasaction="ignore"); w.writeheader(); w.writerows(out)

inbox = {p.name for p in INBOX.iterdir() if p.is_file() and not p.name.startswith(".")}
missing_src = inbox - {r["source"] for r in out}
missing_work = set(working_images()) - {r["working"] for r in out if r.get("working")}
blank = [r for r in out if not r.get("disposition")]
print(f"ledger: {len(out)} rows for {len(inbox)} source files")
for (stage, disp), n in sorted(C.Counter((r["stage"], r["disposition"]) for r in out).items()): print(f"  {stage:13} {disp:28} {n}")
fails = [m for m, x in (("source files with no row", missing_src), ("working images with no row", missing_work), ("rows with no disposition", blank)) if x]
for m in fails: print("FAIL", m)
sys.exit(1 if fails else 0)

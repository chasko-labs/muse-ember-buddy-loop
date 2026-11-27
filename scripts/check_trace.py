"""fail unless every Ember-judged row in a manifest traces to a successful call in this run that names its file.
also fails on: manifest error rows, successful call records with no file list, stage manifests that are missing.
usage: python3 scripts/check_trace.py <run-id> [stage ...]"""
import json, sys
from common import *

STAGES = {"02_triage": "triage.jsonl", "03b_score": "scores.jsonl", "06_score_checkpoints": None, "05_caption": None}

run = sys.argv[1]
want = sys.argv[2:] or ["02_triage", "03b_score"]
calls = [r for r in (json.loads(l) for l in open(TRACE)) if r.get("run") == run and not r.get("error")]
bad = 0
nofiles = [c for c in calls if not c.get("files")]
if nofiles:
    print(f"FAIL {len(nofiles)} successful calls in {run} have no file list"); bad += 1
for stage in want:
    traced = {f for c in calls if c["stage"] == stage for f in (c.get("files") or [])}
    name = STAGES.get(stage)
    if not name:
        print(f"{stage:22} traced files {len(traced):5}  (no manifest to join)"); continue
    man = DATA / "manifest" / name
    if not man.exists():
        print(f"FAIL {stage}: {man} missing"); bad += 1; continue
    recs = [json.loads(l) for l in open(man)]
    errs = [r["file"] for r in recs if "error" in r]
    untraced = [r["file"] for r in recs if r["file"] not in traced]
    ok = not errs and not untraced
    bad += not ok
    print(f"{stage:22} rows {len(recs):5}  traced by name {len(recs) - len(untraced):5}  error rows {len(errs):3}  "
          f"calls {sum(1 for c in calls if c['stage'] == stage):4}  {'ok' if ok else 'FAIL'}")
    for f in (errs + untraced)[:5]: print("   ", f)
sys.exit(1 if bad else 0)

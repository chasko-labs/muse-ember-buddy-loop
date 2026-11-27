#!/usr/bin/env python3
"""Deterministic gate, no model calls. Checks runs/out/shard-*.jsonl against runs/manifest.json:
every id exactly once, none outside the manifest, every field valid, passed and failed recomputed from the fields,
keep recomputed with pipeline.keep(), and at least ceil(n/8) API calls with a usable reply (reply_ok) logged per shard (a shard cannot be judged
without them). Writes runs/audit.txt, keep-muse.txt (kept ids) and SUMMARY.md. Exit 1 on any error.
usage: python3 audit.py [workdir]   (default: the current directory)"""
import collections, glob, json, math, sys
from pathlib import Path

from pipeline import BATCH, FIELD_POINT, keep

PF = ("pass", "fail", "hidden")
ENUMS = {"saddle": PF, "m_mark": PF, "white_legs": PF, "ringed_tail": PF, "eye_color": PF, "blaze": PF, "adult_build": PF,
         "style": ("illustration", "photo", "3d"), "gear": ("none", "collar", "harness", "leash", "other")}
TYPES = {"id": str, "cats": int, "extra_limbs": bool, "lettering": bool, "keep": bool, "passed": list, "failed": list}


def check(r):
    """first problem found in one record, or None"""
    for k in list(ENUMS) + list(TYPES):
        if k not in r:
            return f"missing field {k}"
    for k, allowed in ENUMS.items():
        if r[k] not in allowed:
            return f"{k}={r[k]!r} not in {allowed}"
    for k, t in TYPES.items():
        if not isinstance(r[k], t) or (t is int and isinstance(r[k], bool)):
            return f"{k} is not {t.__name__}"
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in r["passed"] + r["failed"]):
        return "passed/failed must hold integers"
    passed = sorted(pt for field, pt in FIELD_POINT if r[field] == "pass")
    failed = sorted(pt for field, pt in FIELD_POINT if r[field] == "fail")
    if sorted(r["passed"]) != passed or sorted(r["failed"]) != failed:
        return f"passed/failed {r['passed']}/{r['failed']} do not match the fields {passed}/{failed}"
    if keep(r) != r["keep"]:
        return f"keep mismatch stored={r['keep']} recomputed={keep(r)}"
    return None


def ok_calls(path):
    """(calls with a usable reply, other attempts) in one api_usage file"""
    ok = bad = 0
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                bad += 1
                continue
            # a call counts when its reply was usable: reply_ok true. logs from before reply_ok existed count by status 200
            good = rec["reply_ok"] is True if "reply_ok" in rec else rec.get("status") == 200
            if good: ok += 1
            else: bad += 1
    return ok, bad


def audit(work="."):
    """returns (verdict, errors, audit text, keep ids, summary text); writes nothing"""
    work = Path(work)
    manifest = json.loads((work / "runs/manifest.json").read_text())
    manifest_ids = [i for v in manifest.values() for i in v]
    errors = []
    if len(manifest_ids) != len(set(manifest_ids)):
        errors.append("manifest has duplicate ids")
    records = []
    files = sorted(glob.glob(str(work / "runs/out/shard-*.jsonl")))
    for fn in files:
        name = Path(fn).name
        for ln, line in enumerate(Path(fn).read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError as e:
                errors.append(f"{name}:{ln}: {e}")
                continue
            if not isinstance(r, dict):
                errors.append(f"{name}:{ln}: not an object")
                continue
            bad = check(r)
            if bad:
                errors.append(f"{name}:{ln}: {r.get('id')}: {bad}")
                continue
            records.append(r)

    ids = [r["id"] for r in records]
    dup = [i for i, c in collections.Counter(ids).items() if c > 1]
    missing = sorted(set(manifest_ids) - set(ids))
    extra = sorted(set(ids) - set(manifest_ids))
    if dup: errors.append(f"duplicate ids: {dup[:10]} count={len(dup)}")
    if missing: errors.append(f"missing ids: {missing[:10]} count={len(missing)}")
    if extra: errors.append(f"outside manifest: {extra[:10]} count={len(extra)}")

    non200 = 0
    for shard, shard_ids in sorted(manifest.items(), key=lambda kv: int(kv[0])):
        ok, bad = ok_calls(work / "runs/api_usage" / f"shard-{int(shard):02d}.jsonl")
        non200 += bad
        need = math.ceil(len(shard_ids) / BATCH)
        if ok < need:
            errors.append(f"shard {shard}: {ok} calls with a usable reply logged, at least {need} needed for {len(shard_ids)} pictures")
    sample_ok, sample_bad = ok_calls(work / "runs/api_usage/sample.jsonl")
    non200 += sample_bad

    keep_by, total_by = collections.Counter(), collections.Counter()
    for r in records:
        folder = r["id"].split("/")[0] if "/" in r["id"] else "."
        total_by[folder] += 1
        keep_by[folder] += bool(r["keep"])
    fail_by_point = {p: sum(1 for r in records if p in r["failed"]) for p in range(1, 8)}
    kept = sorted(r["id"] for r in records if r["keep"])

    verdict = "PASS" if not errors else "FAIL"
    lines = [f"audit: {verdict}", f"records: {len(records)} manifest: {len(manifest_ids)} files: {len(files)}", f"errors: {len(errors)}"]
    lines += errors[:50]
    lines += [f"keep {f}: {keep_by[f]}/{total_by[f]}" for f in sorted(total_by)]
    lines.append(f"keep total: {sum(keep_by.values())}/{len(records)}")
    lines += [f"failed point {p}: {fail_by_point[p]}" for p in range(1, 8)]
    lines.append(f"non-200 attempts: {non200}")
    summary = ["# Summary", "", f"Audit: {verdict}", f"Records: {len(records)}", ""]
    summary += [f"- keep {f}: {keep_by[f]}/{total_by[f]}" for f in sorted(total_by)]
    summary += [f"- keep total: {sum(keep_by.values())}/{len(records)}", "", "Per-point fail counts:"]
    summary += [f"- point {p}: {fail_by_point[p]}" for p in range(1, 8)]
    summary += ["", f"Non-200 attempts: {non200}"]
    return verdict, errors, "\n".join(lines) + "\n", kept, "\n".join(summary) + "\n"


def main(work="."):
    verdict, errors, text, kept, summary = audit(work)
    work = Path(work)
    (work / "runs").mkdir(exist_ok=True)
    (work / "runs/audit.txt").write_text(text)
    print(text, end="")
    (work / "keep-muse.txt").write_text("".join(f"{i}\n" for i in kept))
    (work / "SUMMARY.md").write_text(summary)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))

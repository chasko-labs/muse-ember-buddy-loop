"""merge every copy of ember_calls.jsonl into one canonical ledger: trace/canonical/ember_calls.jsonl

sources: the main clone and every git worktree of this repo (trace/ember_calls.jsonl), plus s3://<bucket>/run-*/**/trace/ember_calls.jsonl.
the bucket, the aws profile and the region come from --bucket/--profile/--region or TRACE_S3_BUCKET/TRACE_AWS_PROFILE/TRACE_AWS_REGION and have
no default. sources are only read, never changed, so a run still appending keeps appending.
camera-roll file names never reach the canonical ledger: every row goes through photo_ids.PhotoIds (the private map named by
PHOTO_ID_MAP) before it is keyed, and the writer refuses a ledger that still holds one.
dedupe key: the API response id when a row has one, else a sha256 of ts, stage, model, retries, secs, error, prompt hash and
the file/label lists (the prompt text alone repeats across batches, so ts + model + prompt would merge distinct calls).
rows without a run id get one from the windows table in docs/run-windows.md (between the trace-run-windows markers).
every output line goes through common.redact() before it is written.
usage: PHOTO_ID_MAP=<private map> python3 scripts/trace_merge.py [--no-s3 | --bucket B --profile P --region R] [--out PATH] [--extra FILE ...]"""
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, redact  # noqa: E402
from photo_ids import PhotoIds, leaks  # noqa: E402

OUT = ROOT / "trace/canonical/ember_calls.jsonl"
WINDOW_RE = re.compile(r"^\|\s*(run-[\w-]+)\s*\|\s*(\d{4}-\d\d-\d\dT[\d:]+Z)\s*\|\s*(\d{4}-\d\d-\d\dT[\d:]+Z|open)\s*\|")


def row_key(r):
    """stable across copies: the same call has the same key in every worktree and in s3"""
    if r.get("id"): return "id:" + str(r["id"])
    ph = hashlib.sha256((r.get("prompt") or "").encode()).hexdigest()
    basis = [r.get("ts"), r.get("stage"), r.get("model"), r.get("retries"), r.get("secs"), r.get("error"), ph, r.get("labels"), r.get("files")]
    return "h:" + hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def load_windows(windows_md):
    """[(run, start, end)] from the run-windows table; end 'open' means no upper bound"""
    out = []
    for line in Path(windows_md).read_text().splitlines():
        m = WINDOW_RE.match(line)
        if m: out.append((m.group(1), m.group(2), m.group(3)))
    return sorted(out, key=lambda w: w[1])


def assign_run(r, windows):
    """returns the run id for a row that has none, from the window that holds its ts; None when no window fits"""
    ts = r.get("ts")
    if not ts: return None
    for run, start, end in windows:
        if start <= ts and (end == "open" or ts < end): return run
    return None


def merge(sources, windows, ids=None):
    """sources: iterable of (label, iterable of json lines). ids: a PhotoIds; every row is anonymized before it is keyed, so the
    same call from a raw copy and from an s3 copy still dedupes. returns (rows sorted by ts, stats)"""
    seen, stats = {}, dict(read=0, bad=0, assigned=0, unassigned=0, per_source={})
    for label, lines in sources:
        n = 0
        for line in lines:
            line = line.strip()
            if not line: continue
            try: r = json.loads(line)
            except ValueError: stats["bad"] += 1; continue
            if not isinstance(r, dict): stats["bad"] += 1; continue
            n += 1; stats["read"] += 1
            if ids is not None: r = ids.row(r)
            k = row_key(r); old = seen.get(k)
            # keep the copy that already carries a run id; otherwise the first one seen
            if old is None or (not old.get("run") and r.get("run")): seen[k] = r
        stats["per_source"][label] = n
    for r in seen.values():
        if not r.get("run"):
            run = assign_run(r, windows)
            if run: r["run"] = run; stats["assigned"] += 1
            else: stats["unassigned"] += 1
    rows = sorted(seen.values(), key=lambda r: (r.get("ts") or "", row_key(r)))
    stats["unique"] = len(rows)
    return rows, stats


def local_copies(extra=()):
    paths = [ROOT / "trace/ember_calls.jsonl"]
    try:
        wt = subprocess.run(["git", "-C", str(ROOT), "worktree", "list", "--porcelain"], capture_output=True, text=True, timeout=30).stdout
        paths += [Path(l[9:]) / "trace/ember_calls.jsonl" for l in wt.splitlines() if l.startswith("worktree ")]
    except (OSError, subprocess.SubprocessError): pass
    paths += [Path(p) for p in extra]
    seen, out = set(), []
    for p in paths:
        if p.exists() and p.resolve() not in seen: seen.add(p.resolve()); out.append(p)
    return out


def _aws(profile, region, *args, **kw):
    return subprocess.run(["aws", "--profile", profile, "--region", region, *args], capture_output=True, text=True, timeout=300, **kw)


def s3_copies(bucket, profile, region):
    """yields (label, lines) for every run-*/**/trace/ember_calls.jsonl in the bucket. a failed aws call raises: the ledger
    is not complete without s3, so a partial merge must be asked for with --no-s3"""
    if not (bucket and profile and region): raise SystemExit("s3 needs --bucket, --profile and --region (or TRACE_S3_BUCKET, TRACE_AWS_PROFILE, TRACE_AWS_REGION); --no-s3 skips s3")
    ls = _aws(profile, region, "s3api", "list-objects-v2", "--bucket", bucket, "--prefix", "run-", "--query", "Contents[?ends_with(Key, 'trace/ember_calls.jsonl')].Key", "--output", "json")
    if ls.returncode: raise RuntimeError("s3 list failed: " + ls.stderr.strip()[:300])
    for key in json.loads(ls.stdout or "null") or []:
        cp = _aws(profile, region, "s3", "cp", f"s3://{bucket}/{key}", "-")
        if cp.returncode: raise RuntimeError(f"s3 get {key} failed: " + cp.stderr.strip()[:300])
        yield "s3:" + key, cp.stdout.splitlines()


def write_canonical(rows, out):
    """redacts every line, then refuses to write a ledger that still holds a camera-roll name (nothing is written then)"""
    lines = [redact(json.dumps(r)) for r in rows]
    bad = sorted({m for l in lines for m in leaks(l)})
    if bad: raise ValueError(f"camera-roll names left in the ledger ({len(bad)} patterns, e.g. {bad[:3]}): rebuild with PHOTO_ID_MAP set")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with open(tmp, "w") as f:
        for l in lines: f.write(l + "\n")
    tmp.replace(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-s3", action="store_true"); ap.add_argument("--out", default=str(OUT)); ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--windows", default=str(ROOT / "docs/run-windows.md"))
    ap.add_argument("--bucket", default=os.environ.get("TRACE_S3_BUCKET")); ap.add_argument("--profile", default=os.environ.get("TRACE_AWS_PROFILE"))
    ap.add_argument("--region", default=os.environ.get("TRACE_AWS_REGION")); ap.add_argument("--photo-id-map", default=os.environ.get("PHOTO_ID_MAP"))
    a = ap.parse_args(argv)
    ids = PhotoIds.load(a.photo_id_map)
    sources = [(str(p), open(p).read().splitlines()) for p in local_copies(a.extra)]
    if not a.no_s3: sources += list(s3_copies(a.bucket, a.profile, a.region))
    rows, st = merge(sources, load_windows(a.windows), ids)
    write_canonical(rows, Path(a.out))
    if ids.dirty:
        ids.save(a.photo_id_map)
        print(f"WARNING: {len(ids.photos)} photos in the map, new ones were added: upload {a.photo_id_map} to the private prefix again", file=sys.stderr)
    for label, n in st["per_source"].items(): print(f"{n:6} {label}")
    print(f"read {st['read']}, bad {st['bad']}, unique {st['unique']}, run id assigned {st['assigned']}, still without run {st['unassigned']} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Sum token usage and cost per model from a Muse session (root plus subagents) and the pipeline's own API logs.
usage: python3 usage.py [session-id-or-dir] [api_usage_dir]
defaults: the newest session, runs/api_usage. Prices are USD per 1M tokens, Standard mode, from
https://dev.meta.ai/docs/pricing-rate-limits (read 2026-11-26). Check that page before you trust a total."""
import collections, glob, json, os, sys
from pathlib import Path

P = {"muse-wonder-1.0": (0.20, 4.00, 20.00), "muse-ember-1.0": (0.004, 0.10, 0.50)}   # cached, input, output


def cost(m, inp, cached, out):
    c, i, o = P[m]
    return ((inp - cached) * i + cached * c + out * o) / 1e6


def sessions_dir():
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "muse" / "sessions"


def find_session(arg):
    """a session directory, or the id of one, or (no argument) the newest session"""
    if arg and Path(arg).is_dir():
        return Path(arg)
    dirs = [p for p in sessions_dir().glob("*/*/*/*") if (p / "session.jsonl").is_file() and (not arg or p.name == arg)]
    if not dirs:
        raise SystemExit(f"no muse session found under {sessions_dir()}" + (f" with id {arg}" if arg else ""))
    return max(dirs, key=lambda p: (p / "session.jsonl").stat().st_mtime)


def session_usage(sd):
    """{(root|subagent, model): Counter} from every model_completed event of the session and its subagents"""
    agg = collections.defaultdict(collections.Counter)
    root_file = sd / "session.jsonl"
    for f in [root_file] + sorted(sd.glob("subagent/*/session.jsonl")):
        who = "root" if f == root_file else "subagent"
        for line in open(f):
            if not line.strip():
                continue
            r = json.loads(line)
            e = (r.get("envelope") or r).get("payload", {}).get("event", {})
            if e.get("kind") != "model_completed":
                continue
            u, m = e["usage"], e["model"]
            a = agg[(who, m)]
            a["calls"] += 1; a["input"] += u["input_tokens"]; a["cached"] += u["cached_tokens"]
            a["output"] += u["output_tokens"]; a["reasoning"] += u.get("reasoning_tokens", 0)
            a["usd_x1e9"] += int(cost(m, u["input_tokens"], u["cached_tokens"], u["output_tokens"]) * 1e9)
    return agg


def api_usage(api_dir):
    c = collections.Counter()
    for f in glob.glob(str(api_dir) + "/*.jsonl"):
        for line in open(f):
            if not line.strip():
                continue
            u = json.loads(line)
            if u.get("status") != 200:
                c["failed_attempts"] += 1
                continue
            c["calls"] += 1; c["input"] += u["prompt_tokens"]; c["cached"] += u.get("cached_tokens") or 0
            c["output"] += u["completion_tokens"]; c["reasoning"] += u.get("reasoning_tokens") or 0
    return c


def report(sd, api_dir):
    """(lines, total usd)"""
    lines, total = [], 0.0
    for (who, m), c in sorted(session_usage(sd).items()):
        usd = c["usd_x1e9"] / 1e9
        total += usd
        lines.append(f"{who:9s} {m:16s} calls={c['calls']} input={c['input']} cached={c['cached']} output={c['output']} reasoning={c['reasoning']} usd={usd:.4f}")
    c = api_usage(api_dir)
    usd = cost("muse-ember-1.0", c["input"], c["cached"], c["output"])
    total += usd
    lines.append(f"pipeline-api muse-ember-1.0 calls={c['calls']} failed_attempts={c['failed_attempts']} input={c['input']} cached={c['cached']} output={c['output']} reasoning={c['reasoning']} usd={usd:.4f}")
    lines.append(f"          same pipeline tokens priced as muse-wonder-1.0: usd={cost('muse-wonder-1.0', c['input'], c['cached'], c['output']):.4f}")
    lines.append(f"TOTAL usd={total:.4f}")
    return lines, total


def main(argv):
    sd = find_session(argv[0] if argv else None)
    lines, _ = report(sd, argv[1] if len(argv) > 1 else "runs/api_usage")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

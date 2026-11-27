"""summarize the Ember trace. two modes:
  python3 scripts/trace_report.py [run-id]   per stage: calls, failed attempts, images, input (and cached) / output / reasoning
                                             tokens, retries and cost, from trace/ember_calls.jsonl (the live file)
  python3 scripts/trace_report.py --md       rewrite the generated block of docs/TRACE.md from the canonical ledger
                                             trace/canonical/ember_calls.jsonl (build it first with scripts/trace_merge.py)
cost is recomputed from usage at the Standard-mode rates in common.PRICE ($0.10 input, $0.004 cached input, $0.50 output per
1M tokens), so every row is priced the same way whether or not it logged cost_usd"""
import json, re, sys, collections as C
from datetime import date, timedelta
from common import ROOT, PRICE, PRICING_URL, PRICING_READ, cost

CAP = 10.00
WINDOW = (date(2026, 11, 23), date(2026, 12, 2))
# 4 sample + 93 full-pass triage requests ran before trace logging; the 30 retries were HTTP 429 and carry no usage
PRETRACE_OK, PRETRACE_FAILED = 97, 30
BEGIN, END = "<!-- trace-report:begin -->", "<!-- trace-report:end -->"
CALL_TYPES = {
    "02_triage": "triage (Buddy or not, usable, solo)", "03b_score": "crop scoring", "05_caption": "captioning",
    "05b_dataset_v4": "text-in-image scan", "06_score_checkpoints": "checkpoint scoring", "07_render_scenes": "scene render scoring",
    "08_reg_set": "regularization set check", "word_test": "word test", "09_restyle": "restyle judging",
    "client_probe": "probe (client and effort-level check)", "effort_probe": "probe (effort-level check)",
    "-c": "probe (one-line 'Reply with the word ok.' connectivity check)",
}
EFFORTS = {"minimal", "low", "medium", "high", "max"}
# the Muse Code run (muse-code-run/, example-run/RUN.md in the Muse Code PR) is not in the ledger: Muse Wonder and the Muse Ember
# workers ran inside `muse exec`, so it is traced by token usage only (muse-code-run/usage.py over the exported session logs plus
# the pipeline's own API logs). (model call count, usd) per part, from that usage report
MUSE_CODE_RUN = {"Muse Wonder (planner)": (5, 0.5867), "Muse Ember worker subagents": (47, 0.0543), "Muse Ember pipeline API calls": (227, 0.1865)}
# the first attempt at the Muse Code run: three dry runs and the full run the spend watcher stopped. (model calls, usd) per session, from
# muse-code-run/usage.py over each session directory (Muse Wonder planner plus Muse Ember subagents; the aborted run made only 6 Wonder calls)
FIRST_ATTEMPT = {"dry run 1": (8, 0.4532), "dry run 2": (8, 0.3314), "dry run 3": (8, 0.1844), "full run stopped by the spend watcher": (6, 0.5250)}
CLEAN_ROOM = (15, 0.1064)   # fresh-HOME test of the recipe: Wonder 4 calls 0.0956, Ember children 4 calls 0.0060, pipeline 7 calls 0.0048
# the demo video live run, priced by muse-code-run/usage.py: root 0.2897, children 0.0128, pipeline 0.0053. not in the ledger (its last row is 2026-11-26)
DEMO_LIVE_RUN = 0.3078
MUSE_CODE_EMBER = ("Muse Ember worker subagents", "Muse Ember pipeline API calls")


def parent_run(run):
    """run-6-preflight and run-7-probe count toward run-6 and run-7"""
    for suf in ("-preflight", "-probe"):
        if run and run.endswith(suf): return run[: -len(suf)]
    return run or "unassigned"


def effort(r):
    p = r.get("params")
    if not p: return "minimal (default, not logged)"
    e = p.get("reasoning_effort", "unrecorded")
    return e if e in EFFORTS or e == "unrecorded" else f"{e} (invalid value sent on purpose by client_probe, HTTP 400, no usage)"


def tally(rows, keyfn):
    agg = C.defaultdict(C.Counter)
    for r in rows:
        a = agg[keyfn(r)]; u = r.get("usage")
        if r.get("error") or not u: a["failed"] += 1; continue
        a["calls"] += 1; a["images"] += r.get("images", 0)
        a["in"] += u.get("prompt_tokens", 0); a["out"] += u.get("completion_tokens", 0)
        a["cached"] += (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
        a["reasoning"] += (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0
        a["retries"] += r.get("retries", 0); a["usd_e6"] += round(1e6 * cost(u))
    return agg


def total(agg): return sum(agg.values(), C.Counter())


def usd(a): return a["usd_e6"] / 1e6


def n(x): return f"{x:,}"


def table(head, rows):
    w = [max(len(str(c)) for c in col) for col in zip(head, *rows)]
    fmt = lambda r: "| " + " | ".join(str(c).ljust(w[i]) for i, c in enumerate(r)) + " |"
    return "\n".join([fmt(head), "| " + " | ".join("-" * x for x in w) + " |"] + [fmt(r) for r in rows])


def run_key(run):
    """sort order of the run table: the dated first run, then run-N by number, then anything else (such as 'unassigned') last"""
    if run == "run-2026-11-25": return (0, 0, run)
    m = re.match(r"run-(\d+)$", run or "")
    return (1, int(m.group(1)), run) if m else (2, 0, run or "")


def pretrace_estimate(rows):
    """the 97 successful pre-trace triage requests priced at run-2's mean triage call (run-2 re-ran the same photos)"""
    a = tally([r for r in rows if r.get("run") == "run-2" and r.get("stage") == "02_triage"], lambda r: 0)[0]
    return usd(a) / a["calls"] * PRETRACE_OK if a["calls"] else 0.0


def usd3(x): return f"{x + 1e-9:.3f}"   # round half up: 0.1865 prints 0.187, not 0.186


def muse_code_section(ledger_usd):
    run_usd = sum(u for _, u in MUSE_CODE_RUN.values())
    body = [[k, c, usd3(u)] for k, (c, u) in MUSE_CODE_RUN.items()] + [["Muse Code run total", sum(c for c, _ in MUSE_CODE_RUN.values()), usd3(run_usd)]]
    first_usd = sum(u for _, u in FIRST_ATTEMPT.values())
    first = [[k, c, usd3(u)] for k, (c, u) in FIRST_ATTEMPT.items()] + [["First attempt total", sum(c for c, _ in FIRST_ATTEMPT.values()), usd3(first_usd)]]
    whole = ledger_usd + first_usd + run_usd + CLEAN_ROOM[1] + DEMO_LIVE_RUN
    return ["## Muse Code run", "",
            "The Muse Code run judged 1,752 restyle pictures with Muse Wonder as planner and 16 Muse Ember workers (`muse-code-run/`). "
            "It is traced by token usage only: the calls ran inside `muse exec`, so there is no prompt and reply ledger for them, and they are not in the totals above. "
            "Each part is priced from its token counts at the Standard mode rates (Muse Wonder $0.20 cached input, $4.00 input, $20.00 output per 1M tokens; "
            f"Muse Ember as above; {PRICING_URL}, read {PRICING_READ}).", "",
            table(["part", "model calls", "cost usd"], body), "",
            "The first attempt (three dry runs, then a full run that the spend watcher stopped after 6 Muse Wonder calls) is traced the same way and is not in the run total above:", "",
            table(["session", "model calls", "cost usd"], first), "",
            f"The clean-room test of the recipe (a fresh home directory, 24 pictures, {CLEAN_ROOM[0]} model calls) cost ${usd3(CLEAN_ROOM[1])}.", "",
            "## whole entry", "",
            table(["part", "cost usd"], [["ledger (Muse Ember, every run above)", usd3(ledger_usd)], ["Muse Code first attempt", usd3(first_usd)], ["Muse Code run", usd3(run_usd)],
                                         ["clean-room test", usd3(CLEAN_ROOM[1])], ["demo video live run", usd3(DEMO_LIVE_RUN)], ["combined total", usd3(whole)]]), "",
            f"The combined total is ${usd3(whole)}, {whole / CAP * 100:.1f}% of the $10 cap. The Model API dashboard is the bill.", ""]


def render(rows):
    runs = tally(rows, lambda r: parent_run(r.get("run")))
    t = total(runs)
    head = ["run", "calls", "failed", "input tokens", "cached tokens", "output tokens", "reasoning tokens", "cost usd"]
    body = [[k, n(a["calls"]), n(a["failed"]), n(a["in"]), n(a["cached"]), n(a["out"]), n(a["reasoning"]), f"{usd(a):.3f}"]
            for k, a in sorted(runs.items(), key=lambda kv: run_key(kv[0]))]
    body.append(["total", n(t["calls"]), n(t["failed"]), n(t["in"]), n(t["cached"]), n(t["out"]), n(t["reasoning"]), f"{usd(t):.3f}"])
    days = tally(rows, lambda r: (r.get("ts") or "")[:10])
    d, cum, drows = WINDOW[0], 0.0, []
    while d <= WINDOW[1]:
        a = days.get(d.isoformat(), C.Counter()); cum += usd(a)
        drows.append([d.isoformat(), n(a["calls"]), f"{usd(a):.3f}", f"{cum:.3f}", f"{cum / CAP * 100:.1f}%"]); d += timedelta(days=1)
    outside = sum(usd(a) for k, a in days.items() if not (WINDOW[0].isoformat() <= k <= WINDOW[1].isoformat()))
    types = tally(rows, lambda r: CALL_TYPES.get(r.get("stage"), r.get("stage")))
    trow = [[k, n(a["calls"]), n(a["in"]), n(a["out"]), f"{usd(a):.3f}"] for k, a in sorted(types.items(), key=lambda kv: -usd(kv[1]))]
    cfg = tally(rows, lambda r: (r.get("model", "?"), effort(r)))
    crow = [[m, e, n(a["calls"]), n(a["failed"]), f"{usd(a):.3f}"] for (m, e), a in sorted(cfg.items())]
    est = pretrace_estimate(rows)
    ts = sorted(r["ts"] for r in rows if r.get("ts"))
    pct = usd(t) / CAP * 100
    bar = "#" * round(pct / 2) + "." * (50 - round(pct / 2))
    return "\n".join([
        BEGIN, "",
        f"generated by `python3 scripts/trace_report.py --md` from `trace/canonical/ember_calls.jsonl` ({n(len(rows))} unique rows, {ts[0]} to {ts[-1]}). "
        f"run 7 was still adding rows when this was built, so rebuild before quoting a total (`python3 scripts/trace_merge.py && python3 scripts/trace_report.py --md`)", "",
        f"cost is recomputed from each call's usage at ${PRICE['in']:.2f} per 1M input tokens, ${PRICE['cached']:.3f} per 1M cached input tokens ({PRICING_URL}, "
        f"read {PRICING_READ}) and ${PRICE['out']:.2f} per 1M output tokens. output tokens include reasoning tokens. failed attempts (HTTP 429 and other errors) carry no usage and are not priced", "",
        "## totals per run", "", table(head, body), "",
        "`run-6` includes its preflight call and `run-7` includes its probe calls. rows with no run id in the source copies were assigned from the windows in `docs/run-windows.md`", "",
        "## spend per day", "", table(["day (UTC)", "calls", "cost usd", "cumulative usd", "of the $10 cap"], drows), "",
        *([f"spend outside {WINDOW[0]} to {WINDOW[1]}: ${outside:.3f}", ""] if outside else []),
        "## cumulative spend against the cap", "",
        f"```text\n[{bar}] ${usd(t):.2f} of ${CAP:.2f} ({pct:.1f}%), ${CAP - usd(t):.2f} left\n```", "",
        "## call types", "", table(["call type", "calls", "input tokens", "output tokens", "cost usd"], trow), "",
        "## model ids and effort levels", "", table(["model id", "reasoning effort", "calls", "failed", "cost usd"], crow), "",
        *muse_code_section(usd(t)),
        "## calls before tracing existed", "",
        f"{PRETRACE_OK + PRETRACE_FAILED} run 1 triage requests ({PRETRACE_OK} answered, {PRETRACE_FAILED} HTTP 429 retries) ran before trace logging and are in no trace file "
        f"(an earlier count was 133 and an older version of this file said 127; both include the 429 retries). run 2 re-ran triage on every photo with full tracing, and the run 2 dataset and LoRAs come only from traced calls. "
        f"the {PRETRACE_OK} answered requests priced at run 2's mean triage call come to about ${est:.2f}, which is {est / CAP * 100:.1f}% of the cap and is not in the totals above. "
        "the Model API dashboard is the bill", "",
        END])


def live_report(run):
    rows = [json.loads(l) for l in open(ROOT / "trace/ember_calls.jsonl")]
    agg = tally([r for r in rows if run is None or r.get("run") == run], lambda r: r["stage"])
    print(f"{'stage':22} {'calls':>5} {'fail':>5} {'images':>6} {'in':>9} {'cached':>8} {'out':>8} {'reason':>8} {'retry':>5} {'usd':>8}")
    line = lambda s, a: print(f"{s:22} {a['calls']:5} {a['failed']:5} {a['images']:6} {a['in']:9} {a['cached']:8} {a['out']:8} "
                              f"{a['reasoning']:8} {a['retries']:5} {usd(a):8.4f}")
    for s, a in agg.items(): line(s, a)
    line("total", total(agg))


def write_md(rows, path=ROOT / "docs/TRACE.md"):
    s = path.read_text(); block = render(rows)
    if BEGIN in s and END in s:
        s = s[: s.index(BEGIN)] + block + s[s.index(END) + len(END):]
    else:
        s = s.rstrip("\n") + "\n\n" + block + "\n"
    path.write_text(s)


if __name__ == "__main__":
    if "--md" in sys.argv:
        rows = [json.loads(l) for l in open(ROOT / "trace/canonical/ember_calls.jsonl")]
        write_md(rows); print("wrote", ROOT / "docs/TRACE.md")
    else:
        live_report(sys.argv[1] if len(sys.argv) > 1 else None)

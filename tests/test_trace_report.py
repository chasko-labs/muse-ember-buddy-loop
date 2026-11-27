"""trace_report: totals per run, cached pricing, the day table and the cap line"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
pytest.importorskip("common")
tr = pytest.importorskip("trace_report")


def call(run, ts, inp, out, cached=0, stage="09_restyle", **kw):
    u = {"prompt_tokens": inp, "completion_tokens": out, "prompt_tokens_details": {"cached_tokens": cached}, "completion_tokens_details": {"reasoning_tokens": out // 2}}
    return dict(run=run, ts=ts, stage=stage, model="muse-ember-1.0", usage=u, images=1, retries=0, params={"reasoning_effort": "high"}, **kw)


ROWS = [call("run-7", "2026-11-26T01:00:00Z", 1_000_000, 1_000_000, cached=500_000),
        call("run-7-probe", "2026-11-26T02:00:00Z", 100, 100),
        dict(run="run-7", ts="2026-11-26T03:00:00Z", stage="09_restyle", model="muse-ember-1.0", usage=None, error="HTTP 429", retries=1)]


def test_cost_prices_cached_input_at_the_cached_rate():
    a = tr.total(tr.tally(ROWS, lambda r: 0))
    assert tr.usd(a) == pytest.approx(0.05 * 1 + 0.5 * 0.004 + 0.5 + 0.00001 + 0.00005, abs=1e-5)


def test_probe_rolls_into_its_run_and_failures_are_counted_not_priced():
    runs = tr.tally(ROWS, lambda r: tr.parent_run(r["run"]))
    assert list(runs) == ["run-7"] and runs["run-7"]["calls"] == 2 and runs["run-7"]["failed"] == 1


def test_render_has_every_day_of_the_window_and_the_cap_line():
    md = tr.render(ROWS)
    assert "| 2026-11-23" in md and "| 2026-12-02" in md
    assert "of $10.00" in md and md.startswith(tr.BEGIN) and md.endswith(tr.END)
    assert "high" in md


def test_write_md_replaces_only_the_generated_block(tmp_path):
    p = tmp_path / "TRACE.md"
    p.write_text("head\n" + tr.BEGIN + "\nSTALEMARK\n" + tr.END + "\ntail\n")
    tr.write_md(ROWS, p)
    s = p.read_text()
    assert s.startswith("head\n") and s.endswith("\ntail\n") and "STALEMARK" not in s


# --- run ordering, probe labels, the Muse Code section, the price pin ---
common = pytest.importorskip("common")


def test_run_key_does_not_fail_on_an_unassigned_run_and_sorts_it_last():
    runs = ["unassigned", "run-7", "run-10", "run-2026-11-25", "run-2", "weird", None]
    order = sorted([r for r in runs if r], key=tr.run_key)
    assert order == ["run-2026-11-25", "run-2", "run-7", "run-10", "unassigned", "weird"]
    assert tr.run_key(None)[0] == 2


def test_render_survives_a_row_with_no_run_and_lists_it_as_unassigned():
    rows = ROWS + [call(None, "2026-11-26T04:00:00Z", 10, 10)]
    md = tr.render(rows)
    assert "| unassigned" in md and md.index("| run-7") < md.index("| unassigned")


def test_invalid_effort_is_labelled_not_listed_as_a_real_setting():
    bad = dict(call("run-7-probe", "2026-11-26T02:00:00Z", 1, 1, stage="client_probe"), params={"reasoning_effort": "bogus"})
    assert "invalid value" in tr.effort(bad) and tr.effort(call("r", "t", 1, 1)) == "high"
    assert tr.effort({"params": None}) == "minimal (default, not logged)"
    md = tr.render(ROWS + [bad])
    assert "bogus (invalid value" in md and "probe (client and effort-level check)" in md


def test_probe_stage_names_are_labelled():
    for stage in ("-c", "client_probe", "effort_probe"):
        assert tr.CALL_TYPES[stage].startswith("probe")


def test_price_is_pinned_to_the_standard_mode_table():
    assert common.PRICE == {"in": 0.10, "cached": 0.004, "out": 0.50}
    assert common.PRICING_URL == "https://dev.meta.ai/docs/pricing-rate-limits" and common.PRICING_READ == "2026-11-26"
    assert tr.CAP == 10.00
    # one million input tokens of each kind costs exactly the table rate
    assert common.cost({"prompt_tokens": 1_000_000, "completion_tokens": 0}) == pytest.approx(0.10)
    assert common.cost({"prompt_tokens": 1_000_000, "completion_tokens": 0, "prompt_tokens_details": {"cached_tokens": 1_000_000}}) == pytest.approx(0.004)
    assert common.cost({"prompt_tokens": 0, "completion_tokens": 1_000_000}) == pytest.approx(0.50)
    assert tr.PRICING_URL in tr.render(ROWS) and tr.PRICING_READ in tr.render(ROWS)


def test_muse_code_section_numbers_and_combined_total():
    sec = "\n".join(tr.muse_code_section(2.246))
    for want in ("| Muse Wonder (planner)", "0.587", "0.054", "0.187", "0.828", "0.106", "0.308", "demo video live run", "4.982", "1.494", "0.453", "0.525", "First attempt total", "traced by token usage only"):
        assert want in sec, want
    assert sum(u for _, u in tr.MUSE_CODE_RUN.values()) == pytest.approx(0.8275, abs=1e-4)
    assert tr.usd3(0.1865) == "0.187"
    assert sum(u for _, u in tr.FIRST_ATTEMPT.values()) == pytest.approx(1.4940, abs=1e-4) and len(tr.FIRST_ATTEMPT) == 4


def test_the_muse_code_section_is_in_the_generated_block_after_the_run_table():
    md = tr.render(ROWS)
    assert md.index("## totals per run") < md.index("## Muse Code run") < md.index("## whole entry") < md.index("## calls before tracing existed")


def test_pretrace_estimate_is_zero_without_run_2_triage_rows_and_priced_with_them():
    assert tr.pretrace_estimate(ROWS) == 0.0
    rows = [call("run-2", "2026-11-25T04:00:00Z", 1000, 100, stage="02_triage")] * 2
    assert tr.pretrace_estimate(rows) == pytest.approx(tr.usd(tr.tally(rows, lambda r: 0)[0]) / 2 * tr.PRETRACE_OK)


def test_live_report_prints_one_line_per_stage_and_a_total(tmp_path, monkeypatch, capsys):
    (tmp_path / "trace").mkdir()
    rows = [call("run-7", "2026-11-26T01:00:00Z", 1000, 100, stage="09_restyle"), call("run-6", "2026-11-26T01:00:00Z", 10, 10, stage="02_triage")]
    (tmp_path / "trace/ember_calls.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    monkeypatch.setattr(tr, "ROOT", tmp_path)
    tr.live_report("run-7")
    out = capsys.readouterr().out
    assert "09_restyle" in out and "02_triage" not in out and out.strip().splitlines()[-1].startswith("total")


def test_table_pads_every_column():
    t = tr.table(["a", "bb"], [["xxx", "1"]])
    assert t.splitlines()[0] == "| a   | bb |" and t.splitlines()[1] == "| --- | -- |"

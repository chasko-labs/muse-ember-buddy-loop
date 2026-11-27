"""usage.py prices a fixture session (root plus subagents) and the pipeline's api logs"""
import json

import pytest

import usage


def event(model, inp, cached, out, reasoning=0, wrapped=True):
    e = {"kind": "model_completed", "model": model, "usage": {"input_tokens": inp, "cached_tokens": cached, "output_tokens": out, "reasoning_tokens": reasoning}}
    rec = {"payload": {"event": e}}
    return json.dumps({"envelope": rec} if wrapped else rec)


@pytest.fixture
def session(tmp_path):
    sd = tmp_path / "sessions/2026/11/26/abc123"
    (sd / "subagent/w1").mkdir(parents=True); (sd / "subagent/w2").mkdir()
    (sd / "session.jsonl").write_text("\n".join([event("muse-wonder-1.0", 1_000_000, 500_000, 100_000, 5), json.dumps({"payload": {"event": {"kind": "other"}}}), "", event("muse-wonder-1.0", 1000, 0, 0, wrapped=False)]) + "\n")
    (sd / "subagent/w1/session.jsonl").write_text(event("muse-ember-1.0", 2_000_000, 1_000_000, 1_000_000) + "\n")
    (sd / "subagent/w2/session.jsonl").write_text(event("muse-ember-1.0", 1_000_000, 0, 0) + "\n")
    api = tmp_path / "api"; api.mkdir()
    (api / "shard-00.jsonl").write_text("\n".join([json.dumps({"status": 200, "prompt_tokens": 1_000_000, "cached_tokens": 500_000, "completion_tokens": 200_000, "reasoning_tokens": 7}),
                                                   json.dumps({"status": 429}), json.dumps({"status": 200, "prompt_tokens": 10, "completion_tokens": 1}), ""]))
    return sd, api


def test_cost_per_model_at_the_standard_rates():
    assert usage.cost("muse-wonder-1.0", 1_000_000, 0, 0) == pytest.approx(4.00)
    assert usage.cost("muse-wonder-1.0", 1_000_000, 1_000_000, 0) == pytest.approx(0.20)
    assert usage.cost("muse-wonder-1.0", 0, 0, 1_000_000) == pytest.approx(20.00)
    assert usage.cost("muse-ember-1.0", 1_000_000, 0, 0) == pytest.approx(0.10)
    assert usage.cost("muse-ember-1.0", 1_000_000, 1_000_000, 0) == pytest.approx(0.004)
    assert usage.cost("muse-ember-1.0", 0, 0, 1_000_000) == pytest.approx(0.50)


def test_session_usage_counts_root_and_subagents_separately(session):
    sd, _ = session
    agg = usage.session_usage(sd)
    assert set(agg) == {("root", "muse-wonder-1.0"), ("subagent", "muse-ember-1.0")}
    root = agg[("root", "muse-wonder-1.0")]
    assert root["calls"] == 2 and root["input"] == 1_001_000 and root["cached"] == 500_000 and root["reasoning"] == 5
    assert agg[("subagent", "muse-ember-1.0")]["calls"] == 2


def test_report_total_on_the_fixture(session):
    sd, api = session
    lines, total = usage.report(sd, api)
    wonder = (500_000 * 4.00 + 500_000 * 0.20 + 100_000 * 20.00) / 1e6 + 1000 * 4.00 / 1e6
    ember_children = (1_000_000 * 0.10 + 1_000_000 * 0.004 + 1_000_000 * 0.50) / 1e6 + 1_000_000 * 0.10 / 1e6
    pipeline_api = ((1_000_010 - 500_000) * 0.10 + 500_000 * 0.004 + 200_001 * 0.50) / 1e6
    assert total == pytest.approx(wonder + ember_children + pipeline_api, abs=1e-6)
    text = "\n".join(lines)
    assert "pipeline-api muse-ember-1.0 calls=2 failed_attempts=1" in text and lines[-1] == f"TOTAL usd={total:.4f}"
    assert "same pipeline tokens priced as muse-wonder-1.0" in text


def test_find_session_by_id_by_directory_and_newest(session, monkeypatch, tmp_path):
    sd, _ = session
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    target = tmp_path / "data/muse/sessions/2026/11/26/zzz"
    target.mkdir(parents=True); (target / "session.jsonl").write_text("")
    other = tmp_path / "data/muse/sessions/2026/11/26/yyy"
    other.mkdir(); (other / "session.jsonl").write_text("")
    import os
    os.utime(target / "session.jsonl", (1, 1)); os.utime(other / "session.jsonl", (2, 2))
    assert usage.find_session(str(sd)) == sd
    assert usage.find_session("zzz") == target, "a session id picks that session even when another is newer"
    assert usage.find_session(None) == other
    with pytest.raises(SystemExit):
        usage.find_session("nope")


def test_main_prints_the_report(session, capsys):
    sd, api = session
    assert usage.main([str(sd), str(api)]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("TOTAL usd=")

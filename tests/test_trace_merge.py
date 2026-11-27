"""trace_merge: dedupe across copies, run id assignment from the run-windows table, and redaction of the written ledger"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
common = pytest.importorskip("common")
tm = pytest.importorskip("trace_merge")

WINDOWS = [("run-2", "2026-11-25T03:00:00Z", "2026-11-25T11:30:00Z"), ("run-3", "2026-11-25T11:30:00Z", "open")]


def row(**kw):
    base = dict(ts="2026-11-25T04:00:00Z", stage="02_triage", model="muse-ember-1.0", prompt="p", retries=0, secs=1.0)
    base.update(kw)
    return base


def lines(*rows):
    return [json.dumps(r) for r in rows]


def test_same_request_id_in_two_copies_is_one_row():
    a, b = row(id="req-1"), row(id="req-1", secs=9.9)
    rows, st = tm.merge([("wt", lines(a)), ("s3", lines(b))], WINDOWS)
    assert len(rows) == 1 and st["read"] == 2


def test_rows_without_id_dedupe_on_ts_model_and_prompt_hash():
    a = row()
    rows, _ = tm.merge([("wt", lines(a)), ("s3", lines(dict(a)))], WINDOWS)
    assert len(rows) == 1


def test_distinct_calls_with_the_same_prompt_text_stay_apart():
    a, b = row(labels=["PHOTO 1"], files=["a.jpg"]), row(labels=["PHOTO 1"], files=["b.jpg"])
    c = row(model="other-model")
    rows, _ = tm.merge([("wt", lines(a, b, c))], WINDOWS)
    assert len(rows) == 3


def test_copy_that_carries_a_run_id_wins_over_one_without():
    a = row(id="req-2"); b = row(id="req-2", run="run-2")
    rows, _ = tm.merge([("old", lines(a)), ("new", lines(b))], WINDOWS)
    assert rows[0]["run"] == "run-2"


def test_bad_lines_are_counted_not_fatal():
    rows, st = tm.merge([("wt", ["not json", "", "[1]", json.dumps(row())])], WINDOWS)
    assert len(rows) == 1 and st["bad"] == 2


def test_run_id_assigned_from_window_and_existing_run_kept():
    early, late, kept = row(ts="2026-11-25T03:00:00Z"), row(ts="2026-11-26T09:00:00Z", prompt="q"), row(ts="2026-11-25T04:00:00Z", prompt="r", run="run-6-probe")
    rows, st = tm.merge([("wt", lines(early, late, kept))], WINDOWS)
    by = {r["prompt"]: r["run"] for r in rows}
    assert by == {"p": "run-2", "q": "run-3", "r": "run-6-probe"}
    assert st["assigned"] == 2 and st["unassigned"] == 0


def test_window_end_is_exclusive_and_a_row_before_all_windows_stays_unassigned():
    assert tm.assign_run(row(ts="2026-11-25T11:30:00Z"), WINDOWS) == "run-3"
    assert tm.assign_run(row(ts="2026-11-25T02:59:59Z"), WINDOWS) is None
    assert tm.assign_run({"stage": "x"}, WINDOWS) is None


def test_windows_parse_from_the_run_windows_table(tmp_path):
    s = tmp_path / "run-windows.md"
    s.write_text("| run | start | end |\n| --- | --- | --- |\n| run-2 | 2026-11-25T03:00:00Z | 2026-11-25T11:30:00Z |\n| run-7 | 2026-11-25T23:00:00Z | open |\n")
    assert tm.load_windows(s) == [("run-2", "2026-11-25T03:00:00Z", "2026-11-25T11:30:00Z"), ("run-7", "2026-11-25T23:00:00Z", "open")]


def test_written_ledger_is_redacted_and_keeps_prompt_and_reply(tmp_path, monkeypatch):
    key = "sk-EXAMPLE-not-a-key"
    monkeypatch.setattr(common, "API_KEY", key)
    r = row(prompt="keep this prompt", reply="keep this reply", error="Authorization: Bearer %s then Bearer <test-token>" % key)
    out = tmp_path / "canonical" / "ember_calls.jsonl"
    tm.write_canonical([r], out)
    text = out.read_text()
    assert key not in text and "abcdefghijklmnop12345" not in text and "[REDACTED]" in text
    back = json.loads(text)
    assert back["prompt"] == "keep this prompt" and back["reply"] == "keep this reply"


# --- photo ids, s3 parameters and the writer's refusal to publish a camera-roll name ---
pi = pytest.importorskip("photo_ids")
CAM = "IM" + "G_"


def test_rows_are_anonymized_before_keying_so_a_raw_and_an_anonymized_copy_dedupe():
    ids = pi.PhotoIds.assign_sorted([f"{CAM}0001"])
    raw = row(labels=["PHOTO 1"], files=[f"{CAM}0001.jpg"], prompt=f"see {CAM}0001")
    done = row(labels=["PHOTO 1"], files=["photo-0001.jpg"], prompt="see photo-0001")
    rows, _ = tm.merge([("wt", lines(raw)), ("s3", lines(done))], WINDOWS, ids)
    assert len(rows) == 1 and rows[0]["files"] == ["photo-0001.jpg"] and rows[0]["prompt"] == "see photo-0001"


def test_write_canonical_refuses_a_camera_roll_name_and_writes_nothing(tmp_path):
    out = tmp_path / "c" / "ember_calls.jsonl"
    with pytest.raises(ValueError):
        tm.write_canonical([row(reply=f"{CAM}0001.jpg is dark")], out)
    assert not out.exists() and not out.with_suffix(".tmp").exists()


def test_s3_needs_bucket_profile_and_region_and_has_no_default():
    for args in [(None, "p", "r"), ("b", None, "r"), ("b", "p", None), ("", "", "")]:
        with pytest.raises(SystemExit):
            list(tm.s3_copies(*args))
    src = Path(tm.__file__).read_text()
    assert "chasko" not in src and not re.search(r"(?<![\w-])\d{12}(?![\w-])", src)


class Done:
    def __init__(self, rc=0, out="", err=""): self.returncode, self.stdout, self.stderr = rc, out, err


def test_s3_copies_passes_profile_region_and_bucket_to_every_call(monkeypatch):
    seen = []

    def fake(cmd, **kw):
        seen.append(cmd)
        return Done(0, json.dumps(["run-9/trace/ember_calls.jsonl"])) if "list-objects-v2" in cmd else Done(0, json.dumps(row()) + "\n")
    monkeypatch.setattr(tm.subprocess, "run", fake)
    got = list(tm.s3_copies("bkt", "prof", "reg-1"))
    assert got[0][0] == "s3:run-9/trace/ember_calls.jsonl" and len(got[0][1]) == 1
    for cmd in seen:
        assert cmd[:5] == ["aws", "--profile", "prof", "--region", "reg-1"]
    assert any("bkt" in c for cmd in seen for c in cmd)


def test_s3_failure_raises_instead_of_returning_a_partial_ledger(monkeypatch):
    monkeypatch.setattr(tm.subprocess, "run", lambda cmd, **kw: Done(255, "", "denied"))
    with pytest.raises(RuntimeError):
        list(tm.s3_copies("b", "p", "r"))
    calls = iter([Done(0, json.dumps(["run-9/trace/ember_calls.jsonl"])), Done(1, "", "gone")])
    monkeypatch.setattr(tm.subprocess, "run", lambda cmd, **kw: next(calls))
    with pytest.raises(RuntimeError):
        list(tm.s3_copies("b", "p", "r"))


def test_main_end_to_end_without_s3(tmp_path, monkeypatch):
    ids = pi.PhotoIds.assign_sorted([f"{CAM}0001"])
    mp = tmp_path / "map.json"; ids.save(mp)
    src = tmp_path / "raw.jsonl"
    src.write_text("\n".join(lines(row(id="a", files=[f"{CAM}0001.jpg"], reply=f"{CAM}0001 ok"), row(id="b", ts="2026-11-26T01:00:00Z"))) + "\n")
    windows = tmp_path / "run-windows.md"; windows.write_text("| run-2 | 2026-11-25T03:00:00Z | open |\n")
    out = tmp_path / "out" / "ember_calls.jsonl"
    monkeypatch.setattr(tm, "local_copies", lambda extra=(): [src])
    assert tm.main(["--no-s3", "--photo-id-map", str(mp), "--out", str(out), "--windows", str(windows)]) == 0
    got = [json.loads(l) for l in out.read_text().splitlines()]
    assert [r["id"] for r in got] == ["a", "b"] and all(r["run"] == "run-2" for r in got)
    assert got[0]["files"] == ["photo-0001.jpg"] and CAM not in out.read_text()


def test_main_without_a_photo_id_map_stops(tmp_path, monkeypatch):
    monkeypatch.delenv("PHOTO_ID_MAP", raising=False)
    with pytest.raises(SystemExit):
        tm.main(["--no-s3", "--out", str(tmp_path / "o.jsonl")])


def test_a_new_photo_name_extends_the_map_and_is_reported(tmp_path, monkeypatch, capsys):
    mp = tmp_path / "map.json"; pi.PhotoIds.assign_sorted([f"{CAM}0001"]).save(mp)
    src = tmp_path / "raw.jsonl"; src.write_text(json.dumps(row(id="a", files=[f"{CAM}0002.jpg"])) + "\n")
    windows = tmp_path / "run-windows.md"; windows.write_text("")
    monkeypatch.setattr(tm, "local_copies", lambda extra=(): [src])
    tm.main(["--no-s3", "--photo-id-map", str(mp), "--out", str(tmp_path / "o.jsonl"), "--windows", str(windows)])
    assert "photo-0002" in mp.read_text() and "upload" in capsys.readouterr().err


def test_local_copies_lists_each_existing_file_once(tmp_path, monkeypatch):
    f = tmp_path / "a.jsonl"; f.write_text("{}\n")
    monkeypatch.setattr(tm.subprocess, "run", lambda *a, **k: Done(0, ""))
    got = tm.local_copies([f, f, tmp_path / "missing.jsonl"])
    assert got.count(f) == 1 and tmp_path / "missing.jsonl" not in got

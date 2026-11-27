"""audit.py on small fixture runs: a clean run passes, and each way a run can be wrong fails"""
import json
from pathlib import Path

import pytest

import audit
import pipeline

PIC = {"saddle": "pass", "m_mark": "pass", "white_legs": "pass", "ringed_tail": "pass", "eye_color": "pass", "blaze": "pass", "adult_build": "pass",
       "style": "illustration", "cats": 1, "extra_limbs": False, "lettering": False, "gear": "none"}


def make_run(tmp_path, shards=2, per=9, calls=None):
    """a finished fixture run: `shards` shards of `per` pictures, every picture judged, ceil(per/8) ok calls each unless `calls` says otherwise"""
    runs = tmp_path / "runs"
    (runs / "out").mkdir(parents=True); (runs / "api_usage").mkdir()
    manifest = {str(s): [f"d{s}/p{i:02d}.png" for i in range(per)] for s in range(shards)}
    (runs / "manifest.json").write_text(json.dumps(manifest))
    for s, ids in manifest.items():
        recs = []
        for i, iid in enumerate(ids):
            p = dict(PIC); p["style"] = "illustration" if i % 3 == 0 else "photo"
            recs.append(pipeline.to_record(iid, p))
        (runs / "out" / f"shard-{int(s):02d}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        n_ok = (-(-per // 8)) if calls is None else calls
        (runs / "api_usage" / f"shard-{int(s):02d}.jsonl").write_text("".join(json.dumps({"status": 200, "prompt_tokens": 1, "completion_tokens": 1}) + "\n" for _ in range(n_ok)))
    return tmp_path


def read_records(tmp_path, shard=0):
    f = tmp_path / "runs/out" / f"shard-{shard:02d}.jsonl"
    return f, [json.loads(l) for l in f.read_text().splitlines()]


def write_records(f, recs):
    f.write_text("".join(json.dumps(r) + "\n" for r in recs))


def run_audit(tmp_path):
    return audit.audit(tmp_path)


def test_a_clean_run_passes_and_counts_keeps_per_folder(tmp_path):
    verdict, errors, text, kept, summary = run_audit(make_run(tmp_path))
    assert verdict == "PASS" and errors == []
    assert "records: 18 manifest: 18" in text and "keep d0: 3/9" in text and "keep total: 6/18" in text
    assert kept == sorted(kept) and len(kept) == 6 and "Audit: PASS" in summary


def test_main_writes_the_three_outputs_and_exits_zero(tmp_path):
    make_run(tmp_path)
    assert audit.main(tmp_path) == 0
    assert (tmp_path / "runs/audit.txt").read_text().startswith("audit: PASS")
    assert len((tmp_path / "keep-muse.txt").read_text().split()) == 6 and (tmp_path / "SUMMARY.md").exists()


def test_missing_picture_fails(tmp_path):
    make_run(tmp_path)
    f, recs = read_records(tmp_path)
    write_records(f, recs[:-1])
    verdict, errors, *_ = run_audit(tmp_path)
    assert verdict == "FAIL" and any("missing ids" in e for e in errors)
    assert audit.main(tmp_path) == 1


def test_duplicate_picture_fails(tmp_path):
    make_run(tmp_path)
    f, recs = read_records(tmp_path)
    write_records(f, recs + [recs[0]])
    assert any("duplicate ids" in e for e in run_audit(tmp_path)[1])


def test_picture_outside_the_manifest_fails(tmp_path):
    make_run(tmp_path)
    f, recs = read_records(tmp_path)
    stray = dict(recs[0], id="elsewhere/x.png")
    write_records(f, recs + [stray])
    assert any("outside manifest" in e for e in run_audit(tmp_path)[1])


@pytest.mark.parametrize("edit,needle", [
    (lambda r: r.pop("gear"), "missing field gear"),
    (lambda r: r.update(style="oil"), "not in"),
    (lambda r: r.update(cats="1"), "cats is not int"),
    (lambda r: r.update(cats=True), "cats is not int"),
    (lambda r: r.update(passed=[4, "x"]), "must hold integers"),
    (lambda r: r.update(keep=not r["keep"]), "keep mismatch"),
    (lambda r: r.update(failed=[1]), "do not match the fields"),
])
def test_bad_record_fails(tmp_path, edit, needle):
    make_run(tmp_path)
    f, recs = read_records(tmp_path)
    edit(recs[1])
    write_records(f, recs)
    errors = run_audit(tmp_path)[1]
    assert any(needle in e for e in errors), errors


def test_unparseable_line_and_non_object_fail(tmp_path):
    make_run(tmp_path)
    f, recs = read_records(tmp_path)
    f.write_text(f.read_text() + "{not json\n[1]\n")
    errors = run_audit(tmp_path)[1]
    assert any("shard-00.jsonl" in e and "Expecting" in e or "line" in e for e in errors) and any("not an object" in e for e in errors)


def test_a_shard_with_too_few_successful_api_calls_fails(tmp_path):
    make_run(tmp_path, per=17, calls=2)   # 17 pictures need ceil(17/8) = 3 calls
    errors = run_audit(tmp_path)[1]
    assert sum("calls with a usable reply" in e for e in errors) == 2 and "at least 3 needed for 17 pictures" in errors[0]


def test_exactly_ceil_n_over_8_calls_is_enough_and_failed_attempts_do_not_count(tmp_path):
    make_run(tmp_path, per=17, calls=3)
    assert run_audit(tmp_path)[0] == "PASS"
    log = tmp_path / "runs/api_usage/shard-00.jsonl"
    lines = log.read_text().splitlines()
    log.write_text("\n".join([json.dumps({"status": 429})] + lines[:2]) + "\n")   # 2 ok + 1 failed
    verdict, errors, text, *_ = run_audit(tmp_path)
    assert verdict == "FAIL" and "non-200 attempts: 1" in text


def test_only_calls_with_a_usable_reply_count_and_logs_without_reply_ok_count_by_status(tmp_path):
    make_run(tmp_path, per=17, calls=3)
    log = tmp_path / "runs/api_usage/shard-00.jsonl"
    ok = {"status": 200, "prompt_tokens": 1, "completion_tokens": 1, "reply_ok": True}
    log.write_text("".join(json.dumps(r) + "\n" for r in [ok, ok, dict(ok, reply_ok=False)]))   # a billed 200 whose reply was unusable
    verdict, errors, text, *_ = run_audit(tmp_path)
    assert verdict == "FAIL" and any(e.startswith("shard 0:") for e in errors) and not any(e.startswith("shard 1:") for e in errors)
    log.write_text("".join(json.dumps(r) + "\n" for r in [ok, ok, ok]))
    assert run_audit(tmp_path)[0] == "PASS"


def test_missing_usage_log_counts_as_zero_calls(tmp_path):
    make_run(tmp_path)
    (tmp_path / "runs/api_usage/shard-01.jsonl").unlink()
    assert any(e.startswith("shard 1:") for e in run_audit(tmp_path)[1])


def test_the_real_example_run_passes(tmp_path):
    ex = Path(__file__).resolve().parent.parent / "example-run"
    (tmp_path / "runs").mkdir()
    for name in ("out", "api_usage", "manifest.json"):
        (tmp_path / "runs" / name).symlink_to(ex / name)
    verdict, errors, text, kept, _ = audit.audit(tmp_path)
    assert verdict == "PASS", errors[:3]
    assert "records: 1752 manifest: 1752" in text and len(kept) == 191 and "non-200 attempts: 63" in text
    assert text == (ex / "audit.txt").read_text() and "".join(f"{i}\n" for i in kept) == (ex / "keep-muse.txt").read_text()

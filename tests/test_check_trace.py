"""check_trace: every manifest row needs a successful traced call that names its file; error rows and missing manifests fail"""
import json
import runpy
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
common = pytest.importorskip("common")


def setup(tmp_path, monkeypatch, calls, triage):
    (tmp_path / "manifest").mkdir()
    (tmp_path / "manifest/triage.jsonl").write_text("\n".join(json.dumps(r) for r in triage) + "\n")
    (tmp_path / "t.jsonl").write_text("\n".join(json.dumps(c) for c in calls) + "\n")
    monkeypatch.setattr(common, "TRACE", tmp_path / "t.jsonl")
    monkeypatch.setattr(common, "DATA", tmp_path)


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["check_trace.py", *args])
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(SCRIPTS / "check_trace.py"), run_name="__main__")
    return e.value.code


def call(run_id, files, **kw):
    return dict(run=run_id, stage="02_triage", files=files, **kw)


def test_passes_when_every_manifest_row_is_traced_by_name(tmp_path, monkeypatch, capsys):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg", "b.jpg"])], [{"file": "a.jpg"}, {"file": "b.jpg"}])
    assert run(monkeypatch, "run-2", "02_triage") == 0
    assert "ok" in capsys.readouterr().out


def test_fails_on_an_untraced_manifest_row(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg"])], [{"file": "a.jpg"}, {"file": "b.jpg"}])
    assert run(monkeypatch, "run-2", "02_triage") == 1


def test_fails_on_an_error_row_in_the_manifest(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg"])], [{"file": "a.jpg", "error": "bad reply"}])
    assert run(monkeypatch, "run-2", "02_triage") == 1


def test_fails_on_a_successful_call_without_a_file_list(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg"]), call("run-2", None)], [{"file": "a.jpg"}])
    assert run(monkeypatch, "run-2", "02_triage") == 1


def test_ignores_failed_calls_and_other_runs(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg"]), call("run-2", ["b.jpg"], error="HTTP 429"), call("run-3", ["b.jpg"])],
          [{"file": "a.jpg"}, {"file": "b.jpg"}])
    assert run(monkeypatch, "run-2", "02_triage") == 1


def test_a_missing_stage_manifest_fails(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [call("run-2", ["a.jpg"])], [{"file": "a.jpg"}])
    assert run(monkeypatch, "run-2", "03b_score") == 1

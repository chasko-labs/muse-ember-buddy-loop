"""check_ledger: every forbidden pattern is caught, the allowed shapes pass, and the real ledger is clean"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
cl = pytest.importorskip("check_ledger")
ROOT = Path(__file__).resolve().parent.parent

CASES = {
    "/home/": "path /" "home/x/",
    "/" "Users/": "path /" "Users/x/",
    "12-digit number": "account 123456" "789012 here",
    "sk- key": "key sk-" "abcdef123456",
    "Bearer": "Authorization: Bearer abcdefghijklmnop",
    "camera-roll name": "file " + "IM" + "G_0001.jpg",
}


ORIG_DENYLIST = os.environ.get("LEAK_DENYLIST_FILE")


@pytest.fixture(autouse=True)
def no_denylist(monkeypatch):
    monkeypatch.delenv("LEAK_DENYLIST_FILE", raising=False)


def write(tmp_path, *lines):
    p = tmp_path / "l.jsonl"
    p.write_text("\n".join(json.dumps({"prompt": l}) for l in lines) + "\n")
    return p


def test_every_pattern_has_a_case_and_is_caught(tmp_path):
    assert set(CASES) == set(cl.PATTERNS)
    for name, text in CASES.items():
        assert name in cl.scan(write(tmp_path, text)), name


def test_allowed_shapes_pass(tmp_path):
    ok = ["Authorization: Bearer [REDACTED]", "id chatcmpl-01a21932-4339-734c-bee2-143678184067", "a task-list of 1234567 tokens, risk-free", "photo-0001-s1798496667.png"]
    assert cl.scan(write(tmp_path, *ok)) == {}


def test_main_exit_code_and_names_the_failing_pattern(tmp_path, capsys):
    assert cl.main([str(write(tmp_path, "clean"))]) == 0
    assert cl.main([str(write(tmp_path, "see /" "home/x"))]) == 1
    assert "/home/ x1" in capsys.readouterr().out


def test_denylist_file_adds_patterns_and_reports_the_entry_number_not_the_text(tmp_path, monkeypatch, capsys):
    dl = tmp_path / "deny.txt"
    dl.write_text("# comment\n\nzebra-widget\n\\bplum\\b\n")
    monkeypatch.setenv("LEAK_DENYLIST_FILE", str(dl))
    assert set(cl.denylist()) == {"denylist entry 1", "denylist entry 2"}
    led = write(tmp_path, "a Zebra-Widget here", "one plum", "plumage is fine")
    assert cl.scan(led) == {"denylist entry 1": 1, "denylist entry 2": 1}
    assert cl.main([str(led)]) == 1
    out = capsys.readouterr().out
    assert "denylist entry 1 x1" in out and "zebra" not in out.lower()


def test_without_a_denylist_the_generic_patterns_run_and_say_so(tmp_path, capsys):
    assert cl.denylist() == {}
    assert cl.main([str(write(tmp_path, "zebra-widget"))]) == 0
    assert "LEAK_DENYLIST_FILE is not set" in capsys.readouterr().out


def test_a_named_denylist_file_that_is_missing_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("LEAK_DENYLIST_FILE", str(tmp_path / "nope.txt"))
    with pytest.raises(OSError):
        cl.denylist()


def test_the_repo_names_no_internal_denylist_entries_itself():
    """the generic table stays generic: nothing in it is an internal name"""
    assert set(cl.PATTERNS) == set(CASES)


def test_the_real_ledger_is_clean(monkeypatch):
    if ORIG_DENYLIST: monkeypatch.setenv("LEAK_DENYLIST_FILE", ORIG_DENYLIST)   # the private denylist, when the machine has one
    ledger = ROOT / "trace/canonical/ember_calls.jsonl"
    assert ledger.exists() and cl.scan(ledger) == {}


def test_pre_push_hook_runs_the_scan_and_the_tests():
    hook = ROOT / "scripts/hooks/pre-push"
    text = hook.read_text()
    assert hook.stat().st_mode & 0o111 and "check_ledger.py" in text and "pytest" in text

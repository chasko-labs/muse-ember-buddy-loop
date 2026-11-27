"""the Ember key and the Authorization header never reach trace/ember_calls.jsonl, on success or in error text"""
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
common = pytest.importorskip("common")

KEY = "sk-EXAMPLE-not-a-key"
CONTENT = [{"type": "text", "text": "prompt"}]


@pytest.fixture
def trace(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "TRACE", tmp_path / "ember_calls.jsonl")
    monkeypatch.setattr(common, "API_KEY", KEY)
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    return tmp_path / "ember_calls.jsonl"


class Resp(io.BytesIO):
    headers = {}

    def __enter__(self): return self

    def __exit__(self, *a): return False


def ok_body():
    return Resp(json.dumps({"id": "x", "model": "m", "usage": {}, "choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}]}).encode())


def test_success_trace_has_no_key_or_header(trace, monkeypatch):
    seen = {}

    def fake(req, timeout=0):
        seen["auth"] = req.get_header("Authorization")
        return ok_body()
    monkeypatch.setattr(common.urllib.request, "urlopen", fake)
    assert common.ember(CONTENT, retries=1) == "hi"
    assert seen["auth"] == "Bearer " + KEY, "the request itself still authenticates"
    text = trace.read_text()
    assert KEY not in text and "Authorization" not in text and "Bearer" not in text


def test_error_text_that_echoes_the_key_is_redacted(trace, monkeypatch):
    def fake(req, timeout=0):
        body = io.BytesIO(('{"error":"bad header Authorization: Bearer %s"}' % KEY).encode())
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, body)
    monkeypatch.setattr(common.urllib.request, "urlopen", fake)
    with pytest.raises(common.PermanentError):
        common.ember(CONTENT, retries=1)
    text = trace.read_text()
    assert KEY not in text
    assert "[REDACTED]" in text


def test_bearer_token_not_equal_to_the_key_is_redacted(trace):
    common.write_trace({"error": "Authorization: Bearer <test-token>"})
    assert "abcdefghijklmnop12345" not in trace.read_text()

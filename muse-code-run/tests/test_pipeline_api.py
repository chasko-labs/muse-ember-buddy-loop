"""judge_batch against a fake server: one usage record per HTTP attempt, retry rules, bad replies, and resume in main()"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import pipeline

PIL = pytest.importorskip("PIL.Image")

PIC = {"saddle": "pass", "m_mark": "pass", "white_legs": "pass", "ringed_tail": "pass", "eye_color": "pass", "blaze": "pass", "adult_build": "pass",
       "style": "illustration", "cats": 1, "extra_limbs": False, "lettering": False, "gear": "none"}
USAGE = {"prompt_tokens": 100, "completion_tokens": 10, "prompt_tokens_details": {"cached_tokens": 40}, "completion_tokens_details": {"reasoning_tokens": 2}}


def good(n):
    return 200, {"usage": USAGE, "choices": [{"message": {"content": json.dumps({"pictures": [dict(PIC, k=k) for k in range(1, n + 1)]})}}]}, {}


class Server:
    """answers POSTs from a script of (status, json body, headers); records every request"""
    def __init__(self, script):
        self.script, self.requests = list(script), []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.headers.get("Authorization"), body))
                status, payload, headers = outer.script.pop(0) if outer.script else (500, {}, {})
                raw = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
                self.send_response(status)
                for k, v in headers.items(): self.send_header(k, v)
                self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

            def log_message(self, *a): pass
        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/v1"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self): self.httpd.shutdown(); self.httpd.server_close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    images, refs = tmp_path / "images", tmp_path / "reference"
    images.mkdir(); refs.mkdir()
    for d, names in ((images, ["a.png", "b.png"]), (refs, ["r1.png", "r2.png"])):
        for n in names: PIL.new("RGB", (40, 30), "white").save(d / n)
    monkeypatch.setattr(pipeline, "IMAGES", str(images)); monkeypatch.setattr(pipeline, "REFERENCE", str(refs))
    monkeypatch.setattr(pipeline, "_ref_cache", None); monkeypatch.setattr(pipeline.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setenv("META_API_KEY", "test-key-123456")
    sleeps.clear()
    servers = []

    def serve(script):
        s = Server(script); servers.append(s)
        monkeypatch.setattr(pipeline, "API_BASE", s.url)
        return s
    yield tmp_path, serve
    for s in servers: s.close()


sleeps = []


def usage_lines(tmp_path):
    return [json.loads(l) for l in (tmp_path / "u" / "usage.jsonl").read_text().splitlines()]


def test_success_logs_one_record_with_the_token_counts(env):
    tmp, serve = env
    srv = serve([good(2)])
    out = pipeline.judge_batch(["a.png", "b.png"], str(tmp / "u/usage.jsonl"))
    assert [p["k"] for p in out] == [1, 2]
    (rec,) = usage_lines(tmp)
    assert rec["status"] == 200 and rec["prompt_tokens"] == 100 and rec["cached_tokens"] == 40 and rec["completion_tokens"] == 10 and rec["reasoning_tokens"] == 2 and rec["n_images"] == 2
    auth, body = srv.requests[0]
    assert auth == "Bearer " + "test-key-123456" and body["model"] == pipeline.MODEL and body["reasoning_effort"] == "minimal"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_every_http_attempt_is_logged_exactly_once(env):
    tmp, serve = env
    serve([(429, {"error": "slow down"}, {"Retry-After": "0"}), (503, {}, {}), (200, {"usage": USAGE, "choices": [{"message": {"content": "not json"}}]}, {}), good(2)])
    pipeline.judge_batch(["a.png", "b.png"], str(tmp / "u/usage.jsonl"))
    recs = usage_lines(tmp)
    assert [r["status"] for r in recs] == [429, 503, 200, 200]
    assert recs[2]["prompt_tokens"] == 100, "a 200 with an unusable reply is billed, so it keeps its usage"
    assert recs[0]["prompt_tokens"] is None
    assert sleeps[0] == 0.0, "Retry-After is honoured"


def test_a_reply_with_the_wrong_picture_numbers_is_asked_again(env):
    tmp, serve = env
    bad = (200, {"usage": USAGE, "choices": [{"message": {"content": json.dumps({"pictures": [dict(PIC, k=1), dict(PIC, k=3)]})}}]}, {})
    serve([bad, good(2)])
    assert len(pipeline.judge_batch(["a.png", "b.png"], str(tmp / "u/usage.jsonl"))) == 2
    assert [r["status"] for r in usage_lines(tmp)] == [200, 200]
    assert [r["reply_ok"] for r in usage_lines(tmp)] == [False, True], "a billed 200 with an unusable reply is logged but not marked usable"


def test_reply_ok_is_true_only_for_the_attempt_that_parsed(env):
    tmp, serve = env
    serve([(429, {}, {"Retry-After": "0"}), (200, {"usage": USAGE, "choices": [{"message": {"content": "not json"}}]}, {}), good(1)])
    pipeline.judge_batch(["a.png"], str(tmp / "u/usage.jsonl"))
    assert [(r["status"], r["reply_ok"]) for r in usage_lines(tmp)] == [(429, False), (200, False), (200, True)]


def test_a_client_error_is_not_retried_and_is_logged_once(env):
    tmp, serve = env
    srv = serve([(400, {"error": "bad request"}, {})])
    with pytest.raises(Exception) as e:
        pipeline.judge_batch(["a.png"], str(tmp / "u/usage.jsonl"))
    assert "400" in str(e.value) and len(srv.requests) == 1
    assert [r["status"] for r in usage_lines(tmp)] == [400]


def test_gives_up_after_eight_attempts_with_eight_records(env):
    tmp, serve = env
    serve([(500, {}, {})] * 8)
    with pytest.raises(RuntimeError, match="8 tries"):
        pipeline.judge_batch(["a.png"], str(tmp / "u/usage.jsonl"))
    assert len(usage_lines(tmp)) == 8 and len(sleeps) == 7
    assert sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0]


def test_connection_failure_is_logged_with_status_zero_and_retried(env, monkeypatch):
    tmp, serve = env
    srv = serve([good(1)])
    real = pipeline.urllib.request.urlopen
    calls = []

    def flaky(req, timeout=0):
        calls.append(1)
        if len(calls) == 1: raise OSError("connection reset")
        return real(req, timeout=timeout)
    monkeypatch.setattr(pipeline.urllib.request, "urlopen", flaky)
    pipeline.judge_batch(["a.png"], str(tmp / "u/usage.jsonl"))
    assert [r["status"] for r in usage_lines(tmp)] == [0, 200] and len(srv.requests) == 1


def test_no_key_stops_before_any_request(env, monkeypatch):
    tmp, serve = env
    srv = serve([good(1)])
    monkeypatch.delenv("META_API_KEY")
    with pytest.raises(SystemExit):
        pipeline.judge_batch(["a.png"], str(tmp / "u/usage.jsonl"))
    assert srv.requests == []


def test_main_sample_writes_records_and_a_rerun_skips_finished_pictures(env, monkeypatch, capsys):
    tmp, serve = env
    serve([good(2)])
    monkeypatch.setattr(pipeline, "ROOT", str(tmp))
    monkeypatch.setattr("sys.argv", ["pipeline.py", "--sample", "2"])
    assert pipeline.main() == 0
    recs = [json.loads(l) for l in (tmp / "runs/out/sample.jsonl").read_text().splitlines()]
    assert [r["id"] for r in recs] == ["a.png", "b.png"] and all(r["keep"] for r in recs)
    srv2 = serve([])
    assert pipeline.main() == 0 and srv2.requests == [], "a finished sample makes no API call"
    assert "todo=0" in capsys.readouterr().out

"""watch.sh with a fake meter and a fake muse process: spend stop, wall-clock stop, meter failures, session id, process group"""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("ps") is None, reason="needs bash and ps")


@pytest.fixture
def work(tmp_path):
    shutil.copy(SRC / "watch.sh", tmp_path / "watch.sh")
    (tmp_path / "watch.sh").chmod(0o755)
    (tmp_path / "runs").mkdir()
    return tmp_path


def meter(work, body):
    """a fake meter: records its arguments, then runs `body` (shell)"""
    m = work / "meter.sh"
    m.write_text(f'#!/bin/bash\necho "$@" >> "{work}/meter.args"\n{body}\n')
    m.chmod(0o755)
    return m


def start_fake_muse(work):
    """a parent in its own process group with one child, like muse and its pipeline workers"""
    code = "import os,subprocess,sys,time; os.setsid(); subprocess.Popen(['sleep','300']); open(sys.argv[1],'w').write(str(os.getpid())); time.sleep(300)"
    p = subprocess.Popen([sys.executable, "-c", code, str(work / "muse.pid")])
    for _ in range(100):
        if (work / "muse.pid").exists() and (work / "muse.pid").read_text(): break
        time.sleep(0.05)
    return p


def alive(pid):
    try: os.kill(pid, 0)
    except OSError: return False
    return not Path(f"/proc/{pid}/stat").read_text().split()[2] == "Z" if Path(f"/proc/{pid}").exists() else True


def children(pid):
    return [int(x) for x in subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()]


def run_watch(work, muse, env, args=()):
    e = dict(os.environ, WATCH_INTERVAL="0.2", KILL_GRACE_SECS="0.3", **env)
    return subprocess.run(["bash", str(work / "watch.sh"), str(muse.pid), *args], env=e, cwd=work, timeout=60, capture_output=True, text=True)


@pytest.fixture
def muse(work):
    p = start_fake_muse(work)
    yield p
    try: os.killpg(p.pid, signal.SIGKILL)
    except OSError: pass
    p.wait()


def log(work): return (work / "runs/watch.log").read_text()


def log_text(work):
    p = work / "runs/watch.log"
    return p.read_text() if p.exists() else ""


def wait_for(cond, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond(): return
        time.sleep(0.05)
    raise AssertionError(f"condition not met within {timeout}s")


def test_stops_the_whole_process_group_when_spend_passes_the_limit(work, muse):
    kids = children(muse.pid)
    assert kids
    m = meter(work, 'echo "pipeline-api x"; echo "TOTAL usd=2.5000"')
    r = run_watch(work, muse, {"METER_CMD": str(m), "SPEND_STOP_USD": "1.40"}, ["sess-1"])
    assert r.returncode == 0
    muse.wait(timeout=10)
    assert muse.returncode in (-signal.SIGTERM, -signal.SIGKILL)
    time.sleep(0.3)
    assert not any(alive(k) for k in kids), "the child worker stopped with its parent"
    assert "STOPPED: spend 2.5000 passed 1.40" in log(work)
    assert "session=sess-1 total_usd=2.5000" in log(work)


def test_the_session_id_is_passed_to_the_meter(work, muse):
    m = meter(work, 'echo "TOTAL usd=9"')
    run_watch(work, muse, {"METER_CMD": str(m)}, ["my-session-id"])
    assert (work / "meter.args").read_text().split()[0] == "my-session-id"


def test_the_session_id_is_read_from_the_first_record_of_run_jsonl(work, muse):
    (work / "runs/run.jsonl").write_text('{"stream":{"kind":"session","id":"from-run-jsonl"},"sequence":1}\n{"x":1}\n')
    m = meter(work, 'echo "TOTAL usd=9"')
    run_watch(work, muse, {"METER_CMD": str(m)})
    assert (work / "meter.args").read_text().split()[0] == "from-run-jsonl"


def test_wall_clock_limit_stops_muse(work, muse):
    m = meter(work, 'echo "TOTAL usd=0.01"')
    r = run_watch(work, muse, {"METER_CMD": str(m), "WALL_LIMIT_SECS": "1"}, ["s"])
    muse.wait(timeout=10)
    assert r.returncode == 0 and "STOPPED: wall-clock limit 1s" in log(work)


def test_consecutive_meter_failures_stop_muse(work, muse):
    m = meter(work, "exit 3")
    run_watch(work, muse, {"METER_CMD": str(m), "METER_FAIL_MAX": "3"}, ["s"])
    muse.wait(timeout=10)
    text = log(work)
    assert "meter failed (1 of 3)" in text and "meter failed (3 of 3)" in text and "STOPPED: meter failed 3 times in a row" in text


def test_a_good_read_resets_the_failure_count(work, muse):
    state = work / "n"
    m = meter(work, f'n=$(cat "{state}" 2>/dev/null || echo 0); echo $((n+1)) > "{state}"; if [ $((n % 2)) -eq 0 ]; then exit 1; fi; echo "TOTAL usd=0.01"')
    r = subprocess.Popen(["bash", str(work / "watch.sh"), str(muse.pid), "s"], cwd=work, env=dict(os.environ, WATCH_INTERVAL="0.1", KILL_GRACE_SECS="0.3", METER_CMD=str(m), METER_FAIL_MAX="2", WALL_LIMIT_SECS="3"))
    r.wait(timeout=30)
    text = log(work)
    assert "STOPPED: wall-clock limit" in text and "meter failed (2 of 2)" not in text


def test_waits_for_the_session_id_without_counting_it_as_a_meter_failure(work, muse):
    m = meter(work, 'echo "TOTAL usd=0"')
    e = dict(os.environ, WATCH_INTERVAL="0.2", KILL_GRACE_SECS="0.3", METER_CMD=str(m), WALL_LIMIT_SECS="600")
    w = subprocess.Popen(["bash", str(work / "watch.sh"), str(muse.pid)], env=e, cwd=work)
    try:
        wait_for(lambda: "waiting for the session id" in log_text(work), timeout=15)
    finally:
        os.killpg(muse.pid, signal.SIGKILL)
        muse.wait(timeout=10)
        w.wait(timeout=15)
    text = log_text(work)
    assert "meter failed" not in text and not (work / "meter.args").exists()


def test_returns_when_muse_is_already_gone(work):
    p = subprocess.Popen(["true"]); p.wait()
    r = subprocess.run(["bash", str(work / "watch.sh"), str(p.pid)], cwd=work, timeout=20, capture_output=True, env=dict(os.environ, WATCH_INTERVAL="0.1"))
    assert r.returncode == 0 and not (work / "runs/watch.log").exists()


def test_log_lines_use_utc_iso_timestamps(work, muse):
    m = meter(work, 'echo "TOTAL usd=9"')
    run_watch(work, muse, {"METER_CMD": str(m)}, ["s"])
    import re
    assert all(re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ ", l) for l in log(work).splitlines())

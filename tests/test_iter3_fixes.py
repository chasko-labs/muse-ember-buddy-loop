"""iter 3 fixes: finish_v07 log row, v0.6 script defaults, RESTYLE-SYNC as a running marker, preflight key read, hostrun echo format.
no network, no AWS: shell functions are cut out and run in bash against stubs."""
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TRAIN = ROOT / "train"


def fn(src, name):
    m = re.search(rf"^{name}\(\) \{{.*?^\}}$", src, re.S | re.M)
    assert m, name
    return m.group(0)


def bash(script, cwd, **env):
    return subprocess.run(["bash", "-c", script], cwd=cwd, capture_output=True, text=True, timeout=30,
                          env={**{k: v for k, v in os.environ.items() if k not in ("INSTANCE_ID", "HOST_MARKET", "HOST_END")}, **env})


# 1. finish_v07 gpu log row

@pytest.fixture
def logbox(tmp_path):
    (tmp_path / "train").mkdir()
    (tmp_path / "train/gpu_spot.py").write_text(
        "import json, os\n"
        "def log(**r):\n"
        "    open(os.environ['ROW_FILE'], 'a').write(json.dumps(r, sort_keys=True) + '\\n')\n")
    return tmp_path


def log_row(box, **env):
    src = (TRAIN / "finish_v07.sh").read_text()
    body = f'PY=python3 LT=2026-01-01T00:00:00Z ID=i-abc NAME=n\n{fn(src, "log_host_end")}\nlog_host_end'
    r = bash(body, box, ROW_FILE=str(box / "rows"), **env)
    assert r.returncode == 0, r.stderr
    import json
    return json.loads((box / "rows").read_text().splitlines()[-1])


def test_terminate_path_logs_terminated(logbox):
    row = log_row(logbox)
    assert row["outcome"] == "terminated" and row["instance"] == "i-abc"


def test_stop_and_none_keep_their_names(logbox):
    assert log_row(logbox, HOST_END="stop")["outcome"] == "stop"
    assert log_row(logbox, HOST_END="none")["outcome"] == "none"


def test_market_defaults_to_on_demand_with_instance_id(logbox):
    assert log_row(logbox, INSTANCE_ID="i-abc")["market"] == "on-demand"


def test_market_defaults_to_spot_without_instance_id(logbox):
    assert log_row(logbox)["market"] == "spot"


def test_explicit_market_wins(logbox):
    assert log_row(logbox, INSTANCE_ID="i-abc", HOST_MARKET="spot")["market"] == "spot"


# 2. v0.6 scripts default to the jitsi account, before env.sh is sourced

@pytest.mark.parametrize("name", ["run_v06.sh", "finish_v06.sh", "watch.sh"])
def test_v06_scripts_default_to_jitsi_before_env(name):
    src = (TRAIN / name).read_text()
    assert ': "${GPU_PROFILE:?set GPU_PROFILE}" "${GPU_REGION:=us-west-2}"' in src
    assert src.index(': "${GPU_PROFILE:?set GPU_PROFILE}"') < src.index(". train/env.sh")


def test_v06_default_survives_env_sh_and_an_override_wins():
    line = ': "${GPU_PROFILE:?set GPU_PROFILE}" "${GPU_REGION:=us-west-2}"'
    probe = f'{line}\n. train/env.sh\necho "$GPU_PROFILE $GPU_REGION"'
    env = {k: v for k, v in os.environ.items() if k not in ("GPU_PROFILE", "GPU_REGION", "DATA_PROFILE")}
    r = subprocess.run(["bash", "-c", probe], cwd=ROOT, capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "set GPU_PROFILE" in r.stderr, r.stderr
    env = {**env, "GPU_PROFILE": "example-gpu", "DATA_PROFILE": "example-data"}
    r = subprocess.run(["bash", "-c", probe], cwd=ROOT, capture_output=True, text=True, env=env)
    assert r.stdout.split() == ["example-gpu", "us-west-2"], r.stderr


# 4. env.sh does not require SPOT_PROFILE; only the spot launch in run_v07.sh does

def test_sourcing_env_sh_without_spot_profile_succeeds():
    env = {k: v for k, v in os.environ.items() if k not in ("SPOT_PROFILE", "GPU_PROFILE", "DATA_PROFILE")}
    env.update(GPU_PROFILE="example-gpu", DATA_PROFILE="example-data")
    r = subprocess.run(["bash", "-c", ". train/env.sh && echo sourced"], cwd=ROOT, capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stdout.strip() == "sourced", r.stderr


# 3. wait_host_marker accepts RESTYLE-SYNC on the start wait

def marker_run(box, peek, args):
    src = (TRAIN / "run_v07.sh").read_text()
    prelude = ('die() { echo "STOP: $*" >&2; exit 1; }\n'
               'peek() { printf "%s\\n" "$STUB_PEEK"; }\nsleep() { :; }\nID=i-test\n')
    return bash(prelude + fn(src, "wait_host_marker") + "\n" + args, box, STUB_PEEK=peek)


START = 'wait_host_marker /log "restyle: running" 2 "restyle start" "RESTYLE-EXIT" "RESTYLE-SYNC"'


def test_running_job_with_sync_line_succeeds(tmp_path):
    r = marker_run(tmp_path, "RESTYLE-SYNC 2026-11-26T10:00:00+00:00 units=12", START)
    assert r.returncode == 0, r.stderr


def test_sync_line_is_ignored_without_the_alternate_marker(tmp_path):
    r = marker_run(tmp_path, "RESTYLE-SYNC x units=1", 'wait_host_marker /log "restyle: running" 2 "restyle start" "RESTYLE-EXIT"')
    assert r.returncode == 1 and "restyle start did not finish" in r.stderr


def test_exit_failure_still_beats_nothing(tmp_path):
    assert marker_run(tmp_path, "RESTYLE-EXIT 3", START).returncode == 1


def test_driver_start_wait_passes_the_sync_marker():
    assert '30 "restyle start" "RESTYLE-EXIT" "RESTYLE-SYNC"' in (TRAIN / "run_v07.sh").read_text()


# 4. preflight reads the key with decryption and prints only the version

def test_preflight_decrypts_on_the_host_and_prints_version_only():
    src = fn((TRAIN / "run_v07.sh").read_text(), "preflight_host")
    assert "--with-decryption" in src and "--query Parameter.Version" in src
    assert "Parameter.Value" not in src
    assert 'echo "KEY-VERSION $v"' in src


# 5. hostrun.sh echo format matches the launch() parse

def test_hostrun_echo_matches_launch_parse():
    host = (TRAIN / "hostrun.sh").read_text()
    m = re.search(r'^echo "(\[hostrun\] [^"]*)"$', host, re.M)
    assert m, "hostrun.sh final status echo not found"
    assert m.group(1) == "[hostrun] $ID $status"
    parse = re.search(r"sed -n '([^']+)'", fn((TRAIN / "run_v07.sh").read_text(), "launch")).group(1)
    line = f"[hostrun] i-0abc123 InProgress"
    r = subprocess.run(["sed", "-n", parse], input=line + "\n", capture_output=True, text=True)
    assert r.stdout.strip() == "InProgress"

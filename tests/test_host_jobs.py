"""host-job checks for v0.7: no network, no AWS. shell scripts are read as text, and a few functions are cut out and run in bash
against temp dirs (stable-size filter, link_root)."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TRAIN = ROOT / "train"
SHELL = sorted(TRAIN.glob("*.sh")) + [ROOT / "scripts/archive.sh"]


def text(name):
    return (TRAIN / name).read_text()


def bash(script, **kw):
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30, **kw)


def function_source(src, name):
    """a top-level bash function, `name() {` through the closing `}` at column 0 or the one-liner"""
    m = re.search(rf"^{name}\(\) \{{.*?^\}}$", src, re.S | re.M) or re.search(rf"^{name}\(\) \{{.*\}}$", src, re.M)
    assert m, f"{name} not found"
    return m.group(0)


def inner_job(src, marker="SH"):
    """the script a host script writes with a quoted heredoc: <<'SH' ... SH"""
    m = re.search(rf"<<'{marker}'\n(.*?)\n{marker}\n", src, re.S)
    assert m, "no heredoc job"
    return m.group(1)


# 1. account and region are parameters

LITERAL_FLAG = re.compile(r"""--(?:profile|region)(?:\s+|=)(?!["']?\$)\S+""")


@pytest.mark.parametrize("path", SHELL, ids=lambda p: p.name)
def test_no_hard_coded_profile_or_region(path):
    bad = [f"{n}: {l.strip()}" for n, l in enumerate(path.read_text().splitlines(), 1) if LITERAL_FLAG.search(l)]
    assert not bad, bad


@pytest.mark.parametrize("name", ["gpu_spot.py", "s3_fetch.py"])
def test_python_helpers_read_profile_from_env(name):
    src = text(name)
    assert not re.search(r'profile_name="[^"]+"', src), "literal profile_name"
    assert "os.environ.get" in src


def test_env_defaults():
    src = text("env.sh")
    for var, default in [("GPU_PROFILE", ":?set GPU_PROFILE"), ("GPU_REGION", ":-us-west-2"),
                         ("DATA_PROFILE", ":?set DATA_PROFILE"), ("DATA_REGION", ":-us-east-1")]:
        assert f'{var}="${{{var}{default}}}"' in src


def test_hostrun_uses_gpu_parameters():
    src = text("hostrun.sh")
    assert '--profile "$GPU_PROFILE" --region "$GPU_REGION"' in src


# 2. host_restyle.sh

def test_restyle_resumes_and_syncs():
    src = text("host_restyle.sh")
    job = inner_job(src)
    pull = job.index('s3 sync "$S3P/" "$R/"')
    run = job.index('09_restyle.py run')
    assert pull < run, "resume pull must come before the render"
    assert 's3 sync "$R" "$S3P/"' in job
    assert "ember_calls.jsonl" in job and '"$S3P/trace/ember_calls.jsonl"' in job
    assert "trap finish EXIT" in job
    assert 'SYNC_EVERY:-20' in job
    assert "RESTYLE-EXIT" in job
    # exit marker is written after the final sync
    fin = function_source(job, "finish")
    assert fin.index("sync_up") < fin.index('>"$R/RESTYLE-EXIT"')


def test_restyle_launch_is_detached():
    src = text("host_restyle.sh")
    launch = [l for l in src.splitlines() if "restyle_job.sh" in l and "nohup" in l]
    assert launch, "no nohup launch"
    assert "setsid nohup" in launch[0] and "</dev/null" in launch[0] and launch[0].rstrip().endswith("&")


def test_restyle_key_never_on_disk_or_in_logs():
    job = inner_job(text("host_restyle.sh"))
    code = "\n".join(l for l in job.splitlines() if not l.lstrip().startswith("#"))
    assert not re.search(r"set\s+-\w*x|xtrace", code)
    key_lines = [l for l in job.splitlines() if "MODEL_API_KEY" in l]
    assert key_lines
    for l in key_lines:
        assert not re.search(r"\b(echo|printf|tee|cat)\b[^;&|]*\$\{?MODEL_API_KEY|>>?\s*\S*\$\{?MODEL_API_KEY", l), l
    fetch = next(l for l in job.splitlines() if "ssm get-parameter" in l)
    assert "--with-decryption" in fetch and "--profile" not in fetch  # instance role, not a profile
    assert "2>/dev/null" in fetch


def test_inner_jobs_parse():
    for name, marker in [("host_restyle.sh", "SH"), ("host_train.sh", "SH"), ("host_train.sh", "CK"), ("host_setup.sh", "SH")]:
        src = text(name)
        for m in re.finditer(rf"<<'{marker}'\n(.*?)\n{marker}\n", src, re.S):
            r = bash(f"bash -n <<'EOF'\n{m.group(1)}\nEOF")
            assert r.returncode == 0, (name, r.stderr)


# 3. grep -q under pipefail

PIPE_GREP_Q = re.compile(r"\|\s*grep\s+(?:-[a-zA-Z]*q[a-zA-Z]*|--quiet|--silent)\b")


@pytest.mark.parametrize("path", SHELL, ids=lambda p: p.name)
def test_no_pipe_to_grep_q(path):
    """grep -q exits at the first match, the writer gets SIGPIPE, and pipefail turns that into exit 141 (LESSONS)"""
    src = path.read_text()
    if "pipefail" not in src:
        pytest.skip("no pipefail")
    bad = [l.strip() for l in src.splitlines() if PIPE_GREP_Q.search(l)]
    assert not bad, bad


def test_pattern_catches_the_old_form():
    assert PIPE_GREP_Q.search('echo "$s" | grep -q SETUP-DONE && break')
    assert not PIPE_GREP_Q.search('[[ "$s" == *SETUP-DONE* ]] && break')


def test_no_self_matching_process_patterns():
    for path in SHELL:
        for n, l in enumerate(path.read_text().splitlines(), 1):
            if l.lstrip().startswith("#"):
                continue
            assert "pkill" not in l, f"{path.name}:{n}"
            m = re.search(r"pgrep\s+-\w+\s+(\S+)", l)
            if m:
                assert re.search(r"\[.\]", m.group(1)), f"{path.name}:{n} unbracketed pgrep pattern {m.group(1)}"


# 4. stable-size filter

def test_stable_filter_runs_only_on_settled_files(tmp_path):
    src = function_source(inner_job(text("host_train.sh"), "CK"), "stable")
    assert "-mmin +1" in src
    old, new, other = tmp_path / "buddy-000001.safetensors", tmp_path / "buddy-000002.safetensors", tmp_path / "log.txt"
    for p in (old, new, other):
        p.write_text("x")
    assert bash(f"touch -d '5 minutes ago' {old} {other}").returncode == 0
    r = bash(f"{src}\nstable {tmp_path}")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == [old.name]  # fresh file (still being written) and non-checkpoints are skipped


def test_checkpoint_sync_targets_run_prefix():
    job = inner_job(text("host_train.sh"), "CK")
    assert '/checkpoints"' in job and "RUN_ID:-run-7" in job
    assert "aws s3 cp" in job and "--region" in job and "--profile" not in job
    assert "CKPT-SYNC-EXIT" in job  # final pass after TRAIN-EXIT


# 2 and 5. BUDDY_ROOT, idempotent

def test_host_setup_buddy_root_default_and_link(tmp_path):
    src = text("host_setup.sh")
    assert "/opt/dlami/nvme/buddy" in src and "link_root /opt/buddy" in src
    fn = function_source(src, "link_root")
    link, target = tmp_path / "buddy", tmp_path / "nvme" / "buddy"
    for _ in range(2):  # twice: idempotent
        r = bash(f"{fn}\nlink_root {link} {target}")
        assert r.returncode == 0, r.stderr
        assert link.is_symlink() and link.resolve() == target.resolve()
    # the NVMe is wiped on a stop: the link dangles, setup recreates the target
    target.rmdir()
    assert not link.exists()
    assert bash(f"{fn}\nlink_root {link} {target}").returncode == 0
    assert target.is_dir() and link.resolve() == target.resolve()


def test_link_root_moves_an_earlier_root_volume_dir(tmp_path):
    fn = function_source(text("host_setup.sh"), "link_root")
    link, target = tmp_path / "buddy", tmp_path / "nvme" / "buddy"
    link.mkdir()
    (link / "keep.txt").write_text("kept")
    assert bash(f"{fn}\nlink_root {link} {target}").returncode == 0
    assert link.is_symlink() and (target / "keep.txt").read_text() == "kept"


def test_comfy_lives_under_buddy_root():
    assert 'link_root /opt/comfy "$BUDDY_ROOT/comfy"' in text("host_comfy_setup.sh")


# 5. the driver launches and polls

def test_driver_polls_are_bounded():
    src = text("run_v07.sh")
    assert not re.search(r"\bwhile\s+(true|:)\b", src)
    assert "POLL_MAX" in src and "head-object" in src
    assert "pkill" not in src
    assert "train/host_restyle.sh" in src and "train/host_train.sh" in src
    assert "09_restyle.py run" not in src  # the render runs on the host, not here


def test_driver_exports_only_non_secret_names_to_host():
    env = re.search(r'HOSTRUN_ENV="([^"]+)"', text("run_v07.sh")).group(1).split()
    assert not any(re.search(r"KEY|SECRET|TOKEN|PASSWORD", n) for n in env)


# bash -n on every shell file

@pytest.mark.parametrize("path", SHELL, ids=lambda p: p.name)
def test_bash_syntax(path):
    r = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

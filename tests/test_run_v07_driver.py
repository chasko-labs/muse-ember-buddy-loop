"""run_v07.sh driver functions run in bash against a stub `aws` and a stub train/hostrun.sh: no network, no AWS.
covers wait_s3_key (404 means not yet, any other error stops), launch (Success, InProgress, Failed), wait_host_marker,
and the LESSONS tables (a bare pipe in a cell breaks the row)"""
import re
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "train/run_v07.sh").read_text()


def fn(name):
    m = re.search(rf"^{name}\(\) \{{.*?^\}}$", SRC, re.S | re.M)
    assert m, name
    return m.group(0)


@pytest.fixture
def box(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "train").mkdir()
    aws = tmp_path / "bin/aws"
    aws.write_text('#!/bin/bash\necho "$*" >>"$STUB_DIR/aws.calls"\n[ -n "${STUB_AWS_ERR:-}" ] && { echo "$STUB_AWS_ERR" >&2; exit 254; }\nexit 0\n')
    host = tmp_path / "train/hostrun.sh"
    host.write_text('#!/bin/bash\necho "${STUB_HOST_OUT:-}"\necho "[hostrun] $1 ${STUB_HOST_STATUS:-Success}"\n[ "${STUB_HOST_STATUS:-Success}" = Success ]\n')
    for p in (aws, host):
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return tmp_path


def run(box, body, **env):
    prelude = (f'export PATH="{box}/bin:$PATH" STUB_DIR="{box}" DATA_BUCKET=b ID=i-test\n'
               'die() { echo "STOP: $*" >&2; exit 1; }\n'
               'data_aws() { aws "$@"; }\n'
               'peek() { printf "%s\\n" "${STUB_PEEK:-}"; }\n'
               'sleep() { :; }\n')
    funcs = "\n".join(fn(n) for n in ("launch", "wait_s3_key", "wait_host_marker"))
    import os
    return subprocess.run(["bash", "-c", prelude + funcs + "\n" + body], cwd=box, capture_output=True, text=True,
                          timeout=30, env={**os.environ, **env})


def test_wait_s3_key_found(box):
    assert run(box, "wait_s3_key k 3 0").returncode == 0


@pytest.mark.parametrize("err", ["An error occurred (404) when calling the HeadObject operation: Not Found",
                                 "An error occurred (NoSuchKey)... Not Found"])
def test_wait_s3_key_404_means_not_yet(box, err):
    r = run(box, "wait_s3_key k 3 0; echo rc=$?", STUB_AWS_ERR=err)
    assert "rc=1" in r.stdout and "STOP" not in r.stderr
    assert (box / "aws.calls").read_text().count("head-object") == 3


def test_wait_s3_key_other_error_stops_at_once(box):
    r = run(box, "wait_s3_key k 3 0; echo rc=$?", STUB_AWS_ERR="An error occurred (403) when calling the HeadObject operation: Forbidden")
    assert r.returncode == 1 and "STOP: s3 head-object k" in r.stderr and "Forbidden" in r.stderr
    assert (box / "aws.calls").read_text().count("head-object") == 1


@pytest.mark.parametrize("status,ok", [("Success", True), ("InProgress", True), ("Failed", False)])
def test_launch_status(box, status, ok):
    r = run(box, "launch train/host_x.sh 5; echo rc=$?", STUB_HOST_STATUS=status)
    if ok:
        assert "rc=0" in r.stdout, r.stderr
    else:
        assert r.returncode == 1 and "host script train/host_x.sh ended Failed" in r.stderr


def test_wait_host_marker_exit_zero_is_success(box):
    r = run(box, 'wait_host_marker /log "restyle: running" 2 "restyle start" "RESTYLE-EXIT"', STUB_PEEK="RESTYLE-EXIT 0")
    assert r.returncode == 0, r.stderr


def test_wait_host_marker_exit_nonzero_fails(box):
    r = run(box, 'wait_host_marker /log "restyle: running" 2 "restyle start" "RESTYLE-EXIT"', STUB_PEEK="RESTYLE-EXIT 3")
    assert r.returncode == 1 and "restyle start failed" in r.stderr


def test_lessons_rows_have_one_column_count():
    """a table row's unescaped pipes: every row of a table must split into the same cells as its header"""
    lines = (ROOT / "docs/LESSONS.md").read_text().splitlines()
    cells = lambda l: len(re.split(r"(?<!\\)\|", l.strip())) - 2
    width = None
    for n, l in enumerate(lines, 1):
        if not l.startswith("|"):
            width = None
            continue
        width = width or cells(l)
        assert cells(l) == width, f"LESSONS.md:{n} has {cells(l)} cells, table has {width}"


def test_restyle_marker_is_cleared_before_launch_and_nonce_checked():
    restyle = SRC[SRC.index("restyle)"):SRC.index("train)")]
    assert restyle.index('s3 rm "s3://$DATA_BUCKET/$RUN_ID/restyle/RESTYLE-EXIT"') < restyle.index("launch train/host_restyle.sh")
    assert "preflight_host" in restyle and "a stale marker" in restyle
    assert "preflight_host" in SRC[SRC.index("train)"):]


def test_host_restyle_bounds_the_render_and_stamps_the_nonce():
    src = (ROOT / "train/host_restyle.sh").read_text()
    assert 'timeout "$TMO" "$PY" 09_restyle.py run' in src and 'RESTYLE_TIMEOUT_S:-21600' in src
    assert 'echo "$rc $NONCE" >"$R/RESTYLE-EXIT"' in src
    assert "RESTYLE_TIMEOUT_S" in SRC and "RESTYLE_NONCE" in SRC.split("HOSTRUN_ENV=")[1].splitlines()[0]

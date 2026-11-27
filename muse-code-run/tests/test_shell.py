"""shellcheck and syntax on the two scripts, and the argument checks in run.sh"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
SCRIPTS = ["run.sh", "watch.sh"]


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
@pytest.mark.parametrize("script", SCRIPTS)
def test_shellcheck_is_clean(script):
    r = subprocess.run(["shellcheck", str(SRC / script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("script", SCRIPTS)
def test_bash_syntax_and_executable_bit(script):
    assert subprocess.run(["bash", "-n", str(SRC / script)]).returncode == 0
    assert os.access(SRC / script, os.X_OK)


def clean_env():
    return {k: v for k, v in os.environ.items() if k not in ("META_API_KEY", "MODEL_API_KEY")}


def test_run_sh_needs_the_key_before_it_does_anything():
    r = subprocess.run(["bash", str(SRC / "run.sh"), "sample"], capture_output=True, text=True, env=clean_env(), cwd="/")
    assert r.returncode != 0 and "META_API_KEY" in r.stderr


def test_run_sh_rejects_an_unknown_mode():
    r = subprocess.run(["bash", str(SRC / "run.sh"), "bogus"], capture_output=True, text=True, env=dict(clean_env(), META_API_KEY="test-key-123456"), cwd="/")
    assert r.returncode == 2 and "usage" in r.stderr


def test_run_sh_starts_muse_in_its_own_process_group_and_names_the_limits():
    text = (SRC / "run.sh").read_text()
    assert "os.setsid()" in text and "WALL_LIMIT_SECS" in text and "METER_FAIL_MAX" in text

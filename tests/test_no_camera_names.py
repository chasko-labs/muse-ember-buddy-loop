"""no tracked file, by name or by content, holds a camera-roll file name. the two files that define the pattern are the only exceptions"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERN = re.compile(r"IMG_|PXL_|\d{8,}_\d{10,}|_n_\d+")
DEFINES_IT = {"scripts/photo_ids.py", "tests/test_no_camera_names.py"}


def tracked():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True, check=True).stdout
    return [f for f in out.split("\0") if f and (ROOT / f).is_file()]


def test_no_tracked_file_name_or_content_matches():
    hits = []
    for f in tracked():
        if PATTERN.search(f): hits.append(f"name: {f}")
        if f in DEFINES_IT: continue
        try: text = (ROOT / f).read_text()
        except (UnicodeDecodeError, OSError): continue
        n = len(PATTERN.findall(text))
        if n: hits.append(f"content: {f} ({n})")
    assert not hits, "camera-roll names in tracked files:\n" + "\n".join(hits[:20])


def test_the_raw_ledger_is_not_tracked():
    assert "trace/ember_calls.jsonl" not in tracked()

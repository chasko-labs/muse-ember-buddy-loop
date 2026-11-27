"""nothing published from this folder carries a camera-roll name, a host path, an account number or a key. when LEAK_DENYLIST_FILE names a
private denylist (one regex per line, kept outside the repo, never committed) its patterns are scanned too"""
import json
import os
import re
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
SELF = "tests/test_leak_scan.py"
# the camera-roll pattern is built from fragments so this file does not hold the strings it forbids
CAMERA = "IM" + "G_|PX" + "L_|" + r"\d{8,}_\d{10,}" + "|" + "_n" + r"_\d+"
PATTERNS = {
    "camera-roll name": CAMERA,
    "host path": r"/home/|/" "Users/",
    "12-digit number": r"(?<![\w-])\d{12}(?![\w-])",
    "key shape": r"\bsk-[A-Za-z0-9]|LLM_\d+_|Bearer [A-Za-z0-9._~+/=-]{8,}",
}


def denylist():
    f = os.environ.get("LEAK_DENYLIST_FILE")
    if not f: return {}
    lines = [l.strip() for l in Path(f).read_text().splitlines()]
    return {f"denylist entry {i}": "(?i)" + l for i, l in enumerate((l for l in lines if l and not l.startswith("#")), 1)}


def tracked():
    out = subprocess.run(["git", "-C", str(SRC), "ls-files", "-co", "--exclude-standard", "-z", "--", "."], capture_output=True, text=True, check=True).stdout
    return [f for f in out.split("\0") if f and f != SELF and (SRC / f).is_file()]


def scan(files, patterns):
    hits = []
    for f in files:
        try: text = (SRC / f).read_text()
        except (UnicodeDecodeError, OSError): continue
        for name, rx in patterns.items():
            for target, what in ((f, "name"), (text, "content")):
                n = len(re.findall(rx, target))
                if n: hits.append(f"{name} in {what} of {f} ({n})")
    return hits


def test_no_file_name_or_content_matches_any_pattern():
    hits = scan(tracked(), {**PATTERNS, **denylist()})
    assert not hits, "\n".join(hits[:20])


def test_the_scan_catches_every_generic_pattern_and_every_denylist_entry(tmp_path, monkeypatch):
    dl = tmp_path / "deny.txt"
    dl.write_text("# comment\n\nzebra-widget\n")
    monkeypatch.setenv("LEAK_DENYLIST_FILE", str(dl))
    pats = {**PATTERNS, **denylist()}
    assert list(denylist()) == ["denylist entry 1"]
    cases = {"camera-roll name": "a " + "IM" + "G_0001.jpg", "host path": "see /" "home/x", "12-digit number": "id 123456" "789012 x",
             "key shape": "sk-" "abcdef123", "denylist entry 1": "a Zebra-Widget"}
    assert set(cases) == set(pats)
    for name, text in cases.items():
        assert re.search(pats[name], text), name
    assert not re.search(PATTERNS["12-digit number"], "chatcmpl-01a21932-4339-734c-bee2-143678184067")


def test_the_folder_has_files_to_scan():
    names = tracked()
    assert "pipeline.py" in names and any(n.startswith("example-run/out/") for n in names)


def test_every_example_run_id_is_a_photo_id():
    manifest = json.loads((SRC / "example-run/manifest.json").read_text())
    ids = [i for v in manifest.values() for i in v]
    assert len(ids) == 1752 and all(re.fullmatch(r"d0\.45(-id)?/photo-\d{4}(-f\d{3})?(-lift)?(-s\d+)?\.png", i) for i in ids), [i for i in ids if not re.fullmatch(r"d0\.45(-id)?/photo-\d{4}.*\.png", i)][:3]

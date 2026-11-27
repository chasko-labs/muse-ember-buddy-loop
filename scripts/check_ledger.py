"""scan a trace ledger for strings that must never be published: host paths, account numbers, key shapes and camera-roll names
(the generic patterns below), plus every pattern in the private denylist file named by LEAK_DENYLIST_FILE (one regex per line,
blank lines and lines that start with # are ignored, matched case-insensitively). the denylist holds names that identify the
author's own infrastructure; it is never committed, and a denylist hit is reported by entry number, never by its text.
exit 1 with the count per pattern when any line matches.
usage: python3 scripts/check_ledger.py [ledger.jsonl ...]   (default: trace/canonical/ember_calls.jsonl)"""
import os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from photo_ids import LEAK_RE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# "Bearer [REDACTED]" is what common.redact leaves behind, so it is allowed; a 12-digit group inside a response id
# (chatcmpl-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx) is not an account number
PATTERNS = {
    "/home/": re.compile(r"/home/"),
    "/" "Users/": re.compile(r"/" "Users/"),
    "12-digit number": re.compile(r"(?<![\w-])\d{12}(?![\w-])"),
    "sk- key": re.compile(r"\bsk-[A-Za-z0-9]"),
    "Bearer": re.compile(r"Bearer(?! \[REDACTED\])", re.I),
    "camera-roll name": LEAK_RE,
}


def denylist(env=None):
    """{'denylist entry N': compiled regex} from the file named by LEAK_DENYLIST_FILE; {} when it is unset. a named file that is missing is an error"""
    f = (os.environ if env is None else env).get("LEAK_DENYLIST_FILE")
    if not f: return {}
    lines = [l.strip() for l in Path(f).read_text().splitlines()]
    return {f"denylist entry {i}": re.compile(l, re.I) for i, l in enumerate((l for l in lines if l and not l.startswith("#")), 1)}


def scan(path, extra=None):
    """{pattern name: number of lines that match}. extra: more patterns, default the private denylist"""
    pats = {**PATTERNS, **(denylist() if extra is None else extra)}
    hits = {}
    for line in Path(path).read_text().splitlines():
        for name, rx in pats.items():
            if rx.search(line): hits[name] = hits.get(name, 0) + 1
    return hits


def main(argv=None):
    paths = argv if argv else [str(ROOT / "trace/canonical/ember_calls.jsonl")]
    extra = denylist()
    if not extra: print("note: LEAK_DENYLIST_FILE is not set, only the generic patterns ran")
    bad = 0
    for p in paths:
        hits = scan(p, extra); n = sum(1 for _ in open(p))
        try: p = str(Path(p).resolve().relative_to(ROOT))
        except ValueError: pass
        if hits:
            bad += 1
            print(f"FAIL {p}: " + ", ".join(f"{k} x{v}" for k, v in sorted(hits.items())))
        else:
            print(f"ok   {p}: {n} lines, {len(PATTERNS) + len(extra)} patterns, 0 matches")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

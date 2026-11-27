"""stable photo ids: camera-roll file names never enter a tracked file, they become photo-NNNN.

a photo is the original name without its extension and without restyle suffixes (-fNNN frame, -lift, -sNNN seed), so the
original, its restyles and its video frames share one id and keep their suffix: photo-0001-s1798496667.png.
ids were assigned in sorted order of the original names. the mapping (original name -> id) is private: it lives only at
s3://<bucket>/private/photo-id-map-2026-11-26.json and in the file named by PHOTO_ID_MAP, and is never committed.
a name the map has not seen gets the next free id (the map is then marked dirty so the caller can upload it again).
sample renders from the trainer carry a timestamp that looks like a camera name; the timestamp is dropped (see GEN_TS_RE)."""
import json, os, re
from pathlib import Path

PREFIX = "photo-"
EXT_RE = re.compile(r"\.(jpe?g|png|webp|heic)$", re.I)
SUFFIX_RE = re.compile(r"((?:-f\d{3})?(?:-lift)?(?:-s\d+)?)$")
# names this repo writes itself: not camera-roll files, kept as they are
GENERATED = ("cat-front", "cat-side", "cover-", "fig-", "reg-", "txt2img", "buddy-lora-", "effort-probe", "preflight",
             "buddykitten", PREFIX)
# kohya sample renders: ..._e000001_00_<14-digit-timestamp>_1798496666.png -> ..._e000001_00_s1798496666.png
GEN_TS_RE = re.compile(r"_\d{14}_(\d{10})")
# what must never remain in a tracked file (the same pattern tests/test_no_camera_names.py enforces)
LEAK_RE = re.compile(r"IMG_|PXL_|\d{8,}_\d{10,}|_n_\d+")
# a file-name-shaped token that holds a leak: used to find names in free text that the map does not know
TOKEN_RE = re.compile(r"[A-Za-z0-9_~.+()-]*(?:IMG_|PXL_|\d{8,}_\d{10,}|_n_\d+)[A-Za-z0-9_~.+()-]*")
MAP_VERSION = 1


def split_name(name):
    """'d0.45/IMG_<n>-s<n>.png' -> ('d0.45/', 'IMG_0241', '-s1798496667', '.png')"""
    d, _, f = name.rpartition("/")
    d = d + "/" if d else ""
    m = EXT_RE.search(f)
    ext = m.group(0) if m else ""
    stem = f[: len(f) - len(ext)] if ext else f
    suf = SUFFIX_RE.search(stem).group(1)
    base = stem[: len(stem) - len(suf)] if suf else stem
    return d, base, suf, ext


def is_camera(base):
    return bool(base) and not base.startswith(GENERATED)


def bases_in(text):
    """camera-roll stems named in free text, found by shape (builder and checks use this)"""
    out = set()
    for tok in TOKEN_RE.findall(text):
        tok = tok.rstrip(".-,~")
        _, base, _, _ = split_name(tok)
        if is_camera(base): out.add(base)
    return out


class PhotoIds:
    def __init__(self, photos=None):
        self.photos = dict(photos or {})
        self.dirty = False
        self._rx = None

    @classmethod
    def load(cls, path=None):
        path = path or os.environ.get("PHOTO_ID_MAP")
        if not path or not Path(path).is_file():
            raise SystemExit("set PHOTO_ID_MAP to the private photo id map (s3://<bucket>/private/photo-id-map-2026-11-26.json); it is never committed")
        d = json.loads(Path(path).read_text())
        if d.get("version") != MAP_VERSION: raise SystemExit(f"photo id map version {d.get('version')} is not {MAP_VERSION}")
        return cls(d["photos"])

    def save(self, path):
        Path(path).write_text(json.dumps({"version": MAP_VERSION, "photos": dict(sorted(self.photos.items()))}, indent=1) + "\n")

    @classmethod
    def assign_sorted(cls, bases):
        return cls({b: f"{PREFIX}{i:04d}" for i, b in enumerate(sorted(set(bases)), 1)})

    def add(self, base):
        if base not in self.photos:
            self.photos[base] = f"{PREFIX}{len(self.photos) + 1:04d}"; self.dirty = True; self._rx = None
        return self.photos[base]

    def _regex(self):
        if self._rx is None:
            alts = "|".join(re.escape(b) for b in sorted(self.photos, key=len, reverse=True))
            self._rx = re.compile(r"(?<![A-Za-z0-9])(?:" + alts + r")(?![A-Za-z0-9])") if alts else re.compile(r"(?!x)x")
        return self._rx

    def name(self, name):
        d, base, suf, ext = split_name(name)
        if not is_camera(base): return GEN_TS_RE.sub(r"_s\1", name)
        return d + self.add(base) + suf + ext

    def text(self, s):
        """replace every known stem in free text; unknown stems in a 'files' list go through name()"""
        s = GEN_TS_RE.sub(r"_s\1", s)
        return self._regex().sub(lambda m: self.photos[m.group(0)], s)

    def row(self, r):
        """anonymize one ledger row: register the stems in its file list, then scrub every string in it"""
        for f in (r.get("files") or []):
            if isinstance(f, str): self.name(f)
        return self._walk(r)

    def _walk(self, v):
        if isinstance(v, str): return self.text(v)
        if isinstance(v, list): return [self._walk(x) for x in v]
        if isinstance(v, dict): return {k: self._walk(x) for k, x in v.items()}
        return v


def leaks(s):
    return LEAK_RE.findall(s)

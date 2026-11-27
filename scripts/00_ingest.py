"""stage 0: bring every source file into an image the pipeline can read, with provenance.
- jpg, jpeg, png: used as they are
- dng with a jpg twin (same stem prefix): the twin is used, the dng is recorded as covered by it
- dng with no twin: developed with rawpy to workspace/Photos/Derived/<stem>.dng.jpg
- heic: converted with pillow-heif to Derived/<stem>.heic.jpg
- video: one frame per second to Derived/<stem>-f<sec>.jpg, near-identical consecutive frames dropped (phash <= 6)
writes data/manifest/sources.csv: one row per Inbox file -> the working images it produced, or why it produced none.
derived jpgs carry no exif; 01_inventory reads Inbox and Derived together."""
import csv, subprocess, tempfile
import imagehash
from PIL import Image
from common import *

DERIVED = ROOT / "workspace/Photos/Derived"
RAW, HEIC, VIDEO = {".dng"}, {".heic", ".heif"}, {".mp4", ".mov"}


def twin_of(p, stems):
    s = p.stem
    for cand in (s, s.replace(".RAW-01.COVER", ""), s.split(".RAW")[0]):
        hit = [n for n in stems.get(cand.lower(), []) if n.suffix.lower() in (".jpg", ".jpeg")]
        if hit: return hit[0]
    pre = [n for k, v in stems.items() if k.startswith(s.split(".")[0].lower()) for n in v if n.suffix.lower() in (".jpg", ".jpeg")]
    return pre[0] if pre else None


def dev_raw(p):
    import rawpy
    out = DERIVED / f"{p.stem}.dng.jpg"
    if not out.exists():
        with rawpy.imread(str(p)) as r:
            Image.fromarray(r.postprocess(use_camera_wb=True, no_auto_bright=False)).save(out, quality=95)
    return [out]


def dev_heic(p):
    import pillow_heif
    pillow_heif.register_heif_opener()
    out = DERIVED / f"{p.stem}.heic.jpg"
    if not out.exists(): Image.open(p).convert("RGB").save(out, quality=95)
    return [out]


def frames(p):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vf", "fps=1", "-q:v", "2", f"{td}/%04d.jpg"], check=True)
        outs, last = [], None
        for f in sorted(Path(td).glob("*.jpg")):
            im = Image.open(f).convert("RGB"); h = imagehash.phash(im)
            if last is not None and h - last <= 6: continue
            last = h; sec = int(f.stem) - 1
            out = DERIVED / f"{p.stem}-f{sec:03d}.jpg"; im.save(out, quality=95); outs.append(out)
        return outs


if __name__ == "__main__":
    DERIVED.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in INBOX.iterdir() if p.is_file() and not p.name.startswith("."))
    stems = {}
    for p in files: stems.setdefault(p.stem.lower(), []).append(p)
    rows = []
    for p in files:
        ext = p.suffix.lower()
        try:
            if ext in (".jpg", ".jpeg", ".png", ".webp"):
                rows.append(dict(source=p.name, kind="image", produced=p.name, note=""))
            elif ext in RAW:
                t = twin_of(p, stems)
                if t: rows.append(dict(source=p.name, kind="raw", produced="", note=f"covered by jpg twin {t.name}"))
                else: rows += [dict(source=p.name, kind="raw", produced=o.name, note="developed, no jpg twin") for o in dev_raw(p)]
            elif ext in HEIC:
                rows += [dict(source=p.name, kind="heic", produced=o.name, note="converted") for o in dev_heic(p)]
            elif ext in VIDEO:
                outs = frames(p)
                rows += [dict(source=p.name, kind="video", produced=o.name, note="frame, 1 fps, near-identical dropped") for o in outs] or \
                        [dict(source=p.name, kind="video", produced="", note="no frames")]
            else:
                rows.append(dict(source=p.name, kind="other", produced="", note=f"unsupported type {ext}"))
        except Exception as e:
            rows.append(dict(source=p.name, kind=ext.strip("."), produced="", note=f"ingest failed: {str(e)[:100]}"))
    with open(DATA / "manifest/sources.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["source", "kind", "produced", "note"]); w.writeheader(); w.writerows(rows)
    import collections as C
    print(f"{len(files)} source files -> {sum(1 for r in rows if r['produced'])} working images")
    for k, n in C.Counter((r["kind"], "produced" if r["produced"] else r["note"].split(" ")[0]) for r in rows).most_common(): print(" ", k, n)

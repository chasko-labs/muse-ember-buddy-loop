#!/usr/bin/env python3
"""Split the pictures under an images directory into balanced shards.
usage: python3 partition.py [--images ./images] [--shards 16]   (env IMAGES, SHARDS)
writes runs/manifest.json as {"0": [ids], "1": [ids], ...}; an id is the path relative to the images directory."""
import argparse, json, os
from pathlib import Path

EXT = {".png", ".jpg", ".jpeg", ".webp"}

def list_ids(images):
    root = Path(images)
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.suffix.lower() in EXT)

def split(ids, n):
    base, rem = divmod(len(ids), n)
    out, start = {}, 0
    for i in range(n):
        size = base + (1 if i < rem else 0)
        out[str(i)] = ids[start:start + size]
        start += size
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=os.environ.get("IMAGES", "./images"))
    ap.add_argument("--shards", type=int, default=int(os.environ.get("SHARDS", "16")))
    a = ap.parse_args()
    ids = list_ids(a.images)
    if not ids:
        raise SystemExit(f"no pictures found under {a.images}")
    manifest = split(ids, a.shards)
    os.makedirs("runs", exist_ok=True)
    with open("runs/manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"total={len(ids)} shards={a.shards} sizes={[len(v) for v in manifest.values()]}")

if __name__ == "__main__":
    main()

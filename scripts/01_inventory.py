"""stage 1: manifest of every photo: hash, size, exif date, blur score, perceptual hash, 512px thumb.
no network. writes data/manifest/inventory.csv and data/thumbs/<stem>.jpg. exif gps is never copied."""
import csv, hashlib
from multiprocessing import Pool
import cv2, imagehash
from PIL import Image, ImageOps
from common import *

def one(p):
    try:
        im = Image.open(p); exif = im.getexif()
        taken = exif.get(36867) or exif.get(306) or ""
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        g = im.copy(); g.thumbnail((1024, 1024))
        import numpy as np
        blur = cv2.Laplacian(cv2.cvtColor(np.array(g), cv2.COLOR_RGB2GRAY), cv2.CV_64F).var()
        ph = str(imagehash.phash(im))
        t = im.copy(); t.thumbnail((512, 512)); t.save(THUMBS / (p.stem + ".jpg"), quality=85)
        return dict(file=p.name, sha1=hashlib.sha1(p.read_bytes()).hexdigest()[:12], w=w, h=h,
                    taken=taken, blur=round(blur, 1), phash=ph, ok=1)
    except Exception as e:
        return dict(file=p.name, ok=0, taken=str(e)[:80])

if __name__ == "__main__":
    THUMBS.mkdir(parents=True, exist_ok=True); (DATA / "manifest").mkdir(parents=True, exist_ok=True)
    files = [src_path(n) for n in working_images()]   # inbox images + derived raws, heic, video frames (00_ingest)
    with Pool(8) as pool: rows = pool.map(one, files, chunksize=8)
    # near-duplicate clusters: phash hamming <= 6, greedy
    good = [r for r in rows if r["ok"]]; hs = [imagehash.hex_to_hash(r["phash"]) for r in good]
    cl = {}
    for i, r in enumerate(good):
        r["dup_of"] = ""
        for j in range(i):
            if good[j]["dup_of"] == "" and hs[i] - hs[j] <= 6: r["dup_of"] = good[j]["file"]; break
    cols = ["file", "sha1", "w", "h", "taken", "blur", "phash", "dup_of", "ok"]
    with open(DATA / "manifest/inventory.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, cols, extrasaction="ignore"); wr.writeheader(); wr.writerows(rows)
    print(f"{len(files)} files, {len(good)} readable, {sum(1 for r in good if r['dup_of'])} near-duplicates, "
          f"{sum(1 for r in good if r['blur']<60)} soft (blur<60)")

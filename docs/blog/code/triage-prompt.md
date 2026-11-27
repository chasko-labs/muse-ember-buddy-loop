# triage: 8 photos per Ember request, 2 reference crops first

from `scripts/02_triage.py`

```python
PROMPT = """You triage photos for a LoRA dataset of ONE cat, Buddy: a white cat with a dark brown/black mackerel
tabby cap and saddle, white inverted-V blaze, pink nose, white chest/belly/legs/paws, long black-ringed tail.
The first 2 images are reference crops of Buddy (not part of the batch). Then come {n} photos, each preceded by
a text label 'PHOTO <k>'. For each photo return one JSON object. Reply with ONLY a JSON array of {n} objects:
{{"k": int, "buddy": bool (Buddy is clearly in the photo), "other_cats": int (cats that are not Buddy),
"people": bool, "view": "front|three_quarter|profile|back|top_down|face_closeup|tail_closeup|none",
"pose": "sitting|lying|standing|walking|crouching|climbing|other|none",
"full_body": bool, "ears_cut": bool, "tail_cut": bool, "occluded": bool, "gear": "none|collar|harness|other",
"setting": "indoor|outdoor", "bbox": [x0,y0,x1,y1] of Buddy in 0-1 coordinates or null,
"other_bboxes": [[x0,y0,x1,y1],...] for every other animal (cats and dogs), "people_bboxes": [[x0,y0,x1,y1],...] for every person or body part, "usable": bool, "why": short string}}"""

def run(batch, ref):
    parts = [{"type": "text", "text": PROMPT.format(n=len(batch))}] + ref
    for k, name in enumerate(batch, 1):
        parts.append({"type": "text", "text": f"PHOTO {k}"})
        parts.append(img_part(jpeg_b64(Image.open(THUMBS / (Path(name).stem + ".jpg")), 512)))
    try:
        res = ember_json(parts, list(batch))
        return [dict(r, file=batch[r["k"] - 1]) for r in res if 1 <= r.get("k", 0) <= len(batch)]
    except Exception as e:
        return [dict(file=n, error=str(e)[:120]) for n in batch]
```

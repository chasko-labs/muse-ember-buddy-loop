# the checkpoint judge prompt: scorecard, anatomy, age, lettering

from `scripts/06_score_checkpoints.py`

```python
BLOCKING = {1, 5, 6}

PROMPT = """You judge whether an illustrated cat is Buddy. First 2 images: reference photos of Buddy. Then {n} renders
from one LoRA checkpoint (drawn or photographic; judge the markings, not the art style), each preceded by 'RENDER <k>'. Scorecard:
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, pale yellow-green eyes
3 dark brown/black tabby cap and black M on forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only
5 white chest, belly, all four legs and paws
6 charcoal tail with black rings and a solid black tip, natural length (about as long as the body, not longer)
7 short coat, medium slim long body, large upright ears, reads as a grown adult cat (Buddy is 13), not a kitten
Be strict: a point passes only if it is visible and correct. Also count anatomy: number of cats or cat bodies,
number of tails, any extra or missing legs. Reply ONLY a JSON array of {n} objects:
{{"k": int, "pass": [ints that pass], "fail": [ints that fail or are not visible], "full_body": bool,
"cats": int, "tails": int, "tail_too_long": bool, "age": "kitten|young|adult|senior", "extra_limbs": bool, "gear": "none|collar|harness|hat|clothing|other",
"style": "illustration|photo|3d", "lettering": bool (any text, letters, watermark or signature in the image),
"artifacts": short string or "none", "note": short}}"""
```

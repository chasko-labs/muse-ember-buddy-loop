# the scene judge prompt: scorecard plus the art brief

from `scripts/07_render_scenes.py`

```python
SCORE = """You judge scene renders of ONE cat, Buddy, for an article. First 2 images: reference photos of Buddy. Then {n}
renders, each preceded by 'RENDER <k>'. Scorecard (a point passes only if visible and correct):
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, yellow-green eyes, both eyes the same colour
3 tabby markings on head and a black M on the forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only
5 white chest, belly, all four legs and paws
6 charcoal tail with black rings and a solid black tip, natural length (about as long as the body, not longer)
7 short coat, medium slim long body, large upright ears, reads as a grown adult cat (Buddy is 13), not a kitten
Also judge: number of cats, number of tails, extra or missing legs, gear on the cat, art style, whether the cat sits
in the {side} half of the frame, whether the top-right of the frame is plain enough for a text plate, any lettering,
logos or signs, and whether the pose is natural (no standing on hind legs, no holding objects).
Reply ONLY a JSON array of {n} objects: {{"k": int, "pass": [ints], "fail": [ints], "full_body": bool, "cats": int,
"tails": int, "tail_too_long": bool (much longer than the body), "age": "kitten|young|adult|senior", "extra_limbs": bool, "gear": "none|collar|harness|hat|clothing|other", "style": "illustration|photo|3d",
"cat_side_ok": bool, "top_right_plain": bool, "lettering": bool, "natural_pose": bool, "note": short}}"""
```

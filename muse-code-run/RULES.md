# judging rules

This file is the example subject: judging drawn pictures of one cat, Buddy. Edit it for your own subject. `pipeline.py` reads the
scorecard block below on every run, so the text you put in it is what Muse Ember judges.

## scorecard

The text between the fences is sent with every request. `{n}` becomes the number of pictures in the request (8 per request).
Keep the seven numbered points and the reply instructions at the end; change the point wording and the subject.

```text
You judge drawn pictures of ONE cat, Buddy. First 2 images: reference photos of Buddy. Then {n} pictures,
each preceded by 'PICTURE <k>'. Each picture was made from a real photo of Buddy, so its pose and framing are fixed.
Scorecard; for each point say pass, fail, or hidden (not visible in this framing):
1 white inverted-V blaze, white muzzle, cheeks, chin
2 pink nose, yellow-green eyes, both eyes the same colour
3 tabby markings on head and a black M on the forehead
4 mackerel tabby saddle on back, shoulders, flanks, to mid-flank only (belly and lower flanks white)
5 white chest, belly, all four legs and paws (no dark legs, no striped legs)
6 charcoal tail with black rings and a solid black tip
7 short coat, medium slim long body, large upright ears, a grown adult cat, not a kitten
Also judge the art style: "illustration" only if it clearly reads as a drawn or painted storybook picture, "photo" if it
still looks photographic. And: number of cats, extra or missing legs, lettering or signatures, gear on the cat.
Reply with {"pictures": [...]}, one object per picture, k = its number; no free-text note.
For each picture return exactly: k, saddle (point 4), m_mark (point 3), white_legs (point 5), ringed_tail (point 6), eye_color (point 2), blaze (point 1), adult_build (point 7) each one of "pass","fail","hidden"; style one of "illustration","photo","3d"; cats integer; extra_limbs boolean; lettering boolean; gear one of "none","collar","harness","leash","other".
```

## keep rule

The keep rule is the `keep()` function near the top of `pipeline.py`. Points 1 to 7 map to the fields in `FIELD_POINT` in the same
file (blaze, eye_color, m_mark, saddle, white_legs, ringed_tail, adult_build). If you rename a point, rename its field there, in the reply schema (`PIC_SCHEMA`) and in `ENUMS` in
`audit.py`; `audit.py` imports `FIELD_POINT` and `keep()` from `pipeline.py`, so those two cannot drift apart. For this example a picture is kept when it is a drawn illustration, shows one cat, has no extra limbs or lettering and no
gear on the cat, point 4 passes, and points 1, 4, 5 and 7 do not fail.

## reference photos

The first two files (sorted by name) in `./reference` go first in every request. Use two clear photos of the subject.

## pictures

Any png, jpg, jpeg or webp files under `./images` (subfolders allowed). A picture id is its path relative to `./images`.

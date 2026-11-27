# buddy standard

the template for every image of buddy, any post, any surface. referenced from BRAND.md §9. roles that use it: `brand/ART-ROSTER.md`

source: 24 photos of buddy (bryan, 2021-2026). originals live in `src/` (gitignored: phone exif can carry location). everything committed here is a crop with exif stripped

## files

| file                                  | what                                                                                                                  |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `BUDDY.md`                            | this standard: anchors, gear policy, prompt block, negatives, review gate                                             |
| `buddy-ref-sheet.jpg`                 | labeled crops, one per anchor; the critic compares against it                                                         |
| `ip/cat-front.png`, `ip/cat-side.png` | ip-adapter references: buddy only, background removed to flat #808080                                                 |
| `buddy-workflow-api.json`             | comfyui api workflow template with placeholders (scene, gear, seed, size, guide, mask)                                |
| `render_buddy.py`                     | fills the template, uploads refs and guides, renders, fetches, writes sidecars and a contact sheet from files on disk |

## buddy (bryan's spec, 2026-11-24, canonical)

Buddy canonical v1.0 — Prompt Round 35 — Illustrious XL v2.0 (img2img from reference, denoise 0.55, approved by Bryan 2026-11-25)

Medium-sized adult domestic shorthair, bicolor tabby and white. A white cat wearing a dark brown and black mackerel tabby saddle and cap.

### build and coat

Medium, slim to medium, long body. Short, smooth, close-lying fur. No fluffy ruff, no long chest fur. Tabby is dark brown and black, with thin black mackerel stripes. Grey-brown in shade, warm brown in sun. Not orange, not ginger, not golden tan as a base. White is pure white, not cream.

### head and face

- Head is rounded and medium. Ears are large, upright, and set slightly wide, with pointed tips. Ear backs are tabby brown-black with dark stripes. Inner ears are pale pink
- Forehead has a crisp black M, with dark tabby lines running back from the outer eye corners. The tabby cap runs from the brow back over the skull and down over the top of the ears
- Eyes are large, round, and pale yellow-green, set wide. Dark tabby patches frame the eyes and give a dark eyeliner rim around the outer sockets
- Nose is solid pink, medium sized, with no dark rim. It sits at the bottom of the white blaze
- Face blaze is a wide white inverted V. It starts at the nose, rises up the muzzle between the eyes, and its point stops below the M on the forehead
- Muzzle, cheeks, chin, and whisker pads are white. Whiskers are long and white. The face is mostly white below the eyes, with dark tabby only above the eyes and around the outer eye sockets

### neck, chest, and belly

White from the chin straight down. Full white bib and chest, not a small tuft. Belly is all white.

### back, shoulders, and sides

The saddle covers the back, shoulders, and flanks. Thin black vertical mackerel stripes. Tabby runs down the sides to about mid-flank. The boundary runs roughly from behind the elbow to the front of the hip. Below that line is white. The tabby does not extend down to the belly, and the white does not extend up over the back.

### legs and paws

- Front legs are white from shoulder to toe, with no stripes. Paws are white, toe beans are pink
- Hind legs are tabby only on the top and outside of the thigh. From the belly line down they are white, with white feet

### tail

Long, medium thickness, charcoal with black rings along its length and a solid black tip. No white tip, no white tail.

### accessories

- Indoors: blue collar, no bell
- Outdoors: red and black buffalo plaid harness, black trim, vest style
- A scene sheet may name other gear; named gear replaces the default. Gear never hides the blaze, bib or white legs
- Character sheets: no accessories

### scorecard (the critic scores all seven; any one missing or flipped = not buddy)

| #   | anchor                                                                                   |
| --- | ---------------------------------------------------------------------------------------- |
| 1   | white inverted V blaze, white muzzle, cheeks, and chin                                   |
| 2   | pink nose, pale yellow-green eyes                                                        |
| 3   | dark brown and black tabby cap and M on the forehead                                     |
| 4   | dark brown and black tabby saddle on back, shoulders, and flanks, down to mid-flank only |
| 5   | white chest, belly, and all four legs and paws                                           |
| 6   | long ringed tail with a solid black tip                                                  |
| 7   | short coat, medium slim long body, large upright ears                                    |

### model drift seen so far (reject on sight)

| render       | drift                                                                                                                                         |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
| pass 2       | orange tabby                                                                                                                                  |
| pass 3 cover | photo pasted on grey, extra legs, fused second body                                                                                           |
| pass 4a      | striped legs, small bib, dark face, tan coat, white tail tip                                                                                  |
| pass 4b      | all-white back, flanks and tail; collar with pendant; roses                                                                                   |
| pass 4c      | dark face with small white chin, striped front legs, narrow chest patch, tabby over whole flanks, tail unclear, long fluffy fur, stocky build |

lesson: text prompts alone do not place markings. the marking layout has to come from an image (color-block guide), not from weights

## lighting is not fur color

scene light tints the image, never the coat. the tabby stays dark brown and black and white stays white under neon, firelight or dusk. prompts state coat colors as facts and the light as a separate clause (`cyan neon rim light on a dark brown and black tabby and white cat`). a colored cast on the white is fine; white turning tan, or the tabby turning cool grey, orange or ginger, fails

## prompt block (verbatim, after the scene clause)

```
Buddy, an adult bicolor tabby and white cat: a white cat wearing a dark brown and black mackerel tabby saddle and cap, short smooth close-lying fur, tabby dark brown and black (grey-brown in shade, warm brown in sun, not orange, not ginger, not cool grey) with thin black vertical mackerel stripes on the back, shoulders and flanks down to mid-flank, a crisp black M on the forehead, tabby cap running over the top of the ears; white lower face (white muzzle, chin, cheeks and whisker pads) with a wide white blaze rising between the eyes in an inverted V; solid pink nose; pale yellow-green eyes; full white bib, chest, throat and belly; white front legs and paws with no stripes; hind legs tabby only on the top and outside of the thigh, white from the belly line down; long charcoal tail with black rings and a solid black tip; large upright ears; medium-slim long body with a loose primordial pouch on the belly; exactly one tail
```

default outdoor gear clause:

```
wearing a fabric vest harness across his shoulders and upper back in red and black buffalo check plaid with solid black piping on the edges
```

negative add-on (after BRAND §7 negatives and the post's bans):

```
orange cat, ginger, golden tan, cream, calico, tuxedo cat, long fur, fluffy, fluffy ruff, stocky, solid white face, dark paws, tabby legs, blue eyes, amber eyes, black nose, kitten, chubby, two tails, extra tail, extra limbs, multiple cats, bell, collar bell, strap harness, leash
```

prompt order: scene clause first, then the prompt block, then the gear clause. the scene comes first because a cat-first prompt with image conditioning drags the reference photo's room into the render

## conditioning (how the template holds him steady)

- ip-adapter plus sdxl vit-h with clip-vision vit-h, references `ip/cat-front.png` + `ip/cat-side.png`, weight 0.45-0.6, end_at 0.7, attention mask limited to buddy's zone in the scene sheet
- references must be cat-only on flat grey. full photos leak their rooms: bands-v3 rounds r1-r3 (2026-11-24) rendered rock caves for an outdoor dawn scene because the refs carried indoor backgrounds
- layout comes from a controlnet union guide drawn in PIL (buddy zone, horizon, inset calm zone), strength 0.35-0.5, end 0.6: it places shapes, never details
- record weights, masks and guides in every sidecar

## review gate

- the generator never scores its own renders. the critic scores every candidate at full resolution against each anchor row above plus the scene sheet, pass or fail per row, in `SCORES-<id>.md`
- a candidate ships only with every anchor row passing; the art director picks among passing candidates
- the compositor's plate never covers buddy; the critic-confirmed buddy box is the assert input
- every render is retained as reference (renders are never deleted)

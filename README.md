# Ember trains Buddy

Contributor rules and the command list: [CONTRIBUTING.md](CONTRIBUTING.md).

![Nine article scenes drawn with Buddy LoRA v0.5 on Illustrious XL v2.0, scored by Ember](docs/img/scenes-illustrious-xl-v2.0-picks.jpg)

Buddy is my cat, and he's 13. Ask an image model for him twice and you get two different cats. This repo turns his camera roll, all 1001 files of it, into LoRAs that draw the same cat every time: one drawn on Illustrious XL v2.0 and one photographic on SDXL Base 1.0. Muse Ember does all the repeated work:

- triages every photo
- boxes every other animal and person
- scores every crop
- reads every image for stray text
- writes every caption
- judges every training checkpoint and every scene render

Built for the Meta Muse Ember hackathon on the pattern in Meta's [Muse Ember photo-library cookbook](https://dev.meta.ai/docs/cookbook/muse-ember): plan once, then fan out Ember at 8 photos per request, 512 px and minimal reasoning. What we learned along the way is in [docs/LESSONS.md](docs/LESSONS.md). Every Ember call is in [docs/TRACE.md](docs/TRACE.md), and the screenshots, code samples and figures for the write-up are in [docs/blog/](docs/blog/README.md).

## the pipeline

```mermaid
flowchart LR
  A[1001 files<br/>photos, raws, heic, video] --> B[00 ingest<br/>969 working images]
  B --> C[02 triage<br/>Ember: is it Buddy?<br/>boxes for others]
  C --> D[03 treat<br/>crop others out<br/>lift dark crops]
  D --> E[03b score<br/>Ember: 7 points]
  E --> F[04 dataset<br/>gates, pose repeats]
  F --> G[05 caption + text scan<br/>Ember]
  G --> H1[train drawn<br/>Illustrious + reg set]
  G --> H2[train photo<br/>SDXL Base]
  H1 --> I[Ember scores<br/>every epoch]
  H2 --> I
  I --> J[07 scenes<br/>Ember scores the brief]
  J --> K[local ComfyUI<br/>named LoRAs]
```

## where every photo went

![The photo ledger](docs/blog/screenshots/02-ledger.png)

`scripts/ledger.py` writes one row per working image with the furthest stage it reached and why it stopped. The script fails if any of the 1001 source files has no row.

- **Ingest:** the 9 raw files with no JPG twin are developed, the HEIC is converted, and the 17 videos give 76 frames. The other 91 raws are covered by their JPG twins.
- **Treatment:** crops every photo where Ember found Buddy. When another animal's box touches his, the crop trims away from it.
- **Exclusions:** 34 photos stay out because another animal or a person overlaps Buddy. There is no inpainting, since `RENDER-NAMING.md` reserves that method.
- **Exposure:** 66 dark crops are exposure-lifted and rescored.

The training set is 572 photos, up from 25 in run 2.

## the words matter

![Word test on base Illustrious XL v2.0](docs/blog/images/word-test.jpg)

Before any word went into a caption, it was tested as a Prompt Round on the base model. On Illustrious, `brown tabby` draws a ginger cat, 3 of 3 times. The base model's default cat reads as a kitten. Only `mature cat, slim body, dark brown and black tabby and white cat` read as an adult with Buddy's coat on every seed. Ember also read every training image for text and found 56 photos carrying logos, team jerseys and screens. Those taught the model to paint letters, so they're out.

![Ember's text scan](docs/blog/images/text-scan.jpg)

## the cat

The scorecard comes from [docs/BUDDY.md](docs/BUDDY.md). Ember scores every crop, checkpoint sample and scene render against it. Separately, it checks anatomy (one cat, one tail of natural length, four legs), age (adult, not a kitten), lettering and gear.

| #   | anchor                                                                 |
| --- | ---------------------------------------------------------------------- |
| 1   | white inverted-V blaze, white muzzle, cheeks and chin                  |
| 2   | pink nose, yellow-green eyes, both the same colour                     |
| 3   | tabby markings on head and a crisp black M                             |
| 4   | mackerel tabby saddle on back, shoulders and flanks, to mid-flank only |
| 5   | white chest, belly, all four legs and paws                             |
| 6   | charcoal tail, black rings, solid black tip, natural length            |
| 7   | short coat, slim long body, large upright ears, reads as an adult      |

## train: two styles, four LoRAs

| LoRA            | base                | data                     | trigger     | best epoch, mean score | style                                                        |
| --------------- | ------------------- | ------------------------ | ----------- | ---------------------- | ------------------------------------------------------------ |
| Buddy LoRA v0.3 | Illustrious XL v2.0 | 628 photos               | `buddy_cat` | epoch 8, 5.5           | mostly photo, despite `storybook illustration` in the prompt |
| Buddy LoRA v0.4 | Illustrious XL v2.0 | 572 + 140 regularization | `buddy_cat` | stopped at epoch 1     | drawn, with "Buddy cat" signed on 4 of 4 samples             |
| Buddy LoRA v0.5 | Illustrious XL v2.0 | 572 + 140 regularization | `ohwx cat`  | epoch 6, 4.25          | drawn, 36 of 36 scenes                                       |
| Buddy LoRA v0.2 | SDXL Base 1.0       | 572 photos               | `buddy_cat` | epoch 5, 6.25          | photo                                                        |

![Buddy LoRA v0.4 signing its renders](docs/blog/images/lettering.jpg)

Every caption says `photo`, but with no negative prompt that tag can't separate style from cat, so v0.3 learned the photo look. The regularization set is 140 storybook cats drawn by the base model itself, with no trigger word, and kohya trains against them so the drawn style survives. On Illustrious, which learned from tagged drawn art, `buddy_cat` reads as an artist's handle, and v0.4 signed its work. v0.5 uses the rare token `ohwx`, and lettering in the scene renders dropped from 20 of 36 to 5 of 36. The cost is likeness: the regularization set pulls the drawn Buddy toward a generic cat, and v0.5's best mean is 4.25 against v0.3's 5.5.

|                                                                                      |                                                                                     |
| ------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------- |
| ![v0.5 epochs](docs/blog/images/progression-buddy-lora-illustrious-xl-v2.0-v0.5.jpg) | ![SDXL v0.2 epochs](docs/blog/images/progression-buddy-lora-sdxl-base-1.0-v0.2.jpg) |

## the scenes

Nine scenes for a SteamOS article from the scene team's concept sheet, at 4 seeds each. Every prompt is counted at under 75 CLIP tokens before rendering, the negative is empty, and the LoRA runs at 0.8. Each round has a `record.md` per `RENDER-NAMING.md` under [renders/txt2img+lora/](renders/txt2img+lora/).

![SDXL Base 1.0 scene picks](docs/img/scenes-sdxl-base-1.0-picks.jpg)

| rounds                         | LoRA              | style                  | lettering | gear         | picks at 7/7     |
| ------------------------------ | ----------------- | ---------------------- | --------- | ------------ | ---------------- |
| LoRA Rounds 1-9, Illustrious   | v0.5, `ohwx cat`  | illustration 36 of 36  | 5 of 36   | none on 35   | 0 of 9, best 6/7 |
| LoRA Rounds 10-18, Illustrious | v0.3, `buddy_cat` | illustration 19, 3d 17 | 20 of 36  | none on 33   | 1 of 9           |
| LoRA Rounds 1-9, SDXL Base     | v0.2, `buddy_cat` | photo and 3d           | 4 of 36   | collar on 19 | 6 of 9           |

None of these LoRAs is locked. SDXL v0.2 comes closest to Buddy, and v0.5 is the drawn style the article wants.

## where it ran

Training and rendering ran on rented AWS GPUs. From here on, launches use spot instances, and `train/gpu_spot.py` logs every attempt to `docs/gpu-launch-log.tsv`: price, capacity, seconds until the instance is running, and seconds until AWS Systems Manager (SSM) can run commands on it. That file names hosts, so it is not published; the [launch columns without hosts](docs/blog/screenshots/06-launch-log.txt) are. Here is how 2026-11-25 went:

- **On-demand:** the g6.xlarge GPU instance was sold out in both subnets.
- **Spot:** the first sweep found nothing available anywhere. Three minutes later, a g5.xlarge spot instance opened up in us-west-2b at $0.87 an hour, against $1.006 on-demand. It was running in 12 seconds and taking commands through SSM 23 seconds after launch.

![GPU launch log](docs/blog/screenshots/06-launch-log.png)

## pick it up

A new session starts at [HANDOFF.md](HANDOFF.md): sign-in, the environment, the data sync, and `train/run_v06.sh` to train the next LoRA on a spot GPU.

## run it

```bash
python3 -m venv .venv && .venv/bin/pip install pillow opencv-python-headless imagehash numpy safetensors rawpy pillow-heif transformers boto3
# photos go in workspace/Photos/Inbox (never committed)
export MODEL_API_BASE=https://api.meta.ai/v1 EMBER_MODEL=muse-ember-1.0 MODEL_API_KEY=... RUN_ID=run-4
python3 scripts/00_ingest.py && python3 scripts/01_inventory.py
python3 scripts/02_triage.py --workers 8
python3 scripts/03_treat.py && python3 scripts/03b_score.py && python3 scripts/03c_lift.py && python3 scripts/03b_score.py
python3 scripts/04_build_dataset.py buddy-photo-v3 && python3 scripts/05_caption.py buddy-photo-v3 && python3 scripts/05b_dataset_v4.py
python3 scripts/check_trace.py "$RUN_ID" && python3 scripts/ledger.py
```

Training uses [kohya-ss/sd-scripts](https://github.com/kohya-ss/sd-scripts) with `config/run5-illustrious-xl-v2.0.toml` or `config/run4-sdxl-base-1.0.toml`. `train/host_setup.sh` installs it with the pins that work. `train/watch.sh` has Ember score each epoch, and `train/handoff_run3.sh` moves checkpoints through S3. `scripts/07_render_scenes.py` renders and scores a scene batch on ComfyUI, and `scripts/blog_assets.py` rebuilds every screenshot and figure from the real outputs.

## checks before a push

The repo has a pre-push gate in `scripts/hooks/pre-push`: the ledger scan (`scripts/check_ledger.py`), then the unit tests, then the Muse Code run tests when that folder is present. There is no hosted CI, so this is the gate. Turn it on once per clone:

```bash
git config core.hooksPath scripts/hooks
```

The scans always check for host paths, account-number-shaped digits, key shapes and camera-roll file names. To also check for names that are private to you, put one regular expression per line in a file kept outside the repo and point `LEAK_DENYLIST_FILE` at it (`export LEAK_DENYLIST_FILE=/path/to/denylist.txt`). The scans use it when it is set, and say so when it is not. Never commit that file. The run windows that give old trace rows their run id are in [docs/run-windows.md](docs/run-windows.md).

## privacy

Phone photos carry GPS in their exif. Original photos never leave the machine and are never committed. Everything in `docs/` is built from exif-free crops and renders, and `scripts/archive.sh` refuses to upload any image that still has exif.

infrastructure values are replaced with placeholders in this public snapshot; set the env vars listed in train/env.sh (SPOT_PROFILE for the spot launch)

## the happy ending

![Buddy faces the gatekeeper](docs/img/victory-boss-gk-7.jpg)

the boss scene: a faceless machine sentinel rises from the console, and one cat stands in front of it. generated on muse-image-1.0 from one cleaned reference and the documented backplate, with no compositing. eight scenes, one cat, no collars, no text, no second animals.

![the eight scenes](docs/img/victory-scenes.jpg)

the pipeline made him consistent. the fleet made the set.

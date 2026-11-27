# ember trains buddy

Write-up for the Meta Muse Ember hackathon. Target: Scale the Real World. Every number comes from a source file in this repo. All work is new and inside the Nov 23 to Dec 2 hackathon window.

## the problem

Buddy is a 13-year-old cat, white with a dark brown and black tabby saddle. Ask an image model for him twice and you get two different cats. Prompting alone reached 5 of 7 on his scorecard after 21 rounds. It never got his white legs or his ringed tail.

The fix is a LoRA trained on photos of Buddy. The hard part is the photo library: 1001 files from a phone camera roll, including raws, a HEIC, 17 videos, bursts, blurry shots, and frames where Buddy shares the scene with another cat, a dog or a person.

Sorting that by hand is slow, repetitive work. That is what Muse Ember does: it judges at scale, and its judgment decides what trains.

## what the cookbooks teach

Meta's cookbooks demonstrate the Wonder/Ember pairing: Muse Wonder plans, and Muse Ember does the repeated work. The photo-library cookbook runs 16 parallel Ember workers, each on a shard, 8 photos per request, 512 px, minimal reasoning effort. Every stage has a deterministic gate: a check script that fails unless each photo has a traced call behind it.

Cookbooks: https://dev.meta.ai/docs/cookbook/organize-photos-with-subagents and https://dev.meta.ai/docs/cookbook/python-to-rust

This entry applies that pattern:

| cookbook element              | how this entry uses it                                                                                                                          |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| planner/worker pairing        | Muse Wonder dispatches partition and audit scripts; 16 Muse Ember workers run the pipeline on shards                                            |
| 16-way partition              | the prompt asks for 16 Ember subagents, each on one shard of the 1752-image restyle set                                                         |
| deterministic gates           | `audit.py` checks that every id appears exactly once, schema valid, no errors; `check_trace.py` fails unless every file has a traced Ember call |
| minimal prompts, small images | earlier runs used 512 px, 8 per request, minimal effort; the restyle judging runs at 768 px, 4 per request, high effort, with a JSON schema     |
| cost split                    | Ember pipeline API is cheap; Wonder orchestration is the expensive part                                                                         |
| `--agents` parameter          | takes an object of `{name: {description, model, effort, maxTurns, prompt}}`; an array is rejected                                               |

## the closed loop

Muse Ember is the judge and the reward signal in a LoRA training loop:

1. **curate** — Ember triages every photo, boxes other animals and people, and scores every crop on a 7-point scorecard
2. **train** — the selected photos train a LoRA on an AWS GPU
3. **render** — ComfyUI renders the LoRA against scene prompts
4. **judge** — Ember scores each render against the same scorecard and the two Buddy reference photos
5. **restyle** — the best render restyles each training photo, and Ember judges which restyles keep likeness
6. **retrain** — the kept restyles join the next dataset, and the loop runs again

The LoRA improves when Ember's scores improve.

## the muse code run

On 2026-11-26 the cookbook pattern ran end to end. The recipe is in `muse-code-run/README.md`, and anyone can repeat it on their own pictures. The results of this run are in `muse-code-run/example-run/`.

Muse Wonder planned the run and wrote `partition.py` and `audit.py`. The pipeline script itself (`pipeline.py`) came from an earlier attempt. Sixteen Muse Ember workers judged the 1752-image restyle set in parallel.

### inputs

Two restyle folders from run 7, each with 876 PNGs and a JSON sidecar, and two reference photos of Buddy.

Rules: `RULES.md` with the scorecard text and the `keep()` logic

### commands

Install Muse Code:

```bash
curl -fsSL https://dev.meta.ai/install.sh | bash
```

The installer puts `muse` in `~/.local/bin` and adds that folder to your shell startup file. Your current shell does not see it yet, so run this once (or open a new terminal):

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Get the folder and set up Python (Pillow is the only dependency):

```bash
git clone https://github.com/chasko-labs/muse-ember-buddy-loop.git
cd muse-ember-buddy-loop/muse-code-run
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Set the Model API key. It only lives in the shell environment:

```bash
export META_API_KEY=<your key>
```

Put the pictures in `./images` and two reference photos in `./reference`:

```bash
mkdir -p images reference
cp /path/to/your/pictures/* images/
cp /path/to/photo-1.jpg /path/to/photo-2.jpg reference/
```

Run the 20-picture sample first. It calls only the Muse Ember API:

```bash
./run.sh sample
```

Run everything, with 16 Muse Ember workers:

```bash
SHARDS=16 ./run.sh full
```

Export the session and print the cost:

```bash
muse export --last --out trajectory.json
python3 usage.py
```

### result

- audit: **pass** (1752 of 1752 ids exactly once, schema valid, 0 errors)
- keeps: **191 of 1752** (d0.45: 70, d0.45-id: 121)
- model verification: 16 of 16 child session.jsonl files carry `model_id muse-ember-1.0`; root is `muse-wonder-1.0`

### cost

Wonder: 5 calls, $0.59

Ember children: 47 calls, $0.05

Ember pipeline api: 227 ok calls, $0.19

**total: $0.83**

Ember work priced at Wonder rates: $9.68 against $0.24 actual, about 40x

## results across all runs

| run   | LoRA version    | base                | best epoch | mean | style        |
| ----- | --------------- | ------------------- | ---------- | ---- | ------------ |
| run 3 | Buddy LoRA v0.3 | Illustrious XL v2.0 | 8          | 5.5  | mostly photo |
| run 3 | Buddy LoRA v0.5 | Illustrious XL v2.0 | 6          | 4.25 | drawn        |
| run 6 | Buddy LoRA v0.6 | Illustrious XL v2.0 | 1, 6       | 3.5  | illustration |
| run 7 | Buddy LoRA v0.7 | Illustrious XL v2.0 | 3, 4, 6    | 2.75 | drawn        |

v0.5, at 4.25, is the best drawn-style LoRA. v0.3 (5.5) and the SDXL photo track sit in a photo look, not the drawn style this article focuses on. v0.6 halved the regularization weight. It kept the drawn style but did not bring back likeness. v0.7 trained on the 91 Ember-kept restyles from the run-7 judge (768 px, 4 per request, high effort). The Muse Code judging run ran after training and has not fed training yet.

v0.7 has not improved likeness. The best epoch scores 2.75, below v0.6's 3.5 and v0.5's 4.25. The lesson: a larger keep set (191 from the Muse Code run, versus 91 from the run-7 judge) may train better, but simply adding Ember-judged restyles to the dataset does not guarantee improvement. The loop needs better keep logic, better epoch selection, or both.

### v0.7 epoch scores

| epoch | mean | min | n   | timestamp            |
| ----- | ---- | --- | --- | -------------------- |
| 1     | 2.0  | 0   | 4   | 2026-11-26T21:39:32Z |
| 2     | 2.0  | 1   | 4   | 2026-11-26T22:05:12Z |
| 3     | 2.75 | 2   | 4   | 2026-11-26T22:30:48Z |
| 4     | 2.75 | 1   | 4   | 2026-11-26T23:02:54Z |
| 5     | 2.0  | 1   | 4   | 2026-11-26T23:23:39Z |
| 6     | 2.75 | 1   | 4   | 2026-11-26T23:54:30Z |

## ember usage

| run            | calls     | failed | input tokens  | cached tokens | output tokens | cost usd  |
| -------------- | --------- | ------ | ------------- | ------------- | ------------- | --------- |
| run-2026-11-25 | 82        | 0      | 211,524       | 51,736        | 92,370        | 0.062     |
| run-2          | 179       | 14     | 471,407       | 94,658        | 222,468       | 0.149     |
| run-3          | 490       | 52     | 1,298,233     | 166,806       | 485,891       | 0.357     |
| run-6          | 12        | 0      | 23,634        | 0             | 6,603         | 0.006     |
| run-7          | 685       | 2      | 2,188,439     | 697,515       | 3,039,857     | 1.672     |
| **total**      | **1,448** | **68** | **4,193,237** | **1,010,715** | **3,847,189** | **2.246** |

1,516 traced Ember calls (ledger, including 68 failed attempts) plus the Muse Code run.

Source: `docs/TRACE.md`, generated from `trace/canonical/ember_calls.jsonl`.

## combined spend against the $10 cap

| measure                                         | usd      | share of $10 |
| ----------------------------------------------- | -------- | ------------ |
| Ember, all runs: ledger + Muse Code + cleanroom + demo live run | 2.52     | 25.2%        |
| Wonder: Muse Code + cleanroom + demo live run   | 0.97     | 9.7%         |
| first Muse Code attempt (dry runs + aborted)    | 1.49     | 14.9%        |
| **combined Meta spend**                         | **4.98** | **49.8%**    |

about $4.98 combined (docs/TRACE.md, whole entry and first-attempt table), by our token accounting; the Meta usage dashboard screenshot is the authority.

## agreement between the two Ember judges

The run-7 restyle set had two Ember judging passes with different configurations. The run-7 judge used 768 px, 4 per request, high effort. The Muse Code run used 512 px, 8 per request, minimal effort.

| measure          | value |
| ---------------- | ----- |
| both keep        | 60    |
| muse only        | 131   |
| run-7 judge only | 31    |
| precision        | 0.31  |
| recall           | 0.66  |

precision 0.31 and recall 0.66 agreement between the two Ember configurations, with no human ground truth. The 31 run-7 judge-only images and the 131 muse-only images are a finding: the disagreement is where the edge cases live.

## what was built during the window

43 commits counted in the private development repository before publication, between 2026-11-24 23:18Z and 2026-11-27 00:04Z. All inside the hackathon window.

| date       | commits | what                                                                                    |
| ---------- | ------- | --------------------------------------------------------------------------------------- |
| 2026-11-24 | 3       | scaffold, scripts 01-05, kohya config                                                   |
| 2026-11-25 | 22      | runs 1-6, spot capacity, LoRAs v0.3-v0.5, scored checkpoints, scene renders             |
| 2026-11-26 | 16      | run 7 restyle, Muse Code judging run, audit gate, canonical trace merge, v0.7 host jobs |
| 2026-11-27 | 2       | docs and writeup                                                                        |

Source: `git log --all --oneline --date-order` in the private development repo.

## lessons

| lesson                      | what happened                                                                                                                                                      | what changed                                                    |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| `subagent_wait` before read | Root exit does not wait for subagents: dry run 1 ended while both Ember children were still running. Tell Wonder to call subagent_wait, then subagent_read_result. | prompt-2 opens with "the plan is decided", then `subagent_wait` |
| `--agents` parameter        | --agents takes one JSON object keyed by agent name ({ember-worker: {description, model, effort, maxTurns, prompt}}), the same shape as the cookbook run.sh.        | `agents.py` prints the cookbook ember-worker definition         |
| prompt-cache ordering       | first 3 steps had 0 cached tokens, $0.13 each                                                                                                                      | reference crops lead every prompt so the prefix caches          |
| plan-decided first line     | Wonder costs $0.09 per step                                                                                                                                        | "the plan is decided" at the top cuts Wonder to 5 steps         |

Source: `docs/LESSONS.md`.

## demo video

Three minutes, 1920x1080, captions burned in. Hosted at https://bryanchasko.com/muse-ember-buddy-loop/ (page) and https://bryanchasko.com/muse-ember-buddy-loop/demo.mp4 (file). The same file is attached to the GitHub release `v1.0-submission`. The terminal segments are a live replay of `muse-code-run` on 24 picture-id images with `SHARDS=4`, about $0.31 by `usage.py`. The voiceover is eSpeak NG.

![cookbook pattern: Muse Wonder, 16 Muse Ember workers, audit](../media/01-pattern.webp)
![best mean score per LoRA](../media/02-score-curve.webp)
![whole entry spend](../media/03-spend.webp)
![Muse Ember against Muse Wonder cost](../media/04-cost-bars.webp)
![16-shard audit summary](../media/05-audit.webp)

Buddy scene renders, generated by the LoRAs (v0.5 drawn style first, v0.3 photo look last). Each was checked by hand; see [renders-check.md](../media/renders-check.md).

![Buddy scene 1, v0.5](../media/buddy-scene-01-v05.webp)
![Buddy scene 2, v0.5](../media/buddy-scene-02-v05.webp)
![Buddy scene 3, v0.5](../media/buddy-scene-03-v05.webp)
![Buddy scene 4, v0.5](../media/buddy-scene-04-v05.webp)
![Buddy scene 5, v0.5](../media/buddy-scene-05-v05.webp)
![Buddy scene 6, v0.5](../media/buddy-scene-06-v05.webp)
![Buddy scene 7, v0.3](../media/buddy-scene-07-v03.webp)
![Buddy scene 8, v0.3](../media/buddy-scene-08-v03.webp)

## links

- run results: `muse-code-run/example-run/` (audit, keep list, per-shard judgements, API usage)
- trace: `docs/TRACE.md` and `trace/canonical/ember_calls.jsonl`
- demo video: https://bryanchasko.com/muse-ember-buddy-loop/
- repo: `github.com/chasko-labs/muse-ember-buddy-loop`

# muse code run: judge a folder of pictures with Muse Wonder and Muse Ember

This is the judge stage of a LoRA training loop: it decides which generated pictures are good enough to train on. Muse Wonder (the planner) spawns one Muse Ember worker per shard. Each worker runs `pipeline.py` on its shard: 8 pictures per request at 512 px, minimal reasoning effort, a JSON schema reply. A deterministic `audit.py` then checks that every picture was judged exactly once. The example subject is Buddy, a cat, and the rules are in `RULES.md`. Change them for your own subject.

## prerequisites

- A Model API key. Open the Model API dashboard linked from https://dev.meta.ai/docs/authentication, log in, open the API keys tab, click Create API key, and copy the key when it is shown (it is shown once). Keys start with `LLM_`.
- Muse Code, logged in or with the key set. `muse login` signs in with your Meta account by approving a code in the browser. `META_API_KEY` in the environment always takes priority over that login, and this recipe needs `META_API_KEY` either way, because `pipeline.py` calls the Model API directly.
- `python3` (3.9 or newer), `bash`, and GNU `awk`, `sed`, `ps`, `kill` and `date`. The scripts are tested on Linux; on macOS install GNU coreutils or expect to adjust `watch.sh`.
- A few cents to a few dollars of Model API credit. The 1,752-picture run cost about $0.83; a 24-picture test about $0.11.

## recipe

Install Muse Code:

```bash
curl -fsSL https://dev.meta.ai/install.sh | bash
```

The installer puts `muse` in `~/.local/bin` and adds that folder to your shell startup file. Your current shell does not see it yet, so run this once (or open a new terminal):

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Get this folder and set up Python (Pillow is the only dependency):

```bash
git clone https://github.com/chasko-labs/muse-ember-buddy-loop.git
cd muse-ember-buddy-loop/muse-code-run
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Set your Model API key. It only lives in your shell environment:

```bash
export META_API_KEY=<your key>
```

Put your pictures in `./images` (png, jpg, jpeg or webp, subfolders allowed) and two reference photos of your subject in `./reference`:

```bash
mkdir -p images reference
cp /path/to/your/pictures/* images/
cp /path/to/photo-1.jpg /path/to/photo-2.jpg reference/
```

Edit `RULES.md` for your subject: the scorecard text between the `text` fences is what Muse Ember judges. The keep rule is `keep()` in `pipeline.py`, and `audit.py` imports that same function to check every stored `keep`. Change `RULES.md` and `keep()` together: the scorecard defines what each of the seven points means, and `keep()` decides which points and fields a keeper needs. A scorecard edited without `keep()` (or the other way round) still runs and still passes the audit, and keeps the wrong pictures.

Run the 20-picture sample first. It calls only the Muse Ember API, and `runs/out/sample.jsonl` holds one line per picture:

```bash
./run.sh sample
```

Run everything. `SHARDS` is the number of Muse Ember workers (default 16; a 24-picture test works with `SHARDS=2`):

```bash
SHARDS=16 ./run.sh full
```

`run.sh full` splits the pictures into shards, starts `muse exec` with Muse Wonder as the root agent and one Muse Ember subagent per shard, and runs `audit.py` when Muse exits. It prints `audit: PASS` when every picture was judged exactly once. A spend watcher (`watch.sh`) stops Muse and every pipeline worker it started (the whole process group) when the estimated cost passes `SPEND_STOP_USD` (default 1.40), when the run takes longer than `WALL_LIMIT_SECS` (default 5400), or when the meter fails `METER_FAIL_MAX` times in a row (default 5).

Export the session and print the cost:

```bash
muse export --last --out trajectory.json
python3 usage.py
```

## what you get

| file               | content                                                                                                                                                                 |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runs/out/*.jsonl` | one judgement per picture                                                                                                                                               |
| `keep-muse.txt`    | ids of the pictures that pass the keep rule                                                                                                                             |
| `SUMMARY.md`       | keep counts and per-point fail counts                                                                                                                                   |
| `runs/audit.txt`   | the audit result                                                                                                                                                        |
| `runs/api_usage/`  | token usage of every Muse Ember API call from `pipeline.py`; `reply_ok` is true when the reply parsed and covered every picture, and `audit.py` counts only those calls |
| `trajectory.json`  | the exported Muse session                                                                                                                                               |

`usage.py` prices the root and subagent model calls from the Muse session logs plus `runs/api_usage/`. It prints one line per model and a total.

## limits of the meter

The spend number is an estimate from token counts, not the bill. `usage.py` prices the `model_completed` events in the Muse session logs and the calls with usage (every billed 200, including unusable replies) in `runs/api_usage/` at the Standard mode rates in `usage.py` (https://dev.meta.ai/docs/pricing-rate-limits, read 2026-11-26). It does not price failed attempts, because they carry no token counts, so a run with many 429 retries is metered low if the provider bills them. It sees a model call only after the call completes, so a step in flight is not counted, and the watcher checks every 20 seconds, so a run can pass the limit by one step before it stops. If the session id cannot be found, or `usage.py` fails five times in a row, the watcher stops the run instead of running blind. The Model API dashboard is the bill.

## settings

| variable          | default                  | meaning                                               |
| ----------------- | ------------------------ | ----------------------------------------------------- |
| `META_API_KEY`    | none, required           | your Model API key                                    |
| `IMAGES`          | `./images`               | folder of pictures                                    |
| `REFERENCE`       | `./reference`            | folder with the two reference photos                  |
| `SHARDS`          | `16`                     | Muse Ember workers                                    |
| `MAX_STEPS`       | `30`                     | `--max-model-steps` for the Muse Wonder run           |
| `SPEND_STOP_USD`  | `1.40`                   | stop Muse when the estimated spend passes it          |
| `WALL_LIMIT_SECS` | `5400`                   | stop Muse after this many seconds                     |
| `METER_FAIL_MAX`  | `5`                      | stop Muse after this many failed meter reads in a row |
| `MODEL_API_BASE`  | `https://api.meta.ai/v1` | Model API base URL                                    |
| `EMBER_MODEL`     | `muse-ember-1.0`         | model id the workers and `pipeline.py` use            |

To start over, delete `runs/`. Re-running `./run.sh full` resumes: `pipeline.py` skips pictures already in `runs/out/`.

## files

| file                   | role                                                                                        |
| ---------------------- | ------------------------------------------------------------------------------------------- |
| `run.sh`               | `sample` and `full` entry points                                                            |
| `pipeline.py`          | judges a shard or the sample, retries failed calls, logs usage                              |
| `partition.py`         | splits `./images` into `SHARDS` shards (`runs/manifest.json`)                               |
| `prompt.md`            | the prompt Muse Wonder receives                                                             |
| `agents.py`            | the `ember-worker` subagent definition                                                      |
| `audit.py`             | deterministic gate                                                                          |
| `watch.sh`, `usage.py` | spend watcher and cost report                                                               |
| `tests/`               | unit tests; run `python3 -m pytest tests` (needs `pytest`, `shellcheck` for the shell test) |
| `RULES.md`             | scorecard and keep rule for the example subject                                             |
| `example-run/`         | results of the 1,752-picture run described in the write-up                                  |

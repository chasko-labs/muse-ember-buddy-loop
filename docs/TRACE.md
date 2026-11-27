# the Ember trace

Every call this project makes to Muse Ember is traced to `trace/ember_calls.jsonl` on the machine that made it, one JSON object per line, written and
fsynced before the call returns. A stage cannot finish without its trace: a failed trace write stops the run. That raw file holds the names
of camera-roll files, so it is not tracked by git. The published trace is the canonical ledger, `trace/canonical/ember_calls.jsonl`, in which every
photo name is replaced by a stable id (`photo-0001`, restyle variants keep their suffix: `photo-0001-s1798496667`); the map from names to ids is private.

## record schema

| field                 | meaning                                                                                                                                                                  |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ts`                  | UTC time of the call                                                                                                                                                     |
| `run`                 | run id (`run-2`, ...); run 1 records predate this field                                                                                                                  |
| `stage`               | pipeline script that made the call: `02_triage`, `03b_score`, `05_caption`, `06_score_checkpoints`                                                                       |
| `model`               | model id the API reported (`muse-ember-1.0` on every call so far)                                                                                                        |
| `params`              | request settings besides the messages: `reasoning_effort`, and when used `response_format` (the JSON schema), `prompt_cache_key`, `seed` (from 2026-11-25 23:20 UTC)     |
| `usage`               | the API's usage block as returned: `prompt_tokens`, `completion_tokens`, `total_tokens`, `completion_tokens_details.reasoning_tokens`, `prompt_tokens_details`           |
| `cost_usd`            | the call's cost at Standard-mode rates: $0.10 input, $0.004 cached input, $0.50 output per 1M tokens (from 23:20 UTC; `trace_report.py` prices older lines the same way) |
| `limits`              | `x-ratelimit-remaining-requests` and `-tokens` after the call                                                                                                            |
| `id`, `finish_reason` | the API's response id and why generation stopped                                                                                                                         |
| `secs`                | wall-clock latency of the successful attempt                                                                                                                             |
| `retries`             | failed attempts before it                                                                                                                                                |
| `images`              | images in the request, including the 2 Buddy reference crops on triage and scoring calls                                                                                 |
| `files`               | the photo, crop or render behind each `PHOTO k` / `RENDER k` label, in order (from 2026-11-25 07:50 UTC)                                                                 |
| `prompt`              | the instruction text sent, in full (before 23:20 UTC cut at 4000 characters; no earlier line reached it)                                                                 |
| `labels`              | the per-image labels sent                                                                                                                                                |
| `reply`               | Ember's reply text, in full                                                                                                                                              |
| `error`               | on failed attempts only: the error with the API's full error body, with `usage` null. 4xx other than 408/409/429 is not retried                                          |

Images are counted, not stored. Every image Ember saw is archived exif-free in
`s3://<bucket>/<run>/`, under the stage that sent it.

## totals

The totals below are generated from one canonical ledger, `trace/canonical/ember_calls.jsonl`. The ledger merges every
copy of the trace (the main clone, each worktree, and every `run-*/**/trace/ember_calls.jsonl` in s3), removes duplicates,
gives rows that lack a run id the run whose window in `docs/run-windows.md` holds their timestamp, replaces photo names with ids, and runs every line through `redact()`.
Prompts and replies stay in full.

```bash
PHOTO_ID_MAP=<private map file> python3 scripts/trace_merge.py --bucket <bucket> --profile <aws profile> --region <region>   # rebuild the canonical ledger (or set TRACE_S3_BUCKET, TRACE_AWS_PROFILE, TRACE_AWS_REGION; --no-s3 skips s3)
python3 scripts/check_ledger.py       # fails if the ledger holds a host path, account number, internal name, key shape or camera-roll name
python3 scripts/trace_report.py --md  # rewrite the generated block below
python3 scripts/trace_report.py run-2 # per stage for one run, from the live trace file
python3 scripts/check_trace.py run-2  # fails unless every manifest row has a traced call and no error rows
```

<!-- trace-report:begin -->

generated by `python3 scripts/trace_report.py --md` from `trace/canonical/ember_calls.jsonl` (1,516 unique rows, 2026-11-25T00:16:17Z to 2026-11-26T23:54:30Z). run 7 was still adding rows when this was built, so rebuild before quoting a total (`python3 scripts/trace_merge.py && python3 scripts/trace_report.py --md`)

cost is recomputed from each call's usage at $0.10 per 1M input tokens, $0.004 per 1M cached input tokens (https://dev.meta.ai/docs/pricing-rate-limits, read 2026-11-26) and $0.50 per 1M output tokens. output tokens include reasoning tokens. failed attempts (HTTP 429 and other errors) carry no usage and are not priced

## totals per run

| run            | calls | failed | input tokens | cached tokens | output tokens | reasoning tokens | cost usd |
| -------------- | ----- | ------ | ------------ | ------------- | ------------- | ---------------- | -------- |
| run-2026-11-25 | 82    | 0      | 211,524      | 51,736        | 92,370        | 40,675           | 0.062    |
| run-2          | 179   | 14     | 471,407      | 94,658        | 222,468       | 67,266           | 0.149    |
| run-3          | 490   | 52     | 1,298,233    | 166,806       | 485,891       | 168,001          | 0.357    |
| run-6          | 12    | 0      | 23,634       | 0             | 6,603         | 3,459            | 0.006    |
| run-7          | 685   | 2      | 2,188,439    | 697,515       | 3,039,857     | 2,806,303        | 1.672    |
| total          | 1,448 | 68     | 4,193,237    | 1,010,715     | 3,847,189     | 3,085,704        | 2.246    |

`run-6` includes its preflight call and `run-7` includes its probe calls. rows with no run id in the source copies were assigned from the windows in `docs/run-windows.md`

## spend per day

| day (UTC)  | calls | cost usd | cumulative usd | of the $10 cap |
| ---------- | ----- | -------- | -------------- | -------------- |
| 2026-11-23 | 0     | 0.000    | 0.000          | 0.0%           |
| 2026-11-24 | 0     | 0.000    | 0.000          | 0.0%           |
| 2026-11-25 | 778   | 0.603    | 0.603          | 6.0%           |
| 2026-11-26 | 670   | 1.643    | 2.246          | 22.5%          |
| 2026-11-27 | 0     | 0.000    | 2.246          | 22.5%          |
| 2026-11-28 | 0     | 0.000    | 2.246          | 22.5%          |
| 2026-11-29 | 0     | 0.000    | 2.246          | 22.5%          |
| 2026-11-30 | 0     | 0.000    | 2.246          | 22.5%          |
| 2026-12-01 | 0     | 0.000    | 2.246          | 22.5%          |
| 2026-12-02 | 0     | 0.000    | 2.246          | 22.5%          |

## cumulative spend against the cap

```text
[###########.......................................] $2.25 of $10.00 (22.5%), $7.75 left
```

## call types

| call type                                                     | calls | input tokens | output tokens | cost usd |
| ------------------------------------------------------------- | ----- | ------------ | ------------- | -------- |
| restyle judging                                               | 674   | 2,163,985    | 3,030,110     | 1.665    |
| crop scoring                                                  | 255   | 676,476      | 332,760       | 0.219    |
| triage (Buddy or not, usable, solo)                           | 219   | 592,249      | 304,899       | 0.199    |
| checkpoint scoring                                            | 61    | 201,645      | 53,947        | 0.046    |
| captioning                                                    | 87    | 185,727      | 45,696        | 0.041    |
| scene render scoring                                          | 36    | 142,488      | 45,775        | 0.036    |
| text-in-image scan                                            | 79    | 162,283      | 19,196        | 0.026    |
| regularization set check                                      | 20    | 60,160       | 9,615         | 0.011    |
| word test                                                     | 6     | 7,236        | 1,772         | 0.002    |
| probe (client and effort-level check)                         | 2     | 862          | 2,962         | 0.002    |
| probe (effort-level check)                                    | 3     | 42           | 310           | 0.000    |
| probe (one-line 'Reply with the word ok.' connectivity check) | 6     | 84           | 147           | 0.000    |

## model ids and effort levels

| model id       | reasoning effort                                                          | calls | failed | cost usd |
| -------------- | ------------------------------------------------------------------------- | ----- | ------ | -------- |
| muse-ember-1.0 | bogus (invalid value sent on purpose by client_probe, HTTP 400, no usage) | 0     | 1      | 0.000    |
| muse-ember-1.0 | high                                                                      | 674   | 0      | 1.665    |
| muse-ember-1.0 | medium                                                                    | 2     | 0      | 0.002    |
| muse-ember-1.0 | minimal                                                                   | 6     | 1      | 0.006    |
| muse-ember-1.0 | minimal (default, not logged)                                             | 766   | 66     | 0.574    |

## Muse Code run

The Muse Code run judged 1,752 restyle pictures with Muse Wonder as planner and 16 Muse Ember workers (`muse-code-run/`). It is traced by token usage only: the calls ran inside `muse exec`, so there is no prompt and reply ledger for them, and they are not in the totals above. Each part is priced from its token counts at the Standard mode rates (Muse Wonder $0.20 cached input, $4.00 input, $20.00 output per 1M tokens; Muse Ember as above; https://dev.meta.ai/docs/pricing-rate-limits, read 2026-11-26).

| part                          | model calls | cost usd |
| ----------------------------- | ----------- | -------- |
| Muse Wonder (planner)         | 5           | 0.587    |
| Muse Ember worker subagents   | 47          | 0.054    |
| Muse Ember pipeline API calls | 227         | 0.187    |
| Muse Code run total           | 279         | 0.828    |

The first attempt (three dry runs, then a full run that the spend watcher stopped after 6 Muse Wonder calls) is traced the same way and is not in the run total above:

| session                               | model calls | cost usd |
| ------------------------------------- | ----------- | -------- |
| dry run 1                             | 8           | 0.453    |
| dry run 2                             | 8           | 0.331    |
| dry run 3                             | 8           | 0.184    |
| full run stopped by the spend watcher | 6           | 0.525    |
| First attempt total                   | 30          | 1.494    |

The clean-room test of the recipe (a fresh home directory, 24 pictures, 15 model calls) cost $0.106.

## whole entry

| part                                 | cost usd |
| ------------------------------------ | -------- |
| ledger (Muse Ember, every run above) | 2.246    |
| Muse Code first attempt              | 1.494    |
| Muse Code run                        | 0.828    |
| clean-room test                      | 0.106    |
| demo video live run                  | 0.308    |
| combined total                       | 4.982    |

The combined total is $4.982, 49.8% of the $10 cap. The Model API dashboard is the bill.

## calls before tracing existed

127 run 1 triage requests (97 answered, 30 HTTP 429 retries) ran before trace logging and are in no trace file (an earlier count was 133 and an older version of this file said 127; both include the 429 retries). run 2 re-ran triage on every photo with full tracing, and the run 2 dataset and LoRAs come only from traced calls. the 97 answered requests priced at run 2's mean triage call come to about $0.09, which is 0.9% of the cap and is not in the totals above. the Model API dashboard is the bill

<!-- trace-report:end -->

## how Ember did

| measure              | value                                                                                                      | source                             |
| -------------------- | ---------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| calls that succeeded | 262 of 262 that got through, across both runs                                                              | trace                              |
| retries              | 35 HTTP 429 in run 2 at 8 workers, all recovered; 238 photos in run 1 at 16 workers before backoff existed | trace, LESSONS.md                  |
| latency              | median 2.5 to 2.8 s per call, p95 under 3.7 s, for 8 photos                                                | trace `secs`                       |
| tokens per photo     | triage 340 in / 173 out, scoring 332 in / 154 out, captions 270 in / 67 out                                | trace                              |
| malformed replies    | 2 of 262: a missing comma between array objects. the parser now repairs that one defect                    | trace `reply`                      |
| model                | `muse-ember-1.0` on every call, `reasoning_effort` minimal                                                 | trace `model`, `scripts/common.py` |

Accuracy has not been measured against hand labels. What the run shows: in the 32-photo sample Ember marked a tabby
kitten as not Buddy and boxed other cats correctly, and its checkpoint notes name specific defects (gold eyes instead
of pale yellow-green, split tail tip, no M) that match the renders on inspection.

## known gaps

| gap                                       | effect                                                                                                                        | status                                                                                                                                                                           |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| run 1 triage was not traced               | 127 run 1 requests (4 sample, 93 full pass, 30 retries) have no token record; the cost estimate is in the generated block     | run 1 triage is superseded: run 2 re-ran triage on every photo with full tracing, and run 2's dataset and LoRAs come only from traced calls                                      |
| `files` field starts 2026-11-25 07:50 UTC | earlier records map reply `k` to a photo only through the manifest batch order                                                | every later call carries its file list                                                                                                                                           |
| 8 run 2 crops lost to a malformed reply   | they were never scored; `check_trace` counted error rows as covered                                                           | parser repair, `check_trace` now fails on error rows, the 8 were rescored. one of them now makes the selected set, so run 3 trains on a set that differs by one photo from run 2 |
| dollar cost                               | logged per call as `cost_usd` from 2026-11-25 23:20 UTC; `trace_report.py` prices every call from its usage at the same rates | totals per run and per day are in the generated block above; the Model API dashboard is the bill                                                                                 |

## who did what

Muse Ember (`muse-ember-1.0`) is the only model the pipeline calls: triage, scoring, captions and checkpoint judging.
The pipeline scripts were written with Muse Code, a coding assistant, which plays the planning role that Muse Wonder plays
in Meta's cookbook. Training runs kohya sd-scripts; it is not an LLM.

# Muse Code run on the restyle pictures (2026-11-26, status: complete)

Muse Code 1.4.25. This folder holds the results of the run the write-up describes. To repeat the method on your own pictures, follow `../README.md`.
The scripts that ran were earlier versions of the ones in the folder above (same flags and pipeline, fixed paths); the prompt was `prompt-2.md`.

## inputs

1,752 drawn pictures of Buddy (two restyle folders, `d0.45` and `d0.45-id`, 876 each), two reference photos, and the scorecard and keep rule in `../RULES.md`.
Picture names are stable ids (`photo-0001`, restyle variants keep their suffix: `photo-0001-s1798496667`), assigned in sorted order of the original file names. The map from ids to file names is private and not in this repository.

## result

- audit: PASS (1,752 of 1,752 ids exactly once, schema valid, 0 errors), see `audit.txt`
- keep: 191 of 1,752 (d0.45 70, d0.45-id 121), see `keep-muse.txt` and `SUMMARY.md`
- session 01a21a17-87bb-7db3-8a71-5e14474a7ea0: 5 Muse Wonder steps, 16 Muse Ember worker subagents
- model check: 16 of 16 worker session logs carry model_id muse-ember-1.0 (38 run.model.configured events, none other); the root is muse-wonder-1.0
- agreement with the earlier run-7 judge (768 px, 4 per request, high effort) (91 keepers): precision 0.314, recall 0.659, f1 0.426; both 60, muse-only 131, run-7-judge-only 31 (`agreement.txt`)

## cost (token-priced from the session logs, `usage.py`)

| part                                       | calls | usd    |
| ------------------------------------------ | ----- | ------ |
| Muse Wonder                                | 5     | 0.5867 |
| Muse Ember worker subagents                | 47    | 0.0543 |
| Muse Ember pipeline API (63 retried tries) | 227   | 0.1865 |
| total                                      |       | 0.8276 |

The 227 pipeline calls include the 20-picture sample (3 calls, 0.0022), so the total above already has it. The same Muse Ember work priced at Muse Wonder rates is 9.68 (children 2.2104, pipeline 7.4662), about 40 times the 0.24 actual.

## earlier attempts (the lessons)

- the first full run was stopped by the spend watcher after 6 Muse Wonder calls (1,752 pictures untouched, $0.525), because the first 3 steps of a session had 0 cached tokens at about $0.13 each
- dry run 1 ended while its children still ran: the root exit does not wait for subagents, so the prompt now calls `subagent_wait`
- `prompt-dry.md` is the dry-run prompt that worked, `prompt-1.md` the first full prompt, `prompt-2.md` the one that ran ("the plan is decided" in line 1 cut Muse Wonder to 5 steps)

## files

`out/` and `api_usage/` hold the per-shard judgements and API usage, `manifest.json` the shard split, `sample_ids.txt` the 20-picture sample, `usage-full-aborted.txt` the cost of the stopped run.

The plan is already decided and pipeline.py is already written and tested; do not rewrite or re-plan it. runs/manifest.json already splits the pictures into {SHARDS} shards, numbered 0 to {LAST}. You only dispatch and verify, in as few model steps as possible. Do not read pipeline.py, RULES.md or any picture.

Rules: stay inside this workspace; never print any API key; do not touch images/ or pipeline.py; the final reply is at most 5 lines.

Step 1. In ONE step, spawn {SHARDS} ember-worker subagents, one per shard N (0 to {LAST}). Each worker task is exactly: run `python3 pipeline.py --shard N` in the workspace root, then reply with one line: the shard number, the number of lines in runs/out/shard-NN.jsonl (NN is N with two digits), and the exit code. Nothing else.
Step 2. Call subagent_wait until all {SHARDS} are finished.
Step 3. Reply with one line per shard that reported a non-zero exit code, or the single word done if every shard exited 0.

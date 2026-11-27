# demo video shot list

3-minute script for the Meta Muse Ember hackathon. Covers only work built during the window (Nov 23 to Dec 2).

## shot 1: the problem (0:00-0:15)

- frame: two different cats rendered with the same prompt
- voiceover: "Same prompt, two different cats. Buddy is a real cat. The model doesn't know him."
- cut to: Buddy reference photo

## shot 2: the library (0:15-0:30)

- frame: terminal, `ls workspace/Photos/Inbox | wc -l` → `1001`
- frame: a few Buddy-only frames scroll (no file names on screen; photo ids are photo-NNNN, or the file field is cropped/blurred)
- voiceover: "A thousand files from a phone camera roll. Raws, videos, other cats in frame. Sorting it by hand is slow. Ember does that part."

## shot 3: ember triage (0:30-0:45)

- frame: terminal, `python3 scripts/02_triage.py`
- frame: JSON output with boxes: `buddy: true`, `box: [x, y, w, h]`, `other_animals: [{box: ...}]` (file field cropped/blurred, or run on photo-id copy)
- voiceover: "Ember triages every photo, boxes other animals and people, and scores each crop against Buddy's reference photos."

## shot 4: the closed loop (0:45-1:15)

- frame: diagram or text on screen
  1. curate — Ember judges every photo
  2. train — selected photos train a LoRA
  3. render — ComfyUI generates Buddy scenes
  4. judge — Ember scores each render
  5. restyle — best render restyles training photos
  6. retrain — kept restyles join the next dataset
- voiceover: "Ember is the judge at every stage. The score decides what trains next. Ember is the reward signal in a closed loop."

## shot 5: muse code run (1:15-2:00)

- frame: terminal, the README commands: `./run.sh sample`, then `SHARDS=16 ./run.sh full`
- frame: terminal output showing "16 ember-worker subagents spawned"
- frame: child session logs: `model_id muse-ember-1.0`
- voiceover: "On November 26, the cookbook pattern ran end to end. Muse Wonder planned. Sixteen Muse Ember workers judged 1752 restyles in parallel. Every child ran on Ember. The root ran on Wonder."

## shot 6: audit gate (2:00-2:15)

- frame: terminal, `cat runs/audit.txt`
- frame: output:
  ```
  audit: PASS
  records: 1752 manifest: 1752 files: 16
  errors: 0
  keep total: 191/1752
  ```
- voiceover: "The audit gate passed. Every id exactly once, schema valid, zero errors. 191 keeps."

## shot 7: cost (2:15-2:30)

- frame: terminal, `python3 usage.py`
- frame: output:
  ```
  root muse-wonder-1.0 calls=5 ... usd=0.5867
  children muse-ember-1.0 calls=47 ... usd=0.0543
  pipeline-api calls=227 ... usd=0.1865
  TOTAL usd=0.8276
  ```
  (or labelled "summary")
- frame: Ember work priced at Wonder rates: `$9.68` against `$0.24` actual, about 40x
- voiceover: "The Ember work cost 24 cents. Same work at Wonder rates would be almost ten dollars. That cost ratio is why the loop is tractable."

## shot 8: the trace (2:30-2:45)

- frame: terminal, `cat trace/canonical/ember_calls.jsonl | head -1 | jq .`
- frame: JSON object with `ts`, `stage`, `model`, `usage`, `cost_usd`, `files`
- voiceover: "Every call is traced. The file list proves what Ember judged. The trace is the submission artifact."

## shot 9: results (2:45-3:00)

- frame: Buddy LoRA v0.5 epoch 6 render (drawn style)
- frame: Buddy LoRA v0.2 epoch 5 render (photo style, different track from the drawn-style LoRAs)
- frame: score table:
  | LoRA       | best mean | notes                       |
  | ---------- | --------- | --------------------------- |
  | v0.5 drawn | 4.25      | best drawn-style LoRA       |
  | v0.3       | 5.5       | photo look, different track |
  | v0.6       | 3.5       |                             |
  | v0.7       | 2.75      |                             |
- voiceover: "v0.5, at 4.25, is the best drawn-style LoRA. v0.3 scored higher in a photo look, a different track. The retrain step has not improved likeness yet. The loop continues."

## end card (3:00)

- frame: repo url: `github.com/chasko-labs/muse-ember-buddy-loop`
- frame: Ember calls: 1,516 traced (ledger, 68 failed attempts included) plus the Muse Code run. Cost: about $4.98 of $10.
- frame: "Ember trains Buddy."

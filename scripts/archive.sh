#!/usr/bin/env bash
# archive every derived artifact of a run to the private project bucket, laid out stage by stage for the story.
# originals never leave the machine (phone exif carries gps); everything here is exif-free (checked before upload)
# usage: scripts/archive.sh <run-id>     e.g. scripts/archive.sh run-2026-11-25
set -euo pipefail
cd "$(dirname "$0")/.."
RUN="${1:?usage: scripts/archive.sh <run-id>}"
DST="s3://${BUCKET}/$RUN"
s3() { aws s3 --profile "${DATA_PROFILE:?set DATA_PROFILE}" --region "${DATA_REGION:-us-east-1}" "$@"; }

python3 - <<'PY'
from PIL import Image
from pathlib import Path
bad = [f for d in ("data/thumbs", "data/treated", "data/selected", "data/checkpoints", "data/contact", "data/local", "data/datasets", "data/renders")
       for f in Path(d).rglob("*") if f.suffix in (".jpg", ".png") and (len(Image.open(f).getexif()) or "exif" in Image.open(f).info)]
if bad: raise SystemExit(f"refusing to archive: exif found in {bad[:3]}")
PY

[ -d data/datasets ] && s3 sync data/datasets "$DST/datasets" --only-show-errors # every dataset version and the reg set
[ -d data/renders ] && s3 sync data/renders "$DST/renders" --only-show-errors    # Prompt Rounds and LoRA Rounds, per RENDER-NAMING.md
s3 sync renders "$DST/renders" --only-show-errors                                # round records, prompts, workflows, sidecars, scores
s3 sync data/manifest "$DST/manifest" --only-show-errors                         # sources, inventory, triage, scores, ledger, dataset
s3 cp docs/gpu-launch-log.tsv "$DST/gpu-launch-log.tsv" --only-show-errors
[ -d data/thumbs ] && s3 sync data/thumbs "$DST/01-inventory/thumbs" --only-show-errors
[ -d data/treated ] && s3 sync data/treated "$DST/03-treat/treated" --only-show-errors
[ -d data/contact ] && s3 sync data/contact "$DST/04-select/contact" --only-show-errors
s3 sync data/checkpoints "$DST/06-train" --exclude '*.ok' --only-show-errors # per track: samples/, lora/, scores.json
[ -d data/local ] && s3 sync data/local "$DST/07-local-comfyui" --only-show-errors
s3 cp docs/LESSONS.md "$DST/LESSONS.md" --only-show-errors
for f in config/*.toml config/*.txt; do s3 cp "$f" "$DST/06-train/config/$(basename "$f")" --only-show-errors; done
s3 sync trace "$DST/trace" --only-show-errors
s3 ls "$DST/" --recursive --summarize | tail -2

#!/usr/bin/env bash
# copy a trained buddy LoRA into the local ComfyUI on <host>. keeps every run's copy and repoints
# buddy_cat_latest.safetensors, so local workflows load "buddy_cat_latest" and always get the newest weights.
# usage: scripts/install_lora.sh <lora.safetensors> <run-id> <step>
set -euo pipefail
SRC="${1:?lora file}" RUN="${2:?run id}" STEP="${3:?step}"
LORAS="${COMFY_LORAS:-${COMFY_LORAS}}"
NAME="buddy_cat-$RUN-step$STEP.safetensors"
cp "$SRC" "$LORAS/$NAME"
[ "${SET_LATEST:-1}" = 1 ] && cp "$SRC" "$LORAS/buddy_cat_latest.safetensors.tmp" && mv "$LORAS/buddy_cat_latest.safetensors.tmp" "$LORAS/buddy_cat_latest.safetensors"
printf '%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$RUN" "$STEP" "$NAME" >>"$LORAS/buddy_cat_versions.tsv"
ls -la "$LORAS"/buddy_cat*

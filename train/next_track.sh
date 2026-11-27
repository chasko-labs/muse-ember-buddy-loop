#!/usr/bin/env bash
# after one track finishes: score it, pull its LoRAs, install the final one into local ComfyUI, then start the next track
# on the same host. usage: train/next_track.sh <instance-id> <done-track> <next-track|none>
set -euo pipefail
cd "$(dirname "$0")/.."
ID="${1:?id}" DONE="${2:?done track}" NEXT="${3:?next track or none}"
H=http://127.0.0.1:18765
export TRACK="$DONE"
python3 scripts/06_score_checkpoints.py | tail -n 12
mkdir -p "data/checkpoints/$DONE/lora"
for f in $(curl -s -m 30 $H/out/ | grep -oE "buddy_cat_${DONE}[^\"]*safetensors" | sort -u); do
	curl -sf -m 900 -o "data/checkpoints/$DONE/lora/$f" "$H/out/$f"
	python3 -c "import sys; from safetensors import safe_open as o; o(sys.argv[1],'np')" "data/checkpoints/$DONE/lora/$f" || {
		echo "corrupt download: $f" >&2
		exit 1
	}
done
[ -s "data/checkpoints/$DONE/lora/buddy_cat_${DONE}.safetensors" ] || {
	echo "final LoRA missing" >&2
	exit 1
}
ls "data/checkpoints/$DONE/lora"
SET_LATEST=$([ "$DONE" = drawn ] && echo 1 || echo 0) scripts/install_lora.sh "data/checkpoints/$DONE/lora/buddy_cat_${DONE}.safetensors" "${RUN_ID}-${DONE}" 2000 | tail -1
cp "${COMFY_LORAS}/buddy_cat-${RUN_ID}-${DONE}-step2000.safetensors" \
	"${COMFY_LORAS}/buddy_cat_${DONE}_latest.safetensors"
[ "$NEXT" = none ] && exit 0
train/hostrun.sh "$ID" train/host_reset.sh 60 | tail -1
n=0
for f in data/selected/*; do curl -sf -m 120 -T "$f" "$H/data/10_buddy_cat/$(basename "$f")" && n=$((n + 1)); done
echo "uploaded $n"
curl -sf -T "config/run2-$NEXT.toml" $H/train.toml
train/hostrun.sh "$ID" train/host_rm_keepup.sh 60 | tail -1
train/hostrun.sh "$ID" train/host_train.sh 60 | tail -1
echo "started track $NEXT"

#!/usr/bin/env bash
# pull a track's LoRA checkpoints over the tunnel, priority files first, each verified to open before it counts
# usage: train/pull_loras.sh <track> <host-dir: out|done/<track>> [priority-step ...]
set -uo pipefail
cd "$(dirname "$0")/.."
TRACK="${1:?track}" SRC="${2:?out or done/<track>}"
shift 2
H=http://127.0.0.1:18765 D="data/checkpoints/$TRACK/lora"
mkdir -p "$D"
all=$(curl -s -m 30 "$H/$SRC/" | grep -oE "buddy_cat_${TRACK}[^\"]*safetensors" | sort -u)
first=""
for s in "$@"; do first="$first $(echo "$all" | grep -E "step0*${s}\.safetensors" || true)"; done
for f in $first $all; do
	[ -e "$D/$f.ok" ] && continue
	for try in 1 2 3; do
		curl -sf -m 900 -o "$D/$f" "$H/$SRC/$f" &&
			python3 -c "import sys; from safetensors import safe_open as o; o(sys.argv[1],'np')" "$D/$f" 2>/dev/null &&
			{
				touch "$D/$f.ok"
				echo "ok $f"
				break
			}
		echo "retry $try $f"
	done
done
echo "verified: $(ls "$D"/*.ok 2>/dev/null | wc -l) of $(echo "$all" | wc -w)"

#!/usr/bin/env bash
# usage: ./run.sh sample          judge the first 20 pictures with the pipeline alone (Ember only, a few cents)
#        ./run.sh full [muse args]   Muse Wonder spawns SHARDS Muse Ember workers, then the audit runs
# env: META_API_KEY (required); IMAGES (./images); SHARDS (16); MAX_STEPS (30); SPEND_STOP_USD (1.40); WALL_LIMIT_SECS (5400); METER_FAIL_MAX (5)
set -euo pipefail
cd "$(dirname "$0")"
: "${META_API_KEY:?set META_API_KEY in the environment}"
export MODEL_API_KEY="$META_API_KEY"
export MODEL_API_BASE="${MODEL_API_BASE:-https://api.meta.ai/v1}" EMBER_MODEL="${EMBER_MODEL:-muse-ember-1.0}"
export IMAGES="${IMAGES:-./images}" SHARDS="${SHARDS:-16}"
mkdir -p runs

case "${1:-}" in
sample)
	exec python3 pipeline.py --sample 20
	;;
full)
	shift
	rm -f runs/watch.log
	python3 partition.py
	sed -e "s/{SHARDS}/$SHARDS/g" -e "s/{LAST}/$((SHARDS - 1))/g" prompt.md >runs/prompt.md
	# an empty muse config keeps your own mcp servers and AGENTS.md out of the prompt
	export XDG_CONFIG_HOME="$PWD/runs/xdg"
	mkdir -p "$XDG_CONFIG_HOME"
	# muse starts in its own process group (os.setsid) so watch.sh can stop it and the pipeline workers without stopping this script
	python3 -c 'import os, sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])' \
		muse exec --model muse-wonder-1.0 --reasoning-effort low \
		-c "agents.execution_capacity=$((SHARDS + 1))" -c 'run.workflow_trigger_mode="off"' \
		-c 'provider_retry.base_delay_ms=2000' -c 'provider_retry.retry_after_cap_ms=4000' -c 'provider_retry.max_retries=30' \
		--agents "$(python3 agents.py)" --parallel-tool-calls --yolo --disable-reminders --json \
		--max-model-steps "${MAX_STEPS:-30}" "$@" --prompt-file runs/prompt.md >runs/run.jsonl 2>runs/run.err &
	MUSE_PID=$!
	./watch.sh "$MUSE_PID" &
	WATCH_PID=$!
	wait "$MUSE_PID" || echo "muse exited non-zero; see runs/run.err" >&2
	kill "$WATCH_PID" 2>/dev/null || true
	python3 audit.py
	;;
*)
	echo "usage: ./run.sh sample | ./run.sh full" >&2
	exit 2
	;;
esac

#!/usr/bin/env bash
# usage: ./watch.sh <muse-pid> [session-id]
# stops the whole process group of <muse-pid> (muse and the pipeline workers it started) when the estimated spend passes
# SPEND_STOP_USD, when WALL_LIMIT_SECS have passed, or when the meter fails METER_FAIL_MAX times in a row (a run you cannot
# meter is a run you cannot bound). run.sh starts muse in its own process group so this does not stop run.sh.
# env: SPEND_STOP_USD (1.40), WALL_LIMIT_SECS (5400), METER_FAIL_MAX (5), WATCH_INTERVAL (20), METER_CMD (python3 usage.py), KILL_GRACE_SECS (3)
# the session id comes from the second argument, or from the first record of runs/run.jsonl once muse has written it
cd "$(dirname "$0")" || exit 1
PID="${1:?usage: ./watch.sh <muse-pid> [session-id]}"
SID="${2:-}"
STOP="${SPEND_STOP_USD:-1.40}"
WALL="${WALL_LIMIT_SECS:-5400}"
FAIL_MAX="${METER_FAIL_MAX:-5}"
EVERY="${WATCH_INTERVAL:-20}"
read -r -a METER <<<"${METER_CMD:-python3 usage.py}"
LOG=runs/watch.log
mkdir -p runs
START=$(date +%s)
FAILS=0

stamp() { date -u +%FT%TZ; }

stop_group() {
	local pg
	echo "$(stamp) STOPPED: $1" >>"$LOG"
	pg=$(ps -o pgid= -p "$PID" 2>/dev/null | tr -d ' ')
	if [ -n "$pg" ] && [ "$pg" != "$$" ] && [ "$pg" != "$(ps -o pgid= -p $$ | tr -d ' ')" ]; then
		kill -TERM -- "-$pg" 2>/dev/null
		sleep "${KILL_GRACE_SECS:-3}"
		kill -KILL -- "-$pg" 2>/dev/null
	else
		pkill -TERM -P "$PID" 2>/dev/null
		kill -TERM "$PID" 2>/dev/null
	fi
}

while kill -0 "$PID" 2>/dev/null; do
	sleep "$EVERY"
	NOW=$(date +%s)
	if [ $((NOW - START)) -ge "$WALL" ]; then
		stop_group "wall-clock limit ${WALL}s"
		break
	fi
	if [ -z "$SID" ] && [ -f runs/run.jsonl ]; then
		SID=$(head -n 1 runs/run.jsonl | python3 -c 'import json,sys
try: print(json.loads(sys.stdin.readline())["stream"]["id"])
except Exception: pass' 2>/dev/null)
	fi
	if [ -z "$SID" ]; then
		echo "$(stamp) waiting for the session id" >>"$LOG"
		continue
	fi
	OUT=$("${METER[@]}" "$SID" 2>/dev/null)
	T=$(printf '%s\n' "$OUT" | awk '/^TOTAL/{sub("usd=","",$2); print $2}')
	if [ -z "$T" ]; then
		FAILS=$((FAILS + 1))
		echo "$(stamp) meter failed ($FAILS of $FAIL_MAX)" >>"$LOG"
		if [ "$FAILS" -ge "$FAIL_MAX" ]; then
			stop_group "meter failed $FAILS times in a row"
			break
		fi
		continue
	fi
	FAILS=0
	echo "$(stamp) session=$SID total_usd=$T" >>"$LOG"
	if python3 -c "import sys; sys.exit(0 if float('$T')>float('$STOP') else 1)"; then
		stop_group "spend $T passed $STOP"
		break
	fi
done

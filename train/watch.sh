#!/bin/bash
# bounded watch: every 5 min reopen the tunnel if dropped, score new checkpoints; exit when training exits or after 70 min
: "${GPU_PROFILE:?set GPU_PROFILE}" "${GPU_REGION:=us-west-2}" # v0.6 runs on the jitsi spot host; env.sh would default to ${DATA_PROFILE}
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
. train/env.sh
ID="${1:?instance id}"
tunnel() {
	curl -s -o /dev/null -m 3 "http://127.0.0.1:${TUNNEL_PORT:-18765}/" && return 0
	nohup aws ssm start-session --profile "$GPU_PROFILE" --region "$GPU_REGION" --target "$ID" --document-name AWS-StartPortForwardingSession --parameters '{"portNumber":["8765"],"localPortNumber":["'"${TUNNEL_PORT:-18765}"'"]}' >/tmp/buddy-tunnel.log 2>&1 &
	for _ in $(seq 1 20); do
		curl -s -o /dev/null -m 3 "http://127.0.0.1:${TUNNEL_PORT:-18765}/" && return 0
		sleep 3
	done
	return 1
}
# a spot host's root volume deletes on termination, so each epoch's LoRA goes to s3 as it lands, under the prefix
# handoff_run3.sh uses. files written in the last minute are skipped so a save in progress is never uploaded
push_loras() {
	[ -n "${TRACK:-}" ] || return 0
	local pushed="data/checkpoints/$TRACK/s3-pushed.txt" pre="${RUN_ID:-run-6}/train/$TRACK/lora" new=()
	mkdir -p "data/checkpoints/$TRACK" && touch "$pushed"
	printf '#!/bin/bash\ncd /opt/buddy/out 2>/dev/null && find . -maxdepth 1 -name "*.safetensors" -mmin +1 -printf "%%f\\n"\n' >/tmp/watch-ls.sh
	for n in $(train/hostrun.sh "$ID" /tmp/watch-ls.sh 60 2>/dev/null | grep -E '^buddy-lora-.*\.safetensors$'); do
		grep -qxF "$n" "$pushed" || new+=("$n")
	done
	[ ${#new[@]} -gt 0 ] || return 0
	python3 train/s3_fetch.py get-script /opt/buddy/out "$pre" "${new[@]}" >/tmp/watch-put.sh
	if train/hostrun.sh "$ID" /tmp/watch-put.sh 900 >/tmp/watch-put.out 2>&1; then
		printf '%s\n' "${new[@]}" >>"$pushed"
		echo "S3-PUSH ${new[*]} -> s3://.../$pre/"
	else
		echo "S3-PUSH FAILED ${new[*]}"
		tail -n 2 /tmp/watch-put.out
	fi
}
for _ in $(seq 1 "${WATCH_LOOPS:-30}"); do
	tunnel || echo "tunnel down"
	log=$(curl -s -m 20 -r -2000 "http://127.0.0.1:${TUNNEL_PORT:-18765}/logs/train.log" | tr '\r' '\n')
	echo "$log" | grep -aoE 'steps: +[0-9]+%[^,]*' | tail -1
	python3 scripts/06_score_checkpoints.py >/tmp/score.out 2>&1 || {
		echo "SCORER FAILED"
		tail -n 3 /tmp/score.out
	}
	tail -n +2 /tmp/score.out | head -n -1
	push_loras
	if [[ "$log" == *TRAIN-EXIT* ]]; then
		echo "$log" | grep -a 'TRAIN-EXIT'
		break
	fi
	sleep 300
done

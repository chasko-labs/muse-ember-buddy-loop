#!/bin/bash
# runs as root on the gpu host via train/hostrun.sh (set HOSTRUN_ENV so DATA_BUCKET, DATA_REGION, RUN_ID, RESTYLE_DENOISE,
# RESTYLE_IDS and SYNC_EVERY reach it). returns fast: the work is a nohup job, stdin from /dev/null, so ssm never hangs
# InProgress (LESSONS). the job does what scripts/09_restyle.py did over the tunnel, all on the host:
#   ComfyUI (127.0.0.1:8188) renders, Ember scores, the keep list is written. the Ember key is read from ssm with the
#   instance role at start, held in the job's environment only, never written to disk or to a log.
# it streams to s3://$DATA_BUCKET/$RUN_ID/restyle/ every SYNC_EVERY (default 20) images and on exit, trace included
# (trace/ember_calls.jsonl). it resumes: on start it pulls that prefix and 09_restyle.py skips every picture that has its
# png and sidecar and every batch that has its scores file. RESTYLE-EXIT holds the exit code and appears last.
# RESTYLE_TIMEOUT_S (default 21600, 6 h) bounds each 09_restyle.py call; a timeout exits 124. RESTYLE_NONCE (set by the driver) is
# written after the exit code into RESTYLE-EXIT as '<code> <nonce>', and kept in /opt/buddy/restyle.nonce for a driver that reruns
# needs on the instance role: s3 read, write and delete on $RUN_ID/*, s3 read on run-3/datasets/*, s3 list on the bucket,
# ssm:GetParameter and kms:Decrypt on the key
set -euo pipefail
: "${DATA_BUCKET:?DATA_BUCKET not set}" "${DATA_REGION:?DATA_REGION not set}"
mkdir -p /opt/buddy/logs
cat >/opt/buddy/restyle_job.sh <<'SH'
#!/bin/bash
set -uo pipefail
RUN_ID="${RUN_ID:-run-7}"
W=/opt/buddy/restyle-work
R="$W/data/restyle"
S3P="s3://$DATA_BUCKET/$RUN_ID/restyle"
N="${SYNC_EVERY:-20}"
DN="${RESTYLE_DENOISE:-0.45}"
RESTYLE_IDS="${RESTYLE_IDS:-0 1}"
PY=/opt/comfy/venv/bin/python
KEY_PARAM="${MODEL_KEY_PARAM:-${MODEL_API_KEY_PARAM}}"
rc=
NONCE="${RESTYLE_NONCE:-}"
TMO="${RESTYLE_TIMEOUT_S:-21600}"
s3() { aws s3 "$@" --region "$DATA_REGION" --only-show-errors; }

sync_up() {
	s3 sync "$R" "$S3P/" --exclude 'RESTYLE-EXIT'
	if [ -f "$W/trace/ember_calls.jsonl" ]; then s3 cp "$W/trace/ember_calls.jsonl" "$S3P/trace/ember_calls.jsonl"; fi
	echo "RESTYLE-SYNC $(date -Is) units=$(units)"
}
units() { # progress: one per png, four per scores file (a scores file judges a batch of 4)
	local p s
	p=$(find "$R" -name '*.png' 2>/dev/null | wc -l)
	s=$(find "$R" -name 'scores-*.json' 2>/dev/null | wc -l)
	echo $((p + 4 * s))
}
finish() { # EXIT trap: marker last, so the driver sees RESTYLE-EXIT only after the final sync
	local code=$?
	[ -n "$rc" ] || rc=$code
	mkdir -p "$R"
	sync_up
	echo "$rc $NONCE" >"$R/RESTYLE-EXIT"
	s3 cp "$R/RESTYLE-EXIT" "$S3P/RESTYLE-EXIT"
	echo "RESTYLE-EXIT $rc"
}
trap finish EXIT
trap 'exit 143' TERM INT

mkdir -p "$R" "$W/trace" "$W/data/datasets" /opt/buddy/hf
export HF_HOME=/opt/buddy/hf

printf '%s\n' "$NONCE" >/opt/buddy/restyle.nonce
echo "resume: pull $S3P/"
s3 rm "$S3P/RESTYLE-EXIT" || true
s3 sync "$S3P/" "$R/" --exclude 'trace/*' --exclude 'RESTYLE-EXIT' || { echo "resume pull failed: instance role cannot read the bucket"; exit 3; }
rm -f "$R/RESTYLE-EXIT"
if [ ! -f "$W/trace/ember_calls.jsonl" ]; then s3 cp "$S3P/trace/ember_calls.jsonl" "$W/trace/ember_calls.jsonl" || true; fi
echo "resumed: $(find "$R" -name '*.png' | wc -l) pngs, $(find "$R" -name 'scores-*.json' | wc -l) scored batches"

echo "inputs: code and dataset v5"
s3 cp "s3://$DATA_BUCKET/$RUN_ID/upload/code.tar" /tmp/code.tar || { echo "no code.tar under $RUN_ID/upload"; exit 4; }
tar -xf /tmp/code.tar -C "$W" && rm -f /tmp/code.tar
if [ ! -d "$W/data/datasets/buddy-photo-v5" ]; then s3 sync "s3://$DATA_BUCKET/run-3/datasets/buddy-photo-v5" "$W/data/datasets/buddy-photo-v5" || exit 5; fi

echo "python deps"
"$PY" -c 'import PIL, transformers' 2>/dev/null || "$PY" -m pip install -q pillow transformers || exit 6

echo "comfyui"
up=0
for _ in $(seq 1 100); do # 100 x 3 s
	if curl -sf -m 3 http://127.0.0.1:8188/system_stats >/dev/null; then up=1; break; fi
	sleep 3
done
[ "$up" -eq 1 ] || { echo "ComfyUI is not answering on 127.0.0.1:8188; run train/host_comfy_start.sh first"; exit 7; }

# the key stays in this shell's environment. no set -x anywhere in this job, and nothing below prints it
MODEL_API_KEY="$(aws ssm get-parameter --region "$DATA_REGION" --name "$KEY_PARAM" --with-decryption --query Parameter.Value --output text 2>/dev/null)" || MODEL_API_KEY=""
[ -n "$MODEL_API_KEY" ] || { echo "could not read the Ember key from ssm with the instance role"; exit 8; }
export MODEL_API_KEY RUN_ID
export COMFY_URL=http://127.0.0.1:8188

cd "$W/scripts" || exit 9
# HANDOFF.md runs the restyle twice: RESTYLE_ID=0 (photo tags only), then 1 (coat words in the prompt). outputs go to d<dn> and d<dn>-id
for rid in $RESTYLE_IDS; do
	echo "restyle: running 09_restyle.py run $DN with RESTYLE_ID=$rid"
	RESTYLE_ID=$rid timeout "$TMO" "$PY" 09_restyle.py run "$DN" >>/opt/buddy/logs/restyle-py.log 2>&1 &
	pid=$!
	last=$(units)
	tlast=$SECONDS
	while kill -0 "$pid" 2>/dev/null; do
		sleep 20
		u=$(units)
		if [ $((u - last)) -ge "$N" ] || { [ "$u" -gt "$last" ] && [ $((SECONDS - tlast)) -ge 300 ]; }; then
			sync_up
			last=$u
			tlast=$SECONDS
		fi
	done
	wait "$pid"
	rc=$?
	tail -n 3 /opt/buddy/logs/restyle-py.log | cut -c1-200
	[ "$rc" -eq 0 ] || break
	sync_up
done
SH
pgrep -f '[/]opt/buddy/restyle_job.sh' >/dev/null || setsid nohup bash /opt/buddy/restyle_job.sh >/opt/buddy/logs/restyle.log 2>&1 </dev/null &
sleep 2
echo restyle-started

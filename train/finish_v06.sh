#!/usr/bin/env bash
# after v0.6 training: final Ember scores, LoRAs pulled through s3 and verified, run archived, spot terminated and logged.
# usage: train/finish_v06.sh
set -euo pipefail
: "${GPU_PROFILE:?set GPU_PROFILE}" "${GPU_REGION:=us-west-2}" # v0.6 runs on the jitsi spot host; env.sh would default to ${DATA_PROFILE}
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
. train/env.sh
PY=.venv/bin/python
NAME=buddy-lora-illustrious-xl-v2.0-v0.6
RUN_ID="${RUN_ID:-run-6}"
# shellcheck disable=SC1091
. data/run-v06.env
export RUN_ID TRACK="$NAME" PROMPTS_FILE="$PWD/config/run5-sample-prompts-illustrious-xl-v2.0.txt" TUNNEL_PORT=18765
MODEL_API_KEY="$(data_aws ssm get-parameter --name ${MODEL_API_KEY_PARAM} --with-decryption --query Parameter.Value --output text)"
export MODEL_API_KEY

echo "== hold the host while files come off it"
printf '#!/bin/bash\nshutdown -c 2>/dev/null; echo held\n' >/tmp/v06-hold.sh
train/hostrun.sh "$ID" /tmp/v06-hold.sh 60 | tail -1

echo "== final Ember scores"
$PY scripts/06_score_checkpoints.py | grep -v transformers

echo "== LoRAs through s3, each verified"
train/handoff_run3.sh "$ID" "$NAME" none | tail -2

echo "== trace check"
$PY scripts/check_trace.py "$RUN_ID" 06_score_checkpoints || true
$PY scripts/trace_report.py "$RUN_ID"

echo "== archive to s3"
PATH="$PWD/.venv/bin:$PATH" scripts/archive.sh "$RUN_ID" | tail -2 # archive.sh checks exif with PIL, which only the venv has

echo "== terminate the spot instance"
LT=$(gpu_aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].LaunchTime' --output text)
$PY train/gpu_spot.py terminate "$ID"
$PY - <<EOF
import sys, datetime; sys.path.insert(0, "train"); import gpu_spot
h = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat("$LT".replace("Z", "+00:00"))).total_seconds() / 3600
gpu_spot.log(market="spot", outcome="terminated", instance="$ID", note=f"ran {h:.2f} h: $NAME training")
print(f"ran {h:.2f} h")
EOF
for p in $(ps -eo pid,args | grep '[A]WS-StartPortForwardingSession' | awk '{print $1}'); do kill "$p"; done
echo "done. next: compare data/checkpoints/$NAME/scores.json with v0.5 (README train table), commit, PR"

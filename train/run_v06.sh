#!/usr/bin/env bash
# Buddy LoRA v0.6 (Illustrious XL v2.0): v0.5 with prior_loss_weight 0.5, the one change. one command from a fresh checkout:
#   preflight -> spot gpu (train/gpu_spot.py wait, logged) -> kohya setup -> dataset v5 + reg set over s3 presigned urls
#   -> train with the host held after it ends -> Ember scores every epoch in the background (train/watch.sh)
# it returns once training has started; run train/finish_v06.sh after the watcher prints TRAIN-EXIT.
# usage: train/run_v06.sh            env: RUN_ID (default run-6), SPOT_WAIT_SECONDS (default 7200), INSTANCE_ID (reuse a spot host gpu_spot.py launched)
set -euo pipefail
: "${GPU_PROFILE:?set GPU_PROFILE}" "${GPU_REGION:=us-west-2}" # v0.6 runs on the jitsi spot host; env.sh would default to ${DATA_PROFILE}
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
. train/env.sh
PY=.venv/bin/python
RUN_ID="${RUN_ID:-run-6}"
NAME=buddy-lora-illustrious-xl-v2.0-v0.6
STATE=data/run-v06.env
say() { printf '\n== %s\n' "$*"; }
die() {
	echo "STOP: $*" >&2
	exit 1
}

say "preflight"
[ -x "$PY" ] || die "no .venv; see HANDOFF.md step 2"
acct=$(data_aws sts get-caller-identity --query Account --output text) || die "sso-login data profile"
[ "$acct" = "${EXPECT_DATA_ACCOUNT:-<account-id>}" ] || die "data profile is account $acct"
acct=$(gpu_aws sts get-caller-identity --query Account --output text) || die "sso-login gpu profile"
[ "$acct" = "${EXPECT_GPU_ACCOUNT:-<account-id>}" ] || die "gpu profile is account $acct"
command -v session-manager-plugin >/dev/null || die "session-manager-plugin missing (needed for the scoring tunnel); see HANDOFF.md"
for d in data/datasets/buddy-photo-v5 data/datasets/buddy-reg-illustrious-v1; do [ -d "$d" ] || die "$d missing; run the s3 sync in HANDOFF.md step 3"; done
n=$(ls data/datasets/buddy-photo-v5/*/*.jpg | wc -l)
[ "$n" -eq 572 ] || die "buddy-photo-v5 has $n images, expected 572"
MODEL_API_KEY="$(data_aws ssm get-parameter --name ${MODEL_API_KEY_PARAM} --with-decryption --query Parameter.Value --output text)"
export MODEL_API_KEY RUN_ID
$PY -c "import sys; sys.path.insert(0,'scripts'); from common import ember; print('ember ok:', ember([{'type':'text','text':'Reply with the word ok.'}], files=['preflight'])[:20])" || die "Ember call failed"
$PY scripts/count_tokens.py --file config/run5-sample-prompts-illustrious-xl-v2.0.txt | grep -v transformers

say "spot gpu (cheapest first, retries every 5 min, every attempt in docs/gpu-launch-log.tsv)"
ID="${INSTANCE_ID:-$($PY train/gpu_spot.py wait "${SPOT_WAIT_SECONDS:-7200}" | tail -1)}"
[[ "$ID" == i-* ]] || die "no spot instance"
echo "ID=$ID" >"$STATE"
echo "instance $ID (terminates itself 2 h after training ends; finish_v06.sh terminates it sooner)"

say "host setup: kohya, both base models, swap, transfer server (about 15 min)"
train/hostrun.sh "$ID" train/host_keepup.sh 60 | tail -1
train/hostrun.sh "$ID" train/host_setup.sh 60 | tail -1 || true # background launch can outlast the ssm limit; the SETUP-DONE poll verifies
printf '#!/bin/bash\ntail -n 1 /opt/buddy/setup.log\n' >/tmp/v06-setup-peek.sh
for _ in $(seq 1 90); do
	s=$(train/hostrun.sh "$ID" /tmp/v06-setup-peek.sh 60 2>&1 || true)
	[[ "$s" == *SETUP-DONE* ]] && break
	sleep 20
done
[[ "$s" == *SETUP-DONE* ]] || die "setup did not finish in 30 min; read /opt/buddy/setup.log on $ID"

say "dataset v5, reg set and config to the host over s3"
(cd data/datasets && tar -cf /tmp/buddy-photo-v5.tar buddy-photo-v5 && tar -cf /tmp/buddy-reg-illustrious-v1.tar buddy-reg-illustrious-v1)
U=$($PY train/s3_fetch.py up /tmp/buddy-photo-v5.tar "$RUN_ID/upload/buddy-photo-v5.tar")
UR=$($PY train/s3_fetch.py up /tmp/buddy-reg-illustrious-v1.tar "$RUN_ID/upload/buddy-reg-illustrious-v1.tar")
UC=$($PY train/s3_fetch.py up config/run6-illustrious-xl-v2.0.toml "$RUN_ID/upload/run6-illustrious-xl-v2.0.toml")
UP=$($PY train/s3_fetch.py up config/run5-sample-prompts-illustrious-xl-v2.0.txt "$RUN_ID/upload/run5-sample-prompts.txt")
cat >/tmp/v06-fetch.sh <<EOF
#!/bin/bash
set -e
rm -rf /opt/buddy/data /opt/buddy/reg && mkdir -p /opt/buddy/data /opt/buddy/reg /opt/buddy/out
curl -sf -o /tmp/ds.tar '$U' && tar -xf /tmp/ds.tar -C /opt/buddy/data --strip-components=1 && rm /tmp/ds.tar
curl -sf -o /tmp/reg.tar '$UR' && tar -xf /tmp/reg.tar -C /opt/buddy/reg --strip-components=1 && rm /tmp/reg.tar
curl -sf -o /opt/buddy/train.toml '$UC'
curl -sf -o /opt/buddy/sample_prompts.txt '$UP'
echo "images \$(ls /opt/buddy/data/*/*.jpg | wc -l) reg \$(ls /opt/buddy/reg/*/*.jpg | wc -l)"
grep -E 'output_name|prior_loss_weight' /opt/buddy/train.toml
EOF
train/hostrun.sh "$ID" /tmp/v06-fetch.sh 600 | tail -4

say "train"
train/hostrun.sh "$ID" train/host_train.sh 60 | tail -1 || true # background launch can outlast the ssm limit; checked next
printf '#!/bin/bash\nsleep 20; pgrep -f "[s]dxl_train_network" >/dev/null && echo TRAINING\n' >/tmp/v06-train-peek.sh
peek=$(train/hostrun.sh "$ID" /tmp/v06-train-peek.sh 90 || true)
[[ "$peek" == *TRAINING* ]] || die "training did not start; read /opt/buddy/logs/train.log on $ID"

say "Ember scores every epoch in the background"
RUN_ID="$RUN_ID" TUNNEL_PORT=18765 TRACK="$NAME" PROMPTS_FILE="$PWD/config/run5-sample-prompts-illustrious-xl-v2.0.txt" WATCH_LOOPS=40 \
	PATH="$PWD/.venv/bin:$PATH" nohup timeout 14400 train/watch.sh "$ID" >data/watch-v06.log 2>&1 &
echo "watcher pid $!, log data/watch-v06.log"
cat <<EOF

started. about 110 min of training (6 epochs, 3942 steps at 1.7 s/step on an A10G).
  progress:  tail -c 600 data/watch-v06.log | tr '\r' '\n' | tail -5
  when the log shows TRAIN-EXIT:  train/finish_v06.sh
EOF

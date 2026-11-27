#!/usr/bin/env bash
# Buddy LoRA v0.7 (Illustrious XL v2.0): v0.5 with dataset v6 (v5 + Ember-kept storybook restyles), the one change.
# the driver only launches and polls. every long job runs on the gpu host and streams to s3 (the bench microvm's 8 h cap
# lost the v0.7 outputs on 2026-11-26; the host's NVMe is wiped on every stop), so nothing here has to stay alive for it.
#   train/run_v07.sh restyle   host setup, ComfyUI, host_restyle.sh; polls s3 run-7/restyle/ for RESTYLE-EXIT
#   train/run_v07.sh train     pulls the keep list, builds dataset v6, sends it, host_train.sh; polls s3 run-7/checkpoints/
#   then train/finish_v07.sh
# env: GPU_PROFILE, GPU_REGION (default ${DATA_PROFILE}, us-west-2) reach the host's ec2 and ssm; DATA_PROFILE, DATA_REGION
#      (default ${DATA_PROFILE}, us-east-1) reach the bucket; INSTANCE_ID reuses a host in either account (otherwise a spot
#      host is launched by gpu_spot.py, which is jitsi-only: needs GPU_PROFILE=${GPU_PROFILE}); RUN_ID (run-7); EXPECT_DATA_ACCOUNT (<account-id>);
#      EXPECT_GPU_ACCOUNT (unset: not checked); RESTYLE_DENOISE (0.45); RESTYLE_IDS ("0 1": photo tags only, then coat words in the prompt);
#      SYNC_EVERY (20); RESTYLE_TIMEOUT_S (21600, 6 h, per 09_restyle.py call on the host);
#      POLL_MAX (360 polls of 60 s); SPOT_WAIT_SECONDS (7200)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
. train/env.sh
PY=.venv/bin/python
RUN_ID="${RUN_ID:-run-7}"
STATE=data/run-v07.env
PHASE="${1:-}"
say() { printf '\n== %s\n' "$*"; }
die() {
	echo "STOP: $*" >&2
	exit 1
}
export RUN_ID RESTYLE_DENOISE="${RESTYLE_DENOISE:-0.45}" SYNC_EVERY="${SYNC_EVERY:-20}"
export RESTYLE_IDS="${RESTYLE_IDS:-0 1}"
export RESTYLE_TIMEOUT_S="${RESTYLE_TIMEOUT_S:-21600}"
RESTYLE_NONCE="${RESTYLE_NONCE:-$(date +%s)-$$-$RANDOM}"
export RESTYLE_NONCE
export HOSTRUN_ENV="DATA_BUCKET DATA_REGION RUN_ID RESTYLE_DENOISE RESTYLE_IDS SYNC_EVERY RESTYLE_TIMEOUT_S RESTYLE_NONCE"
POLL_MAX="${POLL_MAX:-360}"

# launch <script> [seconds]: a background child can hold the ssm command InProgress past the limit (LESSONS), so Success and
# InProgress both pass and the caller verifies by polling; any other status stops the run
launch() {
	local out st
	out=$(train/hostrun.sh "$ID" "$1" "${2:-60}" 2>&1) || true
	st=$(printf '%s\n' "$out" | sed -n 's/^\[hostrun\] [^ ]* //p' | tail -n 1)
	printf '%s\n' "$out" | tail -n 2
	case "$st" in Success | InProgress) return 0 ;; *) die "host script $1 ended $st" ;; esac
}

# peek '<shell command>': run a read-only command on the host and print its output; fails on any non-success status
peek() {
	local f out
	f=$(mktemp)
	printf '#!/bin/bash\n%s\n' "$1" >"$f"
	out=$(train/hostrun.sh "$ID" "$f" "${2:-60}" 2>&1) || {
		rm -f "$f"
		die "host peek failed: $(printf '%s' "$out" | tail -n 2)"
	}
	rm -f "$f"
	printf '%s\n' "$out" | grep -v '^\[hostrun\]' || true
}

# wait_host_marker <file on host> <marker text> <polls> <what> [failure text] [alternate marker]: bounded; stops on the first failed peek or failure text
wait_host_marker() {
	local i s
	for i in $(seq 1 "$3"); do
		s=$(peek "tail -n 3 $1 2>/dev/null")
		[[ "$s" == *"$2"* ]] && return 0
		# the alternate marker (RESTYLE-SYNC) means a job still running from an earlier run
		[ -n "${6:-}" ] && [[ "$s" == *"$6"* ]] && return 0
		[[ "$s" == *"RESTYLE-EXIT 0"* ]] && return 0 # the job already finished cleanly (a resume with nothing left to do)
		if [ -n "${5:-}" ] && [[ "$s" == *"$5"* ]]; then die "$4 failed; read $1 on $ID: $s"; fi
		sleep 20
	done
	die "$4 did not finish; read $1 on $ID"
}

# wait_s3_key <key> <polls> <seconds>: 0 when the key exists; a 404 means not yet, any other error stops the run
wait_s3_key() {
	local i err
	for i in $(seq 1 "$2"); do
		if err=$(data_aws s3api head-object --bucket "$DATA_BUCKET" --key "$1" 2>&1 >/dev/null); then return 0; fi
		case "$err" in *404* | *"Not Found"*) ;; *) die "s3 head-object $1: $err" ;; esac
		[ $((i % 10)) -eq 0 ] && peek 'tail -n 2 /opt/buddy/logs/restyle.log /opt/buddy/logs/train.log 2>/dev/null | cut -c1-160'
		sleep "$3"
	done
	return 1
}

resolve_host() {
	say "host"
	acct=$(data_aws sts get-caller-identity --query Account --output text) || die "sso-login for $DATA_PROFILE"
	[ "$acct" = "${EXPECT_DATA_ACCOUNT:-<account-id>}" ] || die "$DATA_PROFILE is account $acct"
	acct=$(gpu_aws sts get-caller-identity --query Account --output text) || die "sso-login for $GPU_PROFILE"
	if [ -n "${EXPECT_GPU_ACCOUNT:-}" ]; then [ "$acct" = "$EXPECT_GPU_ACCOUNT" ] || die "$GPU_PROFILE is account $acct"; fi
	ID="${INSTANCE_ID:-${ID:-}}"
	if [ -z "$ID" ] && [ "$GPU_PROFILE" != "${SPOT_PROFILE:?set SPOT_PROFILE for the spot launch}" ]; then die "the spot launch is jitsi-only: set INSTANCE_ID, or GPU_PROFILE=$SPOT_PROFILE"; fi
	[ -n "$ID" ] || ID="$($PY train/gpu_spot.py wait "${SPOT_WAIT_SECONDS:-7200}" | tail -1)"
	[[ "$ID" == i-* ]] || die "no instance"
	state=$(gpu_aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].State.Name' --output text) || die "cannot describe $ID with $GPU_PROFILE in $GPU_REGION"
	[ "$state" = running ] || die "$ID is $state; start it first (the NVMe is wiped on a stop, setup re-runs)"
	ping=$(gpu_aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$ID" --query 'InstanceInformationList[0].PingStatus' --output text) || die "ssm describe failed for $ID"
	[ "$ping" = Online ] || die "$ID is not ssm Online ($ping)"
	{
		echo "ID=$ID"
		echo "export GPU_PROFILE=$GPU_PROFILE GPU_REGION=$GPU_REGION DATA_PROFILE=$DATA_PROFILE DATA_REGION=$DATA_REGION"
	} >"$STATE"
	echo "instance $ID in $GPU_PROFILE $GPU_REGION, running, ssm Online; state in $STATE"
}

# preflight_host: the host role itself must reach the bucket and read the Ember key parameter (version only, no value), checked
# through the host; a wrong account or a missing grant stops the run here, not hours into the job
preflight_host() {
	say "preflight on the host: head-bucket and the Ember key parameter version"
	local out
	# shellcheck disable=SC2016 # the host expands these, not this shell
	out=$(peek 'set -e; aws s3api head-bucket --bucket "$DATA_BUCKET" --region "$DATA_REGION" && echo BUCKET-OK; v=$(aws ssm get-parameter --name ${MODEL_API_KEY_PARAM} --with-decryption --region "$DATA_REGION" --query Parameter.Version --output text); echo "KEY-VERSION $v"; unset v') || die "preflight failed on $ID"
	[[ "$out" == *BUCKET-OK* ]] || die "host $ID cannot head-bucket $DATA_BUCKET: $out"
	[[ "$out" =~ KEY-VERSION\ [0-9]+ ]] || die "host $ID cannot read the Ember key parameter: $out"
	echo "preflight ok on $ID: $(printf '%s' "$out" | grep -o 'KEY-VERSION [0-9]*')"
}

host_ready() {
	say "host setup: kohya, both base models, swap, transfer server (BUDDY_ROOT on the NVMe when present)"
	launch train/host_keepup.sh 60
	launch train/host_setup.sh 60
	wait_host_marker /opt/buddy/setup.log SETUP-DONE 90 "setup"
}

[ -x "$PY" ] || die "no .venv; see HANDOFF.md step 2"
case "$PHASE" in
restyle)
	resolve_host
	preflight_host
	host_ready

	say "ComfyUI on the host"
	launch train/host_comfy_setup.sh 60
	wait_host_marker /opt/comfy/setup.log COMFY-SETUP-DONE 90 "comfy setup"
	launch train/host_comfy_start.sh 180

	say "code to s3, restyle job on the host"
	git ls-files -z scripts data_ref | tar --null -T - -cf /tmp/v07-code.tar
	$PY train/s3_fetch.py up /tmp/v07-code.tar "$RUN_ID/upload/code.tar" >/dev/null
	# a marker from an earlier run must not satisfy this poll: delete it before the launch; the host job stamps its own nonce
	data_aws s3 rm "s3://$DATA_BUCKET/$RUN_ID/restyle/RESTYLE-EXIT" --only-show-errors || die "cannot clear the old RESTYLE-EXIT"
	launch train/host_restyle.sh 60
	wait_host_marker /opt/buddy/logs/restyle.log "restyle: running" 30 "restyle start" "RESTYLE-EXIT" "RESTYLE-SYNC"
	# a job already running (a rerun) keeps the nonce it started with; read it back from the host
	nonce=$(peek 'cat /opt/buddy/restyle.nonce 2>/dev/null || true' | tail -n 1)
	[ -n "$nonce" ] || echo "note: host job has no nonce file (started by older code); the marker is checked by exit code only"

	say "poll s3://$DATA_BUCKET/$RUN_ID/restyle/ for RESTYLE-EXIT (max $POLL_MAX polls of 60 s)"
	wait_s3_key "$RUN_ID/restyle/RESTYLE-EXIT" "$POLL_MAX" 60 || die "restyle still running after $POLL_MAX polls; it keeps streaming, rerun this phase to keep polling (it resumes)"
	f=$(mktemp)
	data_aws s3 cp "s3://$DATA_BUCKET/$RUN_ID/restyle/RESTYLE-EXIT" "$f" --only-show-errors || die "cannot read RESTYLE-EXIT"
	read -r code got <"$f" || true
	rm -f "$f"
	if [ -n "$nonce" ] && [ "$got" != "$nonce" ]; then die "RESTYLE-EXIT carries nonce '$got', expected '$nonce': a stale marker; read /opt/buddy/logs/restyle.log on $ID"; fi
	[ "$code" = 0 ] || die "restyle job exited $code; read /opt/buddy/logs/restyle.log on $ID"
	echo "restyle done. next: train/run_v07.sh train"
	;;
train)
	# shellcheck disable=SC1090
	[ -f "$STATE" ] && . "$STATE"
	resolve_host
	for d in data/datasets/buddy-photo-v5 data/datasets/buddy-reg-illustrious-v1; do [ -d "$d" ] || die "$d missing; run the s3 sync in HANDOFF.md step 3"; done
	preflight_host
	say "pull the restyles and keep lists from s3, build dataset v6"
	$PY train/s3_fetch.py down "$RUN_ID/restyle" data/restyle | tail -n 1
	$PY scripts/09_restyle.py dataset "$RESTYLE_DENOISE"
	n=$(ls data/datasets/buddy-photo-v6/*_buddy_cat/*.jpg | wc -l)
	[ "$n" -eq 572 ] || die "buddy-photo-v6 has $n photos, expected 572"
	nd=$(ls data/datasets/buddy-photo-v6/*_buddy_cat_drawn/*.jpg 2>/dev/null | wc -l)
	[ "$nd" -gt 0 ] || die "buddy-photo-v6 has no drawn pictures"
	host_ready

	say "dataset v6, reg set and config to the host over s3 presigned urls"
	(cd data/datasets && tar -cf /tmp/buddy-photo-v6.tar buddy-photo-v6 && tar -cf /tmp/buddy-reg-illustrious-v1.tar buddy-reg-illustrious-v1)
	U=$($PY train/s3_fetch.py up /tmp/buddy-photo-v6.tar "$RUN_ID/upload/buddy-photo-v6.tar")
	UR=$($PY train/s3_fetch.py up /tmp/buddy-reg-illustrious-v1.tar "$RUN_ID/upload/buddy-reg-illustrious-v1.tar")
	UC=$($PY train/s3_fetch.py up config/run7-illustrious-xl-v2.0.toml "$RUN_ID/upload/run7-illustrious-xl-v2.0.toml")
	UP=$($PY train/s3_fetch.py up config/run5-sample-prompts-illustrious-xl-v2.0.txt "$RUN_ID/upload/run5-sample-prompts.txt")
	cat >/tmp/v07-fetch.sh <<EOF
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
	train/hostrun.sh "$ID" /tmp/v07-fetch.sh 600 | tail -n 4

	say "train (host_train.sh also streams each epoch checkpoint to s3://$DATA_BUCKET/$RUN_ID/checkpoints/)"
	launch train/host_comfy_stop.sh 60
	launch train/host_train.sh 60
	tr=$(peek 'sleep 20; pgrep -f "[s]dxl_train_network" >/dev/null && echo TRAINING' 90)
	[[ "$tr" == *TRAINING* ]] || die "training did not start; read /opt/buddy/logs/train.log on $ID"

	say "poll the host log for TRAIN-EXIT (max $POLL_MAX polls of 60 s); checkpoints land in s3 as they save"
	for i in $(seq 1 "$POLL_MAX"); do
		log=$(peek 'tail -c 2000 /opt/buddy/logs/train.log | tr "\r" "\n" | tail -n 3; tail -n 2 /opt/buddy/logs/ckpt_sync.log 2>/dev/null' 60)
		[ $((i % 5)) -eq 0 ] && printf '%s\n' "$log" | tail -n 4
		if [[ "$log" == *TRAIN-EXIT* ]]; then
			[[ "$log" == *"TRAIN-EXIT 0"* ]] || die "training failed: $log"
			break
		fi
		sleep 60
	done
	[[ "$log" == *"TRAIN-EXIT 0"* ]] || die "training still running after $POLL_MAX polls; rerun train/finish_v07.sh when the log shows TRAIN-EXIT"
	data_aws s3 ls "s3://$DATA_BUCKET/$RUN_ID/checkpoints/" | tail -n 8
	echo "training done. next: train/finish_v07.sh"
	;;
*)
	die "usage: train/run_v07.sh restyle|train"
	;;
esac

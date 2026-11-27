#!/usr/bin/env bash
# after a run-3 track trains: push its LoRAs and samples from the host to s3 with presigned urls, pull and verify them
# here, then (unless next is none) reset the host and start the next track.
# usage: train/handoff_run3.sh <instance-id> <done-output-name> <next-model-code|none>
set -euo pipefail
cd "$(dirname "$0")/.."
ID="${1:?id}" DONE="${2:?done output name}" NEXT="${3:?next model or none}"
PY=.venv/bin/python
D="data/checkpoints/$DONE/lora"
mkdir -p "$D"
printf '#!/bin/bash\ncd /opt/buddy/out && ls *.safetensors\n' >/tmp/ls_out.sh
names=$(train/hostrun.sh "$ID" /tmp/ls_out.sh 60 | grep -E '^buddy-lora-.*\.safetensors$' || true)
[ -n "$names" ] || {
	echo "no LoRAs on host" >&2
	exit 1
}
# shellcheck disable=SC2086
$PY train/s3_fetch.py get-script /opt/buddy/out "${RUN_ID:-run-3}/train/$DONE/lora" $names >/tmp/put_loras.sh
train/hostrun.sh "$ID" /tmp/put_loras.sh 900 | grep -c '^put ' || true
$PY train/s3_fetch.py down "${RUN_ID:-run-3}/train/$DONE/lora" "$D" | tail -1
for f in "$D"/*.safetensors; do
	$PY -c "import sys; from safetensors import safe_open as o; o(sys.argv[1],'np')" "$f" || {
		echo "corrupt: $f" >&2
		exit 1
	}
done
echo "verified $(ls "$D"/*.safetensors | wc -l) LoRAs in $D"
[ "$NEXT" = none ] && exit 0
if [ "$NEXT" = sdxl-base-1.0 ]; then CFG=run3-sdxl-base-1.0.toml SP=run3-sample-prompts-sdxl-base-1.0.txt; else CFG=run3-illustrious-xl-v2.0.toml SP=run3-sample-prompts-illustrious-xl-v2.0.txt; fi
UC=$($PY train/s3_fetch.py up "config/$CFG" "run-3/upload/$CFG")
UP=$($PY train/s3_fetch.py up "config/$SP" "run-3/upload/$SP")
cat >/tmp/next_track.sh <<EOF
#!/bin/bash
# keep the dataset, archive the finished outputs, swap in the next config, start training
set -e
shutdown -c 2>/dev/null || true
mkdir -p /opt/buddy/done && rm -rf /opt/buddy/done/$DONE && mv /opt/buddy/out /opt/buddy/done/$DONE && mkdir -p /opt/buddy/out
[ -f /opt/buddy/logs/train.log ] && mv /opt/buddy/logs/train.log /opt/buddy/logs/train-$DONE.log
curl -sf -o /opt/buddy/train.toml '$UC'
curl -sf -o /opt/buddy/sample_prompts.txt '$UP'
grep output_name /opt/buddy/train.toml
EOF
train/hostrun.sh "$ID" /tmp/next_track.sh 120 | tail -2
train/hostrun.sh "$ID" train/host_train.sh 60 | tail -1
echo "started $NEXT"

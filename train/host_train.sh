#!/bin/bash
# runs as root on the gpu host via `gpu-host run`. returns fast; training runs under setsid with a hard 3h cap.
# when training exits (done, failed or capped) the host powers off in 5 minutes (shutdown behavior is stop),
# which is the backstop while the idle alarm actions are disabled for the run
set -euo pipefail
cd /opt/buddy
test -s models/Illustrious-XL-v2.0.safetensors
ls data/*_buddy_cat/*.jpg >/dev/null
cat >/opt/buddy/run_train.sh <<'SH'
cd /opt/buddy && . venv/bin/activate && cd sd-scripts
timeout 4h accelerate launch --num_cpu_threads_per_process 2 --mixed_precision bf16 sdxl_train_network.py --config_file /opt/buddy/train.toml
rc=$?; echo "TRAIN-EXIT $rc"
# success: stop soon. failure: 30 min to read the log (cancel with shutdown -c)
if [ -e /opt/buddy/keep_up ]; then shutdown -h +120 "buddy: next track not started"; elif [ $rc -eq 0 ]; then shutdown -h +5 "buddy training done"; else shutdown -h +30 "buddy training failed"; fi
SH
pgrep -f '[s]dxl_train_network' >/dev/null || setsid nohup bash /opt/buddy/run_train.sh >/opt/buddy/logs/train.log 2>&1 </dev/null &
sleep 3
echo train-started
# epoch checkpoints stream to s3 as they land (the NVMe is wiped on every stop). a file is pushed once it has not changed for
# more than a minute (find -mmin +1), so a save in progress is never uploaded; a name and size already pushed is skipped.
# the loop ends after TRAIN-EXIT shows in the train log, with one last pass. uses the instance role; no profile, no key on disk
cat >/opt/buddy/ckpt_sync.sh <<'CK'
#!/bin/bash
OUT=/opt/buddy/out
DST="s3://${DATA_BUCKET:?}/${RUN_ID:-run-7}/checkpoints"
PUSHED=/opt/buddy/ckpt-pushed.txt
touch "$PUSHED"
stable() { find "$1" -maxdepth 1 -name '*.safetensors' -mmin +1 -printf '%f\n'; }
pass() {
	local n sz
	for n in $(stable "$OUT"); do
		sz=$(stat -c %s "$OUT/$n")
		grep -qxF "$n $sz" "$PUSHED" && continue
		if aws s3 cp "$OUT/$n" "$DST/$n" --region "${DATA_REGION:?}" --only-show-errors; then echo "$n $sz" >>"$PUSHED"; echo "CKPT-PUSHED $n $sz"; else echo "CKPT-PUSH-FAILED $n"; fi
	done
}
for _ in $(seq 1 1200); do # 1200 x 30 s = 10 h, past the 4 h training timeout
	pass
	done_flag=$(grep -c TRAIN-EXIT /opt/buddy/logs/train.log 2>/dev/null || true)
	if [ "${done_flag:-0}" -gt 0 ]; then sleep 65; pass; echo "CKPT-SYNC-EXIT"; exit 0; fi
	sleep 30
done
echo "CKPT-SYNC-TIMEOUT"
CK
pgrep -f '[/]opt/buddy/ckpt_sync.sh' >/dev/null || setsid nohup bash /opt/buddy/ckpt_sync.sh >/opt/buddy/logs/ckpt_sync.log 2>&1 </dev/null &
echo ckpt-sync-started

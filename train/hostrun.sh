#!/usr/bin/env bash
# run a local script as root on one named gpu host via ssm (gpu-host run only targets the first running host)
# usage: train/hostrun.sh <instance-id> <script> [timeout-seconds]
set -euo pipefail
ID="${1:?instance id}" SCRIPT="${2:?script}" LIMIT="${3:-300}"
# shellcheck disable=SC1091
. "$(dirname "$0")/env.sh"
A=(--profile "$GPU_PROFILE" --region "$GPU_REGION")
# HOSTRUN_ENV (space-separated variable names, set in this shell) is exported at the top of the host script. never list a secret here
params=$(python3 -c '
import json, os, shlex, sys
lines = open(sys.argv[1]).read().splitlines()
exp = ["export %s=%s" % (n, shlex.quote(os.environ[n])) for n in os.environ.get("HOSTRUN_ENV", "").split() if n in os.environ]
at = 1 if lines and lines[0].startswith("#!") else 0
print(json.dumps({"commands": lines[:at] + exp + lines[at:]}))' "$SCRIPT")
cid=$(aws ssm send-command "${A[@]}" --instance-ids "$ID" --document-name AWS-RunShellScript --timeout-seconds 60 --parameters "$params" --query Command.CommandId --output text)
deadline=$((SECONDS + LIMIT))
status=Pending
while [ $SECONDS -lt $deadline ]; do
	status=$(aws ssm get-command-invocation "${A[@]}" --instance-id "$ID" --command-id "$cid" --query Status --output text 2>/dev/null || echo Pending)
	case "$status" in Pending | InProgress | Delayed) sleep 3 ;; *) break ;; esac
done
aws ssm get-command-invocation "${A[@]}" --instance-id "$ID" --command-id "$cid" --query '[StandardOutputContent,StandardErrorContent]' --output text 2>/dev/null || true
echo "[hostrun] $ID $status"
[ "$status" = Success ]

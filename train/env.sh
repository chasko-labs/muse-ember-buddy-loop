# shellcheck shell=bash
# sourced by the operator-side scripts: which profile and region reach the gpu host (ec2, ssm) and which reach the bucket.
# gpu host default is the ${DATA_PROFILE} host (us-west-2). the spot launch (train/gpu_spot.py) is jitsi-only: for it set
# GPU_PROFILE=${GPU_PROFILE} (<account-id>), or pass INSTANCE_ID to reuse a running host in either account
GPU_PROFILE="${GPU_PROFILE:?set GPU_PROFILE}"
GPU_REGION="${GPU_REGION:-us-west-2}"
# spot launch profile (train/gpu_spot.py, jitsi-only account): run_v07.sh requires it only when it launches a spot host
SPOT_PROFILE="${SPOT_PROFILE:-}"
DATA_PROFILE="${DATA_PROFILE:?set DATA_PROFILE}"
DATA_REGION="${DATA_REGION:-us-east-1}"
DATA_BUCKET="${DATA_BUCKET:-${BUCKET}}"
export GPU_PROFILE GPU_REGION SPOT_PROFILE DATA_PROFILE DATA_REGION DATA_BUCKET
gpu_aws() { aws --profile "$GPU_PROFILE" --region "$GPU_REGION" "$@"; }
data_aws() { aws --profile "$DATA_PROFILE" --region "$DATA_REGION" "$@"; }

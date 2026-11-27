#!/bin/bash
# read-only host probe: gpu, disk, memory, network, iam
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
df -h / | tail -1
free -g | head -2
nproc
python3 --version
which git pip3 uv
curl -s -o /dev/null -w 'hf %{http_code}\n' -m 10 https://huggingface.co
curl -s -o /dev/null -w 'pypi %{http_code}\n' -m 10 https://pypi.org/simple/
TOKEN=$(curl -s -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/info
aws s3 ls 2>&1 | head -5
lsblk -o NAME,SIZE,MOUNTPOINT | head

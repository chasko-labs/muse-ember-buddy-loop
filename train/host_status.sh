#!/bin/bash
# read-only: setup/train progress on the gpu host
tail -n 4 /opt/buddy/setup.log 2>/dev/null
tail -c 600 /opt/buddy/logs/train.log 2>/dev/null
echo
pgrep -fa '[i]nstall.sh|[x]fer.py|[s]dxl_train_network' | cut -c1-90
ls -la /opt/buddy/models /opt/buddy/out 2>/dev/null | tail -n 6
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader

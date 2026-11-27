#!/bin/bash
# after a reboot: gpu free, idle guard held for this boot, transfer server back up, then show the last training error
systemctl stop ollama-preload.service ollama.service idle-guard.timer 2>/dev/null || true
mkdir -p /opt/buddy/logs
grep -q /swapfile /proc/swaps || swapon /swapfile 2>/dev/null || true
pgrep -f '[/]opt/buddy/xfer.py' >/dev/null || setsid nohup python3 /opt/buddy/xfer.py >/opt/buddy/logs/xfer.log 2>&1 </dev/null &
grep -nE '^[A-Za-z.]*(Error|Exception)|TRAIN-EXIT|steps:' /opt/buddy/logs/train.log | tail -n 8

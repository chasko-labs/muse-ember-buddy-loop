#!/bin/bash
# cancel the post-train shutdown and show the training error
shutdown -c 2>&1 || true
grep -nE 'Error|error:|Exception|TRAIN-EXIT' /opt/buddy/logs/train.log | grep -v Warning | tail -n 12
grep -B2 -A2 -m3 -E '^[A-Za-z]*Error' /opt/buddy/logs/train.log | tail -n 15

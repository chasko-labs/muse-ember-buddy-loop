#!/bin/bash
# 16 GB swap: g5.xlarge has 16 GB ram and sdxl load plus text-encoder caching exceeds it (oom 2026-11-25)
set -e
df -h / | tail -1
if ! grep -q /swapfile /proc/swaps; then fallocate -l 16G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile; fi
swapon --show

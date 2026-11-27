#!/bin/bash
# stop ComfyUI by the pid holding the gpu (pkill -f "ComfyUI/main.py" misses it: it runs as "python main.py")
for p in $(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader | grep comfy | cut -d, -f1); do kill "$p"; done
sleep 8
nvidia-smi --query-gpu=memory.used --format=csv,noheader

#!/bin/bash
# start ComfyUI on the gpu host (127.0.0.1:8188, reached over ssm port-forward) with every trained buddy LoRA linked in.
# --highvram keeps the model on the 24 GB gpu: by default it was re-staged from 16 GB of ram before every prompt (60 s a render)
set -uo pipefail
L=/opt/comfy/ComfyUI/models/loras
mkdir -p "$L"
for f in /opt/buddy/out/buddy-lora-*.safetensors /opt/buddy/done/*/buddy-lora-*.safetensors; do
	[ -e "$f" ] && ln -sf "$f" "$L/$(basename "$f")"
done
ls "$L" | grep -c buddy-lora
if ! curl -s -m 3 http://127.0.0.1:8188/system_stats >/dev/null; then
	cd /opt/comfy/ComfyUI && setsid nohup /opt/comfy/venv/bin/python main.py --listen 127.0.0.1 --port 8188 --highvram >/opt/comfy/comfy.log 2>&1 </dev/null &
	for _ in $(seq 1 60); do
		curl -s -m 3 http://127.0.0.1:8188/system_stats >/dev/null && break
		sleep 3
	done
fi
curl -s -m 5 http://127.0.0.1:8188/system_stats | head -c 160
echo

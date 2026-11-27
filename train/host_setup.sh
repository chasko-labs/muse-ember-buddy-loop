#!/bin/bash
# runs as root on the gpu host via train/hostrun.sh. returns fast: real work goes to a nohup job logging to /opt/buddy/setup.log
# frees the gpu (ollama off), holds the idle guard for this boot only, installs kohya sd-scripts, pulls illustrious xl v2.0,
# and starts a localhost-only upload/download server on :8765 that the operator reaches over an ssm port-forward
set -euo pipefail
# BUDDY_ROOT: the 229G NVMe on the on-demand dlami host when it exists, else the root volume. the NVMe is wiped on every stop,
# so this script is idempotent and re-runs after a stop: it recreates the directory and the link, and install.sh below
# re-downloads whatever is missing. /opt/buddy stays the path every other script uses.
if [ -z "${BUDDY_ROOT:-}" ]; then
	if [ -d /opt/dlami/nvme ]; then BUDDY_ROOT=/opt/dlami/nvme/buddy; else BUDDY_ROOT=/opt/buddy; fi
fi
link_root() { # link_root <link path> <target dir>
	local link="$1" target="$2"
	mkdir -p "$target"
	[ "$link" = "$target" ] && return 0
	if [ -L "$link" ]; then
		[ "$(readlink "$link")" = "$target" ] || ln -sfn "$target" "$link"
	else
		if [ -e "$link" ]; then # a real directory from an earlier setup on the root volume
			if [ -z "$(ls -A "$target")" ]; then rmdir "$target" && mv "$link" "$target"; else mv "$link" "$link.root-$(date +%s)"; fi
		fi
		ln -sfn "$target" "$link"
	fi
}
link_root /opt/buddy "$BUDDY_ROOT"
mkdir -p /opt/buddy/{data,out,models,logs}
# g5.xlarge has 16 GB ram; sdxl load plus text-encoder caching oom-killed the trainer without swap (2026-11-25)
grep -q /swapfile /proc/swaps || {
	[ -f /swapfile ] || { fallocate -l 16G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null; }
	swapon /swapfile
}
systemctl stop ollama-preload.service ollama.service idle-guard.timer 2>/dev/null || true
cat >/opt/buddy/xfer.py <<'PY'
import http.server, os, pathlib
ROOT = pathlib.Path("/opt/buddy")
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
    def do_PUT(s):
        p = (ROOT / s.path.lstrip("/")).resolve()
        if ROOT not in p.parents: s.send_error(403); return
        p.parent.mkdir(parents=True, exist_ok=True); n = int(s.headers["Content-Length"])
        with open(p, "wb") as f:
            while n > 0:
                b = s.rfile.read(min(n, 1 << 20)); f.write(b); n -= len(b)
        s.send_response(201); s.end_headers()
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
PY
pgrep -f '[/]opt/buddy/xfer.py' >/dev/null || setsid nohup python3 /opt/buddy/xfer.py >/opt/buddy/logs/xfer.log 2>&1 </dev/null &
cat >/opt/buddy/install.sh <<'SH'
set -euxo pipefail
cd /opt/buddy
[ -d sd-scripts ] || git clone --depth 1 https://github.com/kohya-ss/sd-scripts.git
[ -d venv ] || python3 -m venv venv
. venv/bin/activate
pip install -q --upgrade pip
cd sd-scripts && pip install -q -r requirements.txt && pip install -q bitsandbytes==0.45.5 && cd ..
# torch last: requirements.txt pulls an unpinned torch that breaks torchvision::nms (2026-11-25). pins from sd-scripts README
pip install -q --force-reinstall --no-deps torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
pip install -q torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
M=models/Illustrious-XL-v2.0.safetensors
[ -s $M ] || curl -sSL --retry 5 -o $M https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/resolve/main/Illustrious-XL-v2.0.safetensors
[ -s models/sd_xl_base_1.0.safetensors ] || curl -sSL --retry 5 -o models/sd_xl_base_1.0.safetensors https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors
ls -la models
python -c "import torch;print('cuda',torch.cuda.is_available(),torch.cuda.get_device_name(0))"
echo SETUP-DONE
SH
pgrep -f '[/]opt/buddy/install.sh' >/dev/null || setsid nohup bash /opt/buddy/install.sh >/opt/buddy/setup.log 2>&1 </dev/null &
sleep 2
echo "buddy root: $BUDDY_ROOT"
nvidia-smi --query-gpu=memory.used --format=csv,noheader
echo started

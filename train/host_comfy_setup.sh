#!/bin/bash
# ComfyUI on the gpu host (under BUDDY_ROOT/comfy, linked at /opt/comfy; re-run after a stop wipes the NVMe), in its own venv so the kohya venv is never touched. models are symlinked from /opt/buddy.
# listens on 127.0.0.1:8188 only; reached over an ssm port-forward. returns fast, logs to /opt/comfy/setup.log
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
link_root /opt/comfy "$BUDDY_ROOT/comfy"
mkdir -p /opt/comfy
cat >/opt/comfy/install.sh <<'SH'
set -euxo pipefail
cd /opt/comfy
[ -d ComfyUI ] || git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git
[ -d venv ] || python3 -m venv venv
. venv/bin/activate
pip install -q --upgrade pip
pip install -q torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128  # ComfyUI HEAD needs newer torch than kohya
grep -viE '^(torch|torchvision|torchaudio)([<>=]|$)' ComfyUI/requirements.txt > /tmp/comfy-req.txt
pip install -q -r /tmp/comfy-req.txt
mkdir -p ComfyUI/models/checkpoints ComfyUI/models/loras
ln -sf /opt/buddy/models/Illustrious-XL-v2.0.safetensors ComfyUI/models/checkpoints/illustriousXL_v2.safetensors
ln -sf /opt/buddy/models/sd_xl_base_1.0.safetensors ComfyUI/models/checkpoints/sd_xl_base_1.0.safetensors
python -c "import torch; print('cuda', torch.cuda.is_available())"
echo COMFY-SETUP-DONE
SH
pgrep -f '[/]opt/comfy/install.sh' >/dev/null || setsid nohup bash /opt/comfy/install.sh >/opt/comfy/setup.log 2>&1 </dev/null &
sleep 2
echo comfy-install-started

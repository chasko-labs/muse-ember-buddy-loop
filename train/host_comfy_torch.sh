#!/bin/bash
# ComfyUI HEAD needs a newer torch than kohya's 2.6 pin; upgrade only ComfyUI's own venv (driver 595, CUDA 13.2 ok for cu128)
set -e
cat >/opt/comfy/torch.sh <<'SH'
set -ex
/opt/comfy/venv/bin/pip install -q --upgrade torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
/opt/comfy/venv/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
echo TORCH-DONE
SH
setsid nohup bash /opt/comfy/torch.sh >/opt/comfy/torch.log 2>&1 </dev/null &
echo started

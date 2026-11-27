#!/bin/bash
# bitsandbytes new enough for triton 3, then reassert sd-scripts' pinned requirements with torch held, then verify imports
set -uo pipefail
cd /opt/buddy && . venv/bin/activate
grep -iE '^(transformers|diffusers|accelerate|bitsandbytes|safetensors|huggingface)' sd-scripts/requirements.txt
pip install -q "bitsandbytes==0.45.5"
grep -vE '^\s*(-e|#|$)' sd-scripts/requirements.txt | grep -viE '^torch' >/tmp/req-notorch.txt
pip install -q -r /tmp/req-notorch.txt "torch==2.6.0" "torchvision==0.21.0" --extra-index-url https://download.pytorch.org/whl/cu124
pip list 2>/dev/null | grep -iE '^(torch|torchvision|transformers|diffusers|accelerate|bitsandbytes|triton) '
cd sd-scripts && python -c "import bitsandbytes, diffusers.models.autoencoders.autoencoder_kl; from transformers import CLIPTextModel; import library.sdxl_model_util; print('IMPORT-OK')"

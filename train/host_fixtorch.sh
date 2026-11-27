#!/bin/bash
# align torch and torchvision to the versions sd-scripts' README names, then verify the import that failed
set -uo pipefail
cd /opt/buddy && . venv/bin/activate
pip list 2>/dev/null | grep -iE '^(torch|torchvision|transformers|diffusers|accelerate|bitsandbytes) '
grep -m3 -oE 'torch==[0-9.]+ torchvision==[0-9.]+[^ ]* --index-url [^ `]+' sd-scripts/README.md
spec=$(grep -m1 -oE 'torch==[0-9.]+ torchvision==[0-9.]+' sd-scripts/README.md)
idx=$(grep -m1 -oE 'torch==[0-9.]+ torchvision==[0-9.]+[^ ]* --index-url [^ `]+' sd-scripts/README.md | grep -oE 'https://[^ `]+')
echo "installing: $spec from ${idx:-https://download.pytorch.org/whl/cu124}"
pip install -q --force-reinstall --no-deps $spec --index-url "${idx:-https://download.pytorch.org/whl/cu124}"
pip install -q $spec --index-url "${idx:-https://download.pytorch.org/whl/cu124}"
pip list 2>/dev/null | grep -iE '^(torch|torchvision) '
python -c "import torchvision.ops; from transformers import CLIPTextModel; import torch; print('IMPORT-OK', torch.__version__, torch.cuda.is_available())"

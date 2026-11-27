#!/bin/bash
# start a new training: move the finished run's outputs to /opt/buddy/done/<output_name> (still downloadable), clear the dataset
shutdown -c 2>/dev/null || true
T=$(ls /opt/buddy/out/*.safetensors 2>/dev/null | head -1 | xargs -r basename | sed -E 's#(-[0-9]{6})?\.safetensors$##')
if [ -n "$T" ]; then mkdir -p /opt/buddy/done && rm -rf "/opt/buddy/done/$T" && mv /opt/buddy/out "/opt/buddy/done/$T" && mkdir -p /opt/buddy/out; fi
[ -f /opt/buddy/logs/train.log ] && mv /opt/buddy/logs/train.log "/opt/buddy/logs/train-${T:-prev}.log"
rm -rf /opt/buddy/data && mkdir -p /opt/buddy/data /opt/buddy/out
echo "reset, moved: ${T:-nothing}"
ls /opt/buddy/done 2>/dev/null

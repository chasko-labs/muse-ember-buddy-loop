#!/usr/bin/env bash
# copy scene LoRA rounds into the article branch per RENDER-NAMING.md storage rules:
# articles/drafts/steamos-sata/renders/txt2img+lora/<model-code>/txt2img+lora-rNN/ with renders (lfs), record.md,
# prompt and empty negative files, workflow.json, per-render sidecars and scores.json. stages only those paths.
# usage: scripts/deliver_scenes.sh <model-code> [<model-code> ...]
set -euo pipefail
cd "$(dirname "$0")/.."
A="$HOME/writing-wt-steamos/articles/drafts/steamos-sata"
for M in "$@"; do
	for rd in renders/txt2img+lora/"$M"/txt2img+lora-r*/; do
		r=$(basename "$rd")
		dst="$A/renders/txt2img+lora/$M/$r"
		mkdir -p "$dst"
		cp "$rd"/*.md "$rd"/*.txt "$rd"/*.json "$dst"/
		cp data/renders/txt2img+lora/"$M"/"$r"/*.png "$dst"/
	done
done
cp docs/img/scenes-*-picks.jpg "$A/renders/txt2img+lora/" 2>/dev/null || true
cd "$A"
git add renders/txt2img+lora
git status --short renders/txt2img+lora | wc -l

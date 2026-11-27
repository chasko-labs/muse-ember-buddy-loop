"""CLIP token counts (openai/clip-vit-large-patch14 tokenizer, the SDXL text encoder 1 vocabulary), excluding the
start and end tokens. RENDER-NAMING.md: prompts for CLIP models stay under 75 usable tokens, counted before rendering.
usage: python3 scripts/count_tokens.py "<prompt>" ...   or   --file prompts.txt   or   --captions <dataset>"""
import sys
from transformers import CLIPTokenizer
from common import *

TOK = CLIPTokenizer.from_pretrained("openai/clip-vit-large-patch14")
LIMIT = 75


def count(text):
    return len(TOK(text, add_special_tokens=False)["input_ids"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--file":
        texts = [l.split(" --")[0].strip() for l in open(a[1]) if l.strip()]
    elif a and a[0] == "--captions":
        texts = [p.read_text() for p in sorted((DATA / "datasets" / a[1]).glob("*/*.txt"))]
        n = [count(t) for t in texts]
        print(f"{len(n)} captions: min {min(n)} median {sorted(n)[len(n) // 2]} max {max(n)}; over {LIMIT}: {sum(x >= LIMIT for x in n)}")
        sys.exit(0)
    else:
        texts = a
    over = 0
    for t in texts:
        c = count(t); over += c >= LIMIT
        print(f"{c:4} {'OVER' if c >= LIMIT else 'ok  '} {t[:110]}")
    sys.exit(1 if over else 0)

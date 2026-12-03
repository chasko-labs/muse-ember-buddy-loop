"""blog and demo assets for the hackathon entry, built from the real run outputs (nothing staged):
  docs/blog/screenshots/*.png   terminal captures: the command, then its real output, rendered as a terminal window
  docs/blog/code/*.md           code excerpts pulled from the scripts by function or marker
  docs/blog/images/*.jpg        figures: per-track checkpoint progression, word test grid, reg set, lettering, text scan
  docs/blog/README.md           index with one line per asset
every image comes from exif-free crops or renders. usage: python3 scripts/blog_assets.py"""
import ast, csv, glob, json, os, re, subprocess, collections as C
from PIL import ImageDraw, ImageFont
from common import *

B = ROOT / "docs/blog"; SHOT, CODE, IMG = B / "screenshots", B / "code", B / "images"
for d in (SHOT, CODE, IMG): d.mkdir(parents=True, exist_ok=True)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAVY, ORANGE, WHITE, GREY = "#00002a", "#ff9900", "#ffffff", "#9a9ab0"
index = []


def terminal_lines(name, lines, title):
    """render prompt + output lines as a terminal window png, and keep the raw text beside it"""
    lines = [l[:150] for l in lines][:60]
    f = ImageFont.truetype(MONO, 15); lh = 20; w = 40 + 9 * max(len(l) for l in lines); h = 50 + lh * len(lines) + 20
    im = Image.new("RGB", (max(w, 600), h), "#11111b"); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 32], fill="#22223a")
    for i, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")): d.ellipse([12 + i * 20, 10, 24 + i * 20, 22], fill=c)
    d.text((90, 7), title, fill=GREY, font=ImageFont.truetype(BOLD, 14))
    for i, l in enumerate(lines): d.text((16, 44 + i * lh), l, fill=ORANGE if i == 0 else "#d6d6e6", font=f)
    im.save(SHOT / f"{name}.png"); (SHOT / f"{name}.txt").write_text("\n".join(lines) + "\n")
    index.append((f"screenshots/{name}.png", title))


def terminal(name, cmd, title, env=None):
    """run a read-only command, render prompt + output as a terminal window png, keep the raw text beside it"""
    e = dict(os.environ, **(env or {}))
    out = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, env=e)
    text = "\n".join(l for l in (out.stdout + out.stderr).splitlines() if "[transformers]" not in l and "Deprecation" not in l)
    terminal_lines(name, [f"$ {cmd.replace('.venv/bin/python', 'python3')}"] + text.splitlines(), title)


def tsv_terminal(name, path, fields, title, cmd):
    """render selected 1-based tsv columns as an aligned terminal table, so columns that name hosts never reach the image"""
    rows = list(csv.reader(open(path), delimiter="\t"))
    rows = [[r[i - 1] if i - 1 < len(r) else "" for i in fields] for r in rows]
    widths = [min(24, max(len(r[i]) for r in rows)) for i in range(len(fields))]
    lines = [cmd]
    for r in rows:
        lines.append("  ".join(c[:widths[i]].ljust(widths[i]) for i, c in enumerate(r)).rstrip())
    terminal_lines(name, lines, title)


def excerpt(name, path, symbols, title, lang="python"):
    """pull whole functions (or top-level assignments) by name out of a script into a markdown code sample"""
    src = (ROOT / path).read_text(); tree = ast.parse(src); lines = src.splitlines(); parts = []
    for node in tree.body:
        nm = getattr(node, "name", None) or (node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) else None)
        if nm in symbols: parts.append("\n".join(lines[node.lineno - 1:node.end_lineno]))
    (CODE / f"{name}.md").write_text(f"# {title}\n\nfrom `{path}`\n\n```{lang}\n" + "\n\n".join(parts) + "\n```\n")
    index.append((f"code/{name}.md", title))


def strip(name, files, labels, title, sub, tw=300):
    files = [Path(f) for f in files if Path(f).exists()]
    if not files: return
    sheet = Image.new("RGB", (tw * len(files), tw + 110), NAVY); d = ImageDraw.Draw(sheet)
    d.text((14, 10), title, fill=WHITE, font=ImageFont.truetype(BOLD, 22)); d.text((14, 40), sub, fill=GREY, font=ImageFont.truetype(BOLD, 14))
    for i, (f, lab) in enumerate(zip(files, labels)):
        im = Image.open(f).convert("RGB"); im.thumbnail((tw - 6, tw - 6)); sheet.paste(im, (i * tw + 3, 70))
        d.text((i * tw + 8, tw + 76), lab, fill=ORANGE, font=ImageFont.truetype(BOLD, 14))
    sheet.save(IMG / f"{name}.jpg", quality=84); index.append((f"images/{name}.jpg", title))


def cards(name, labels, title, sub):
    """a figure of text only, for a scan whose source photos are private"""
    W, H = 1500, 410
    im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
    d.text((20, 14), title, fill=WHITE, font=ImageFont.truetype(BOLD, 26))
    d.text((20, 50), sub, fill=GREY, font=ImageFont.truetype(BOLD, 17))
    y = 100
    for i, lab in enumerate(labels, 1):
        d.text((28, y), f"{i:02d}", fill=ORANGE, font=ImageFont.truetype(BOLD, 20))
        d.text((80, y), lab, fill=WHITE, font=ImageFont.truetype(MONO, 20))
        y += 48
    d.text((20, H - 34), "real scan descriptions; the source photos and their file names stay private", fill=GREY, font=ImageFont.truetype(BOLD, 15))
    im.save(IMG / f"{name}.jpg", quality=88); index.append((f"images/{name}.jpg", title))


def score_cards(track, label):
    """per-epoch score summary from scores.json, with no render file names"""
    ck = DATA / "checkpoints" / track
    if not (ck / "scores.json").exists(): return
    scores = json.load(open(ck / "scores.json"))
    lines = []
    for epoch in sorted(scores, key=int):
        v = scores[epoch]
        lines.append(f"epoch {epoch:>3}   renders {len(v.get('renders', [])):2d}   mean {v.get('mean', 0):.2f}   min {v.get('min', '-')}")
    W, H = 1100, 120 + 44 * len(lines)
    im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
    d.text((20, 14), f"Ember checkpoint scores: {label}", fill=WHITE, font=ImageFont.truetype(BOLD, 26))
    d.text((20, 50), "every epoch, 4 fixed prompts; score = scorecard points out of 7", fill=GREY, font=ImageFont.truetype(BOLD, 17))
    y = 100
    for line in lines:
        d.text((28, y), line, fill=WHITE, font=ImageFont.truetype(MONO, 20))
        y += 44
    im.save(SHOT / f"07-scores-{track}.png"); index.append((f"screenshots/07-scores-{track}.png", f"Ember checkpoint scores: {label}"))


def progression(track, label):
    ck = DATA / "checkpoints" / track; sp = ck / "samples"
    if not (ck / "scores.json").exists(): return
    scores = json.load(open(ck / "scores.json")); by = C.defaultdict(list)
    for p in sorted(sp.glob("*.png")):
        m = re.search(r"_e?(\d{6})_", p.name)
        if m: by[int(m.group(1))].append(p)
    steps = sorted(by); tw, th, lw = 230, 230, 110
    sheet = Image.new("RGB", (lw + 4 * tw, len(steps) * (th + 26) + 70), NAVY); d = ImageDraw.Draw(sheet)
    d.text((14, 12), f"{label}: every epoch, scored by Ember", fill=WHITE, font=ImageFont.truetype(BOLD, 22))
    d.text((14, 42), "same 4 prompts and seeds each epoch; score = scorecard points out of 7; ! = anatomy fail, T = lettering", fill=GREY, font=ImageFont.truetype(BOLD, 13))
    for r, st in enumerate(steps):
        y = 70 + r * (th + 26); d.text((12, y + th // 2), f"epoch {st}", fill=ORANGE, font=ImageFont.truetype(BOLD, 18))
        sc = {x["file"]: x for x in scores.get(str(st), {}).get("renders", [])}
        for c, p in enumerate(by[st][:4]):
            im = Image.open(p).convert("RGB"); im.thumbnail((tw - 4, th)); sheet.paste(im, (lw + c * tw + 2, y))
            x = sc.get(p.name, {})
            tag = f"{x.get('score', '-')}/7" + ("" if x.get("anatomy_ok", True) else " !") + (" T" if x.get("lettering") else "")
            d.text((lw + c * tw + 6, y + th + 3), tag, fill=WHITE, font=ImageFont.truetype(BOLD, 15))
    sheet.save(IMG / f"progression-{track}.jpg", quality=82); index.append((f"images/progression-{track}.jpg", f"{label} checkpoint progression"))


if __name__ == "__main__":
    py = ".venv/bin/python"
    terminal("01-ingest", f"{py} scripts/00_ingest.py", "00_ingest: 1001 source files into working images")
    terminal("02-ledger", f"{py} scripts/ledger.py", "the photo ledger: where every source file went")
    terminal("03-check-trace", f"{py} scripts/check_trace.py run-3 02_triage 03b_score", "every Ember-judged photo traces to a call that names it")
    terminal("04-trace-report", f"{py} scripts/trace_report.py run-3", "run 3 Ember calls, images and tokens per stage")
    terminal("05-scene-tokens", f"{py} scripts/scene_prompts.py", "every scene prompt CLIP-counted before rendering, limit 75")
    tsv_terminal("06-launch-log", ROOT / "docs/gpu-launch-log.tsv", list(range(1, 11)),
                 "gpu launch log: on-demand and spot attempts (instance and note columns omitted)",
                 "$ cut -f1-10 docs/gpu-launch-log.tsv")
    for tr, lab in (("buddy-lora-illustrious-xl-v2.0-v0.3", "Buddy LoRA v0.3, Illustrious"), ("buddy-lora-sdxl-base-1.0-v0.2", "Buddy LoRA v0.2, SDXL Base"),
                    ("buddy-lora-illustrious-xl-v2.0-v0.4", "Buddy LoRA v0.4, Illustrious (stopped)"), ("buddy-lora-illustrious-xl-v2.0-v0.5", "Buddy LoRA v0.5, Illustrious")):
        if (DATA / "checkpoints" / tr / "scores.json").exists():
            score_cards(tr, lab)
            progression(tr, lab)
    excerpt("ember-client", "scripts/common.py", {"ember", "ember_json", "trace", "write_trace", "parse_json"}, "the Ember client: every call traced, bad JSON asked again once")
    excerpt("triage-prompt", "scripts/02_triage.py", {"PROMPT", "run"}, "triage: 8 photos per Ember request, 2 reference crops first")
    excerpt("checkpoint-judge", "scripts/06_score_checkpoints.py", {"PROMPT", "BLOCKING"}, "the checkpoint judge prompt: scorecard, anatomy, age, lettering")
    excerpt("scene-judge", "scripts/07_render_scenes.py", {"SCORE"}, "the scene judge prompt: scorecard plus the art brief")
    excerpt("caption", "scripts/05_caption.py", {"IDENT", "PROMPT"}, "captions: fixed identity block, Ember writes only what changes")
    excerpt("dataset-gates", "scripts/04_build_dataset.py", {"REPEATS"}, "dataset gates and pose repeats")
    excerpt("spot-launch", "train/gpu_spot.py", {"launch"}, "spot launcher: cheapest price first, every attempt logged")
    excerpt("check-trace", "scripts/check_trace.py", {"STAGES"}, "trace check (see the script for the full join)")
    wt = sorted(glob.glob(str(DATA / "renders/txt2img/illustrious-xl-v2.0/txt2img-r0*/*-s5101-*.png")))
    words = ["brown tabby", "dark brown and black tabby", "grey-brown tabby", "adult cat, dark brown...", "old cat, dark brown...", "mature cat, slim body, dark..."]
    strip("word-test", wt, words[:len(wt)], "word test on base Illustrious XL v2.0, seed 5101", "\"brown tabby\" draws ginger; \"mature cat, slim body\" was the only wording that read adult on 3 of 3 seeds", 260)
    reg = sorted(glob.glob(str(DATA / "datasets/buddy-reg-illustrious-v1/1_cat/*.jpg")))[:6]
    strip("reg-set", reg, [Path(r).name[:12] for r in reg], "regularization set: base-model storybook cats, no trigger word", "kohya trains against these so the LoRA keeps the drawn style")
    let = sorted(glob.glob(str(DATA / "checkpoints/buddy-lora-illustrious-xl-v2.0-v0.4/samples/*e000001*.png")))
    strip("lettering", let, ["signature"] * len(let), "the trigger word as a signature: Buddy LoRA v0.4, epoch 1", "on Illustrious, buddy_cat reads as an artist handle; v0.5 switched to the rare token ohwx")
    tx = json.load(open(DATA / "manifest/text_in_image.json")) if (DATA / "manifest/text_in_image.json").exists() else {}
    seen = []
    for value in tx.values():
        if value not in seen: seen.append(value)
        if len(seen) == 5: break
    cards("text-scan", seen, "Ember's text scan: 56 dataset photos carried text", "logos, jerseys and screens taught the model to paint letters; dataset v4 drops them")
    for m in ("sdxl-base-1.0", "illustrious-xl-v2.0"):
        p = ROOT / f"docs/img/scenes-{m}-picks.jpg"
        if p.exists(): index.append((f"../img/scenes-{m}-picks.jpg", f"scene picks, {m}"))
    (B / "README.md").write_text("# blog and demo assets\n\nbuilt by `scripts/blog_assets.py` from the real run outputs\n\n| asset | what |\n| --- | --- |\n" +
                                 "".join(f"| [{a}]({a}) | {t} |\n" for a, t in index))
    print(f"{len(index)} assets -> {B}")

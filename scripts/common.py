"""shared paths and the Ember client (openai-compatible, stdlib only)"""
import base64, io, json, os, random, sys, threading, time, urllib.error, urllib.request
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
INBOX = ROOT / "workspace/Photos/Inbox"
DATA = ROOT / "data"
THUMBS = DATA / "thumbs"
DERIVED = ROOT / "workspace/Photos/Derived"


def src_path(name):
    """a working image lives in Inbox (original) or Derived (developed raw, converted heic, video frame)"""
    p = INBOX / name
    return p if p.exists() else DERIVED / name


def working_images():
    """every image 00_ingest produced, from data/manifest/sources.csv"""
    import csv
    return sorted({r["produced"] for r in csv.DictReader(open(DATA / "manifest/sources.csv")) if r["produced"]})
EXTS = {".jpg", ".jpeg", ".png", ".heic", ".webp"}

API_BASE = os.environ.get("MODEL_API_BASE", "https://api.meta.ai/v1")
API_KEY = os.environ.get("MODEL_API_KEY", "")
EMBER = os.environ.get("EMBER_MODEL", "muse-ember-1.0")


def jpeg_b64(img, side=512):
    im = img.copy(); im.thumbnail((side, side))
    buf = io.BytesIO(); im.convert("RGB").save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


# Ember per the Model API docs (dev.meta.ai/docs, read 2026-11-25; prices re-read 2026-11-26 at the PRICING_URL below): muse-ember-1.0 defaults to "max" reasoning; Standard
# mode $0.10 in / $0.004 cached in / $0.50 out per 1M tokens up to 200K input tokens per request; 3,000 RPM and 4M TPM
# per team; at most 50 images per request; response_format json_schema constrains decoding; the stable prefix (prompt
# text, then reference images) is cached automatically, and prompt_cache_key routes requests that share it together
EFFORT = os.environ.get("EMBER_EFFORT", "minimal")
PRICING_URL, PRICING_READ = "https://dev.meta.ai/docs/pricing-rate-limits", "2026-11-26"   # the Standard mode table for muse-ember-1.0 was read there on that date
PRICE = {"in": 0.10, "cached": 0.004, "out": 0.50}   # USD per 1M tokens, requests up to 200K input tokens
MAX_IMAGES = 50


class PermanentError(Exception):
    """a 4xx other than 408/409/429: the request itself is wrong, so retrying cannot succeed"""


def cost(usage):
    u = usage or {}; cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
    return ((u.get("prompt_tokens", 0) - cached) * PRICE["in"] + cached * PRICE["cached"]
            + u.get("completion_tokens", 0) * PRICE["out"]) / 1e6


def ember(content, retries=8, effort=None, files=None, schema=None, cache_key=None, seed=None):
    """one traced Ember call. schema: a JSON schema for structured output (the reply is guaranteed to parse).
    cache_key: prompt_cache_key for requests that share a prefix. every attempt, success or failure, is traced"""
    effort = effort or EFFORT
    n_img = sum(1 for c in content if c.get("type") == "image_url")
    if n_img > MAX_IMAGES: raise PermanentError(f"{n_img} images, over the {MAX_IMAGES} per request limit")
    req_body = {"model": EMBER, "reasoning_effort": effort, "messages": [{"role": "user", "content": content}]}
    if schema: req_body["response_format"] = {"type": "json_schema", "json_schema": {"name": "result", "schema": schema}}
    if cache_key: req_body["prompt_cache_key"] = cache_key
    if seed is not None: req_body["seed"] = seed
    body = json.dumps(req_body).encode()
    params = {k: v for k, v in req_body.items() if k != "messages"}
    for i in range(retries):
        wait = min(60, 0.5 * 2 ** i) + random.uniform(0, 0.5)
        try:
            req = urllib.request.Request(API_BASE + "/chat/completions", body,
                {"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=600) as r:
                j = json.load(r)
                limits = {k: r.headers.get(k) for k in ("x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens")}
            trace(j, content, time.time() - t0, i, files, params=params, limits=limits)
            return j["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            trace_error(content, f"HTTP {e.code}: {detail}", i, params=params)
            if 400 <= e.code < 500 and e.code not in (408, 409, 429): raise PermanentError(f"HTTP {e.code}: {detail[:300]}")
            ra = e.headers.get("Retry-After")
            if ra and ra.replace(".", "", 1).isdigit(): wait = max(wait, float(ra))
            if i == retries - 1: raise
        except Exception as e:
            trace_error(content, e, i, params=params)
            if i == retries - 1: raise
        time.sleep(wait)


def img_part(b64):
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}


def parse_json(text):
    """strict first; then repair the one defect seen from Ember: objects in an array with no comma between them
    ('}\n{' or '})\n, {'). a repaired parse is still validated by each stage's k-index check"""
    import re
    s = text.strip()
    if s.startswith("```"): s = s.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        fixed = re.sub(r"\}\)?\s*,?\s*\{", "}, {", s)
        out = json.loads(fixed)
        PARSE_REPAIRS.append(1)
        return out


PARSE_REPAIRS = []


TRACE = ROOT / "trace/ember_calls.jsonl"
_lock = threading.Lock()


def trace(resp, content, secs, retries, files=None, params=None, limits=None):
    """one line per Ember call: stage, model, request settings, usage and cost, latency, rate-limit headroom, the full
    prompt text and the full reply (images are counted and named by file, not stored)"""
    texts = [c["text"] for c in content if c.get("type") == "text"]
    rec = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), stage=Path(sys.argv[0]).stem,
               model=resp.get("model", EMBER), params=params, usage=resp.get("usage"), cost_usd=round(cost(resp.get("usage")), 6),
               secs=round(secs, 2), retries=retries, limits=limits, id=resp.get("id"),
               finish_reason=(resp.get("choices") or [{}])[0].get("finish_reason"),
               images=sum(1 for c in content if c.get("type") == "image_url"), prompt=texts[0],
               labels=texts[1:], files=files, reply=resp["choices"][0]["message"]["content"])  # full text, never cut
    write_trace(rec)


def write_trace(rec):
    """a stage cannot succeed without its trace: any write failure raises and stops the run"""
    rec["run"] = os.environ.get("RUN_ID", "unset")
    TRACE.parent.mkdir(exist_ok=True)
    line = redact(json.dumps(rec))
    with _lock, open(TRACE, "a") as f:
        f.write(line + "\n"); f.flush(); os.fsync(f.fileno())


def redact(line):
    """the key and the Authorization header are never sent into a trace by this code, but error text can echo what a server
    or proxy saw: scrub the key value and any 'Bearer <token>' before the line is written"""
    import re
    if len(API_KEY) >= 8: line = line.replace(API_KEY, "[REDACTED]").replace(json.dumps(API_KEY)[1:-1], "[REDACTED]")
    return re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}", r"\1[REDACTED]", line)


def trace_error(content, err, retries, params=None):
    texts = [c["text"] for c in content if c.get("type") == "text"]
    write_trace(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), stage=Path(sys.argv[0]).stem, model=EMBER,
                     params=params, usage=None, error=str(err), retries=retries,
                     images=sum(1 for c in content if c.get("type") == "image_url"), prompt=texts[0], labels=texts[1:]))


def ember_json(parts, files, attempts=2, effort=None, schema=None, cache_key=None, seed=None):
    """Ember call whose reply must be JSON. with a schema, decoding is constrained, so it parses; without one, a reply
    that will not parse is asked again once (both calls traced)"""
    last = None
    for _ in range(attempts):
        try:
            return parse_json(ember(parts, effort=effort, files=files, schema=schema, cache_key=cache_key, seed=seed))
        except json.JSONDecodeError as e:
            last = e
    raise last
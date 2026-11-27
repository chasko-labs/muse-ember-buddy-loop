# the Ember client: every call traced, bad JSON asked again once

from `scripts/common.py`

````python
def ember(content, retries=8, effort="minimal", files=None):
    body = json.dumps({"model": EMBER, "reasoning_effort": effort,
                       "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API_BASE + "/chat/completions", body,
                {"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=180) as r:
                j = json.load(r)
            trace(j, content, time.time() - t0, i, files)
            return j["choices"][0]["message"]["content"]
        except Exception as e:
            trace_error(content, e, i)
            if i == retries - 1: raise
            time.sleep(min(60, 5 * 2 ** i))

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

def trace(resp, content, secs, retries, files=None):
    """one line per Ember call: stage, model, usage, latency, prompt text (images counted, not stored)"""
    texts = [c["text"] for c in content if c.get("type") == "text"]
    rec = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), stage=Path(sys.argv[0]).stem,
               model=resp.get("model", EMBER), usage=resp.get("usage"), secs=round(secs, 2), retries=retries,
               images=sum(1 for c in content if c.get("type") == "image_url"), prompt=texts[0][:4000],
               labels=texts[1:], files=files, reply=resp["choices"][0]["message"]["content"][:4000])
    write_trace(rec)

def write_trace(rec):
    """a stage cannot succeed without its trace: any write failure raises and stops the run"""
    rec["run"] = os.environ.get("RUN_ID", "unset")
    TRACE.parent.mkdir(exist_ok=True)
    with _lock, open(TRACE, "a") as f:
        f.write(json.dumps(rec) + "\n"); f.flush(); os.fsync(f.fileno())

def ember_json(parts, files, attempts=2):
    """Ember call whose reply must parse as JSON; a reply that will not parse is asked again once (both calls traced)"""
    last = None
    for _ in range(attempts):
        try:
            return parse_json(ember(parts, files=files))
        except json.JSONDecodeError as e:
            last = e
    raise last
````

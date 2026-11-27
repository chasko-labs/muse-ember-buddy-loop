#!/usr/bin/env python3
"""Judge pictures against the scorecard in RULES.md. Usage:
  python3 pipeline.py --shard N              judge shard N of runs/manifest.json (see partition.py)
  python3 pipeline.py --sample 20            judge the first 20 pictures, write runs/out/sample.jsonl
Environment: META_API_KEY (or MODEL_API_KEY), MODEL_API_BASE, EMBER_MODEL, IMAGES (default ./images), REFERENCE (default ./reference)
"""
import argparse, base64, io, json, os, re, sys, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
API_BASE = os.environ.get("MODEL_API_BASE", "https://api.meta.ai/v1")
MODEL = os.environ.get("EMBER_MODEL", "muse-ember-1.0")
IMAGES = os.environ.get("IMAGES", "./images")
REFERENCE = os.environ.get("REFERENCE", "./reference")
BATCH = 8

def load_scorecard():
    text = open(os.path.join(ROOT, "RULES.md")).read()
    m = re.search(r"## scorecard.*?```text\n(.*?)```", text, re.S)
    if not m:
        raise SystemExit("RULES.md needs a '## scorecard' heading followed by a ```text block")
    return m.group(1).strip()

SCORECARD = load_scorecard()

FIELD_POINT = [("blaze",1),("eye_color",2),("m_mark",3),("saddle",4),("white_legs",5),("ringed_tail",6),("adult_build",7)]
PF = {"type":"string","enum":["pass","fail","hidden"]}
PIC_SCHEMA = {"type":"object","additionalProperties":False,
  "properties":{"k":{"type":"integer"},"saddle":PF,"m_mark":PF,"white_legs":PF,"ringed_tail":PF,"eye_color":PF,"blaze":PF,"adult_build":PF,
    "style":{"type":"string","enum":["illustration","photo","3d"]},"cats":{"type":"integer"},"extra_limbs":{"type":"boolean"},"lettering":{"type":"boolean"},
    "gear":{"type":"string","enum":["none","collar","harness","leash","other"]}},
  "required":["k","saddle","m_mark","white_legs","ringed_tail","eye_color","blaze","adult_build","style","cats","extra_limbs","lettering","gear"]}
SCHEMA = {"type":"object","additionalProperties":False,"properties":{"pictures":{"type":"array","items":PIC_SCHEMA}},"required":["pictures"]}

def keep(r):
    bad = set(r["failed"])
    return (r.get("style") == "illustration" and r.get("cats") == 1 and not r.get("extra_limbs") and not r.get("lettering")
            and 4 in r["passed"] and not (bad & {1, 4, 5, 7}) and r.get("gear") == "none")

def data_url(path):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((512,512))
    buf = io.BytesIO(); im.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

_ref_cache = None
def refs():
    global _ref_cache
    if _ref_cache is None:
        names = sorted(n for n in os.listdir(REFERENCE) if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))[:2]
        if len(names) < 2:
            raise SystemExit(f"put two reference photos in {REFERENCE}")
        _ref_cache = [data_url(os.path.join(REFERENCE, n)) for n in names]
    return _ref_cache

def request(url, payload, key):
    """one HTTP attempt. returns (status, usage, text, error, retry_after, retryable); status 0 means no response at all"""
    req = urllib.request.Request(url, data=payload, method="POST",
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    status, usage = 0, {}
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            status = resp.status; raw = resp.read().decode()
        data = json.loads(raw); usage = data.get("usage") or {}
        return status, usage, data["choices"][0]["message"]["content"], None, None, True
    except urllib.error.HTTPError as e:
        retryable = e.code in (408,409,429) or 500 <= e.code <= 599
        return e.code, {}, None, e, e.headers.get("Retry-After"), retryable
    except Exception as e:   # transport or unreadable body: retried as transient; a 200 keeps the usage it carried
        return status, usage, None, e, None, True

def judge_batch(ids, usage_path):
    n = len(ids)
    content = [{"type":"text","text":SCORECARD.replace("{n}", str(n))}]
    for u in refs():
        content.append({"type":"image_url","image_url":{"url":u}})
    for k, iid in enumerate(ids, 1):
        content.append({"type":"text","text":f"PICTURE {k}"})
        content.append({"type":"image_url","image_url":{"url":data_url(os.path.join(IMAGES, iid))}})
    body = {"model":MODEL,"reasoning_effort":"minimal","prompt_cache_key":"muse-code-run-v1",
            "response_format":{"type":"json_schema","json_schema":{"name":"judgements","strict":True,"schema":SCHEMA}},
            "messages":[{"role":"user","content":content}]}
    url = API_BASE.rstrip("/") + "/chat/completions"
    key = os.environ.get("MODEL_API_KEY") or os.environ.get("META_API_KEY")
    if not key:
        raise SystemExit("set META_API_KEY in the environment")
    payload = json.dumps(body).encode()
    last_err = None
    for attempt in range(8):
        start = time.time()
        status, usage, text, err, retry_after, retryable = request(url, payload, key)
        result = None
        if text is not None:
            try:
                by_k = {int(p["k"]):p for p in json.loads(text)["pictures"]}
                if set(by_k) != set(range(1,n+1)):
                    raise ValueError(f"bad k set {sorted(by_k)} for n={n}")
                result = [by_k[k] for k in range(1,n+1)]
            except (ValueError, KeyError, TypeError) as e:   # billed, but the reply is unusable: ask again
                last_err = e
        else:
            last_err = err
        # exactly one record per HTTP attempt; reply_ok is true only when the reply parsed and covered every picture
        log_usage(usage_path, status, usage, round(time.time()-start,3), n, reply_ok=result is not None)
        if result is not None:
            return result
        if text is None and not retryable:
            raise err
        if attempt < 7:
            try: delay = float(retry_after) if retry_after else None
            except ValueError: delay = None
            time.sleep(min(60.0, 2.0**attempt) if delay is None else delay)
    raise RuntimeError(f"batch failed after 8 tries: {last_err}")

def log_usage(path, status, usage, secs, n, reply_ok=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rec = {"status":status,
           "prompt_tokens":usage.get("prompt_tokens"),
           "cached_tokens":(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
           "completion_tokens":usage.get("completion_tokens"),
           "reasoning_tokens":(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
           "seconds":secs,"n_images":n,"reply_ok":reply_ok}
    with open(path,"a") as f: f.write(json.dumps(rec)+"\n")

def to_record(iid, p):
    passed, failed = [], []
    for field, pt in FIELD_POINT:
        if p[field]=="pass": passed.append(pt)
        elif p[field]=="fail": failed.append(pt)
    rec = {"id":iid,"saddle":p["saddle"],"m_mark":p["m_mark"],"white_legs":p["white_legs"],"ringed_tail":p["ringed_tail"],
           "eye_color":p["eye_color"],"blaze":p["blaze"],"adult_build":p["adult_build"],"style":p["style"],"cats":p["cats"],
           "extra_limbs":p["extra_limbs"],"lettering":p["lettering"],"gear":p["gear"],
           "passed":sorted(passed),"failed":sorted(failed)}
    rec["keep"] = keep(rec)
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int); ap.add_argument("--sample", type=int)
    a = ap.parse_args()
    if a.shard is not None:
        manifest = json.load(open(os.path.join(ROOT,"runs","manifest.json")))
        ids = manifest[str(a.shard)]
        out = os.path.join(ROOT,"runs","out",f"shard-{a.shard:02d}.jsonl")
        usage = os.path.join(ROOT,"runs","api_usage",f"shard-{a.shard:02d}.jsonl")
    elif a.sample:
        from partition import list_ids
        ids = list_ids(IMAGES)[:a.sample]
        out = os.path.join(ROOT,"runs","out","sample.jsonl")
        usage = os.path.join(ROOT,"runs","api_usage","sample.jsonl")
    else:
        ap.error("give --shard N or --sample N")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    done = set()
    if os.path.exists(out):
        for line in open(out):
            if line.strip(): done.add(json.loads(line)["id"])
    todo = [i for i in ids if i not in done]
    print(f"total={len(ids)} done={len(done)} todo={len(todo)}", flush=True)
    with open(out,"a") as f:
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i+BATCH]
            pics = judge_batch(batch, usage)
            for iid, p in zip(batch, pics):
                f.write(json.dumps(to_record(iid,p))+"\n")
            f.flush()
            print(f"{min(i+BATCH,len(todo))}/{len(todo)}", flush=True)
    if a.sample:
        recs = [json.loads(l) for l in open(out) if l.strip()]
        print(f"sample: {len(recs)} judged, keep {sum(r['keep'] for r in recs)}")
    return 0

if __name__ == "__main__":
    sys.exit(main())

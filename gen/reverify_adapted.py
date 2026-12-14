#!/usr/bin/env python3
"""Re-verify Adaptive Data output. Keeps only rows whose completion still passes the original testbench.
Row matching: row_id column if it survived; else exact original prompt; else 'Module name:' + Parameters block."""
import argparse, csv, json, os, re, sys, collections
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from verify import run_tb
from tickrtl_common import extract_verilog, is_forbidden


def read_rows(path):
    if path.endswith(".jsonl"):
        return [json.loads(l) for l in open(path) if l.strip()]
    if path.endswith(".json"):
        return json.load(open(path))
    csv.field_size_limit(1 << 28)
    return list(csv.DictReader(open(path, newline="")))


def sig(prompt):
    m = re.search(r"Module name:\s*(\w+)(.*?)\n\s*\nPorts:", prompt, re.S)
    return (m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()) if m else None


def check(job):
    rid, comp, tb = job
    code = extract_verilog(comp)
    if not code:
        return rid, "no_module"
    if is_forbidden(code):
        return rid, "forbidden"
    ok, msg = run_tb(code, tb)
    return rid, "pass" if ok else "fail"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapted", required=True)
    ap.add_argument("--seed-dir", default="data", help="dir with train.jsonl, val.jsonl, artifacts.jsonl")
    ap.add_argument("--prompt-col", default="prompt"); ap.add_argument("--completion-col", default="completion")
    ap.add_argument("--out", default="data/adapted_verified.jsonl")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    a = ap.parse_args()
    art = {r["row_id"]: r for r in map(json.loads, open(f"{a.seed_dir}/artifacts.jsonl"))}
    orig = {}
    for n in ("train", "val"):
        for r in map(json.loads, open(f"{a.seed_dir}/{n}.jsonl")):
            orig[r["row_id"]] = r
    by_prompt = {r["prompt"]: k for k, r in orig.items()}
    by_sig = {sig(r["prompt"]): k for k, r in orig.items()}
    rows = read_rows(a.adapted)
    jobs, meta, stats = [], {}, collections.Counter()
    for i, r in enumerate(rows):
        rid = r.get("row_id")
        how = "row_id"
        if rid not in art:
            rid, how = by_prompt.get(r.get(a.prompt_col)), "prompt"
        if rid not in art:
            rid, how = by_sig.get(sig(r.get(a.prompt_col, "") or "")), "signature"
        if rid not in art:
            stats["unmatched"] += 1; continue
        stats["matched_by_" + how] += 1
        key = f"{rid}#{i}"
        jobs.append((key, r[a.completion_col], art[rid]["testbench"]))
        meta[key] = (rid, r)
    kept = 0
    with ProcessPoolExecutor(a.workers) as ex, open(a.out, "w") as f:
        for key, res in ex.map(check, jobs, chunksize=4):
            stats[res] += 1
            if res == "pass":
                rid, r = meta[key]
                f.write(json.dumps({"row_id": rid, "prompt": r[a.prompt_col], "completion": r[a.completion_col],
                                    "family": art[rid]["family"]}) + "\n")
                kept += 1
    print(dict(stats)); print(f"kept {kept} of {len(rows)} adapted rows -> {a.out}")


if __name__ == "__main__":
    main()

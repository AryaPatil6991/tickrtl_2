#!/usr/bin/env python3
"""Turn the held-out validation rows into a FinHardBench-style bench folder (never trained on)."""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tickrtl_common import PROMPT_PREFIX
ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data"); ap.add_argument("--out", default="bench_val")
a = ap.parse_args()
art = {r["row_id"]: r for r in map(json.loads, open(f"{a.data}/artifacts.jsonl"))}
n = 0
for r in map(json.loads, open(f"{a.data}/val.jsonl")):
    d = f"{a.out}/{r['row_id']}"; os.makedirs(d, exist_ok=True)
    assert r["prompt"].startswith(PROMPT_PREFIX)
    open(f"{d}/design_description.txt", "w").write(r["prompt"][len(PROMPT_PREFIX):])
    code = re.search(r"```verilog\n(.*?)```", r["completion"], re.S).group(1)
    open(f"{d}/golden.v", "w").write(code)
    open(f"{d}/testbench.v", "w").write(art[r["row_id"]]["testbench"])
    n += 1
print("wrote", n, "tasks to", a.out)

#!/usr/bin/env python3
"""Build a prompts JSONL (task_id, suite, prompt) from benchmark folders.

  python3 make_prompts.py \
      --suite finhard=$HOME/FinHardBench/bench \
      --suite tick=$HOME/tickrtl/bench \
      --veval $HOME/verilog-eval \
      --out prompts_all.jsonl

Each --suite folder must contain <TASK>/design_description.txt.
--veval points at the NVlabs/verilog-eval clone (spec-to-rtl problems).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tickrtl_common import build_prompt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", action="append", default=[], help="NAME=BENCH_DIR (repeatable)")
    ap.add_argument("--veval", help="path to verilog-eval clone")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit-veval", type=int, default=0, help="use only the first N VerilogEval problems")
    a = ap.parse_args()

    rows = []
    for spec in a.suite:
        name, _, path = spec.partition("=")
        path = os.path.expanduser(path)
        for task in sorted(os.listdir(path)):
            f = os.path.join(path, task, "design_description.txt")
            if os.path.isfile(f):
                rows.append({"task_id": task, "suite": name,
                             "prompt": build_prompt(open(f).read())})
    if a.veval:
        d = os.path.join(os.path.expanduser(a.veval), "dataset_spec-to-rtl")
        probs = sorted(x[:-len("_prompt.txt")] for x in os.listdir(d) if x.endswith("_prompt.txt"))
        if a.limit_veval:
            probs = probs[: a.limit_veval]
        for p in probs:
            rows.append({"task_id": p, "suite": "veval",
                         "prompt": build_prompt(open(os.path.join(d, p + "_prompt.txt")).read())})

    with open(a.out, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    by = {}
    for r in rows:
        by[r["suite"]] = by.get(r["suite"], 0) + 1
    print(f"wrote {len(rows)} prompts to {a.out}: {by}")


if __name__ == "__main__":
    main()

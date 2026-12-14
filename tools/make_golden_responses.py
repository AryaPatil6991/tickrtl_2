#!/usr/bin/env python3
"""Turn golden/reference designs into a fake 'model response' file, to self-test score.py.
A correct pipeline should score about 100% on these.

  python3 make_golden_responses.py --suite finhard=$HOME/FinHardBench/bench \
      --suite tick=$HOME/tickrtl/bench --veval $HOME/verilog-eval --out golden_responses.jsonl
"""
import argparse
import json
import os
import re


def fence(code):
    return "```verilog\n" + code.strip() + "\n```"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", action="append", default=[])
    ap.add_argument("--veval")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="golden")
    a = ap.parse_args()
    rows = []
    for spec in a.suite:
        name, _, path = spec.partition("=")
        path = os.path.expanduser(path)
        for task in sorted(os.listdir(path)):
            g = os.path.join(path, task, "golden.v")
            if os.path.isfile(g):
                rows.append({"task_id": task, "suite": name, "sample": 0, "tag": a.tag,
                             "response": fence(open(g).read())})
    if a.veval:
        d = os.path.join(os.path.expanduser(a.veval), "dataset_spec-to-rtl")
        for f in sorted(os.listdir(d)):
            if f.endswith("_ref.sv"):
                code = open(os.path.join(d, f)).read()
                code = re.sub(r"\bRefModule\b", "TopModule", code)
                rows.append({"task_id": f[:-len("_ref.sv")], "suite": "veval", "sample": 0,
                             "tag": a.tag, "response": fence(code)})
    with open(a.out, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(f"wrote {len(rows)} responses to {a.out}")


if __name__ == "__main__":
    main()

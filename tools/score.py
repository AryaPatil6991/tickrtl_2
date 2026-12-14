#!/usr/bin/env python3
"""Score generated Verilog on the CPU (Icarus Verilog, optional Yosys).

  python3 score.py --responses base_qwen9b.jsonl \
      --suite finhard=$HOME/FinHardBench/bench \
      --suite tick=$HOME/tickrtl/bench \
      --veval $HOME/verilog-eval \
      --out base_scores.csv [--synth] [--jobs 4]

Per sample: syntax_ok, sim_pass, func_pass, latency_pass (TickRTL tasks only), synth_ok.
Reported pass@1 is the mean over samples, averaged equally over tasks.
Simulation passes only if the testbench prints ALL TESTS PASSED (FinHardBench / TickRTL)
or reports 0 mismatches (VerilogEval).
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tickrtl_common import extract_verilog, is_forbidden


def run(cmd, cwd, timeout):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "TIMEOUT"
    except FileNotFoundError as e:
        return 127, f"missing tool: {e}"


def evaluate(job):
    r = job["row"]
    res = {"task_id": r["task_id"], "suite": r["suite"], "sample": r.get("sample", 0),
           "tag": r.get("tag", ""), "code_found": 0, "syntax_ok": 0, "sim_pass": 0,
           "func_pass": 0, "latency_pass": "", "synth_ok": "", "note": ""}
    code = extract_verilog(r.get("response", ""))
    if code is None:
        res["note"] = "no code"
        return res
    res["code_found"] = 1
    if is_forbidden(code):
        res["note"] = "forbidden system task"
        return res
    t = job["timeout"]
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "design.v"), "w") as fh:
            fh.write(code)
        rc, out = run(["iverilog", "-g2012", "-t", "null", "design.v"], d, t)
        if rc != 0:
            res["note"] = "syntax: " + out.strip().splitlines()[0][:120] if out.strip() else "syntax"
            return res
        res["syntax_ok"] = 1

        if r["suite"] == "veval":
            base = os.path.join(job["veval"], "dataset_spec-to-rtl", r["task_id"])
            rc, out = run(["iverilog", "-Wall", "-Winfloop", "-Wno-timescale", "-g2012", "-s", "tb",
                           "-o", "sim.vvp", base + "_test.sv", base + "_ref.sv", "design.v"], d, t)
            if rc != 0:
                res["note"] = "compile with testbench failed"
                return res
            rc, out = run(["vvp", "sim.vvp"], d, t)
            m = re.search(r"Mismatches: (\d+) in (\d+) samples", out)
            ok = bool(m) and int(m.group(1)) == 0 and int(m.group(2)) > 0 and "TIMEOUT" not in out
            res["sim_pass"] = res["func_pass"] = int(ok)
            if not ok:
                res["note"] = (m.group(0) if m else "no verdict")
        else:
            bench = job["suites"].get(r["suite"])
            tb = os.path.join(bench, r["task_id"], "testbench.v") if bench else None
            if not tb or not os.path.isfile(tb):
                res["note"] = "no testbench for task"
                return res
            rc, out = run(["iverilog", "-g2012", "-o", "tb.vvp", "design.v", tb], d, t)
            if rc != 0:
                res["note"] = "compile with testbench failed (module/port names?)"
                return res
            rc, out = run(["vvp", "tb.vvp"], d, t)
            ok = "ALL TESTS PASSED" in out
            res["sim_pass"] = int(ok)
            if "FUNC PASS" in out:
                res["func_pass"] = 1
            elif "FUNC FAIL" in out:
                res["func_pass"] = 0
            else:
                res["func_pass"] = int(ok)
            if "LATENCY PASS" in out:
                res["latency_pass"] = 1
            elif "LATENCY FAIL" in out:
                res["latency_pass"] = 0
            if not ok:
                res["note"] = " | ".join(l for l in out.splitlines() if l.startswith(("FAIL", "LAT")))[:160] or "sim failed"

        if job["synth"] and res["sim_pass"]:
            rc, out = run(["yosys", "-q", "-p", "read_verilog -sv design.v; synth_ecp5 -json s.json"], d, t * 2)
            res["synth_ok"] = int(rc == 0)
    return res


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def summarize(results):
    groups = defaultdict(list)
    for r in results:
        groups[(r["tag"], r["suite"])].append(r)
    lines = []
    hdr = f"{'tag':<8}{'suite':<9}{'tasks':>6}{'samples':>8}{'syntax':>8}{'sim@1':>8}{'any@n':>8}{'func@1':>8}{'lat@1':>8}{'synth':>8}"
    lines.append(hdr)
    summary_rows = []
    for (tag, suite), rows in sorted(groups.items()):
        per = defaultdict(list)
        for r in rows:
            per[r["task_id"]].append(r)

        def macro(key):
            vals = []
            for task_rows in per.values():
                v = [x[key] for x in task_rows if x[key] != ""]
                if v:
                    vals.append(mean(v))
            return mean(vals) if vals else float("nan")

        any_n = mean(1.0 if any(x["sim_pass"] for x in tr) else 0.0 for tr in per.values())
        row = {"tag": tag, "suite": suite, "tasks": len(per), "samples": len(rows),
               "syntax": macro("syntax_ok"), "sim@1": macro("sim_pass"), "any@n": any_n,
               "func@1": macro("func_pass"), "lat@1": macro("latency_pass"), "synth": macro("synth_ok")}
        summary_rows.append(row)

        def f(x):
            return "   n/a" if x != x else f"{100*x:7.1f}%"
        lines.append(f"{tag:<8}{suite:<9}{row['tasks']:>6}{row['samples']:>8}"
                     f"{f(row['syntax'])}{f(row['sim@1'])}{f(row['any@n'])}{f(row['func@1'])}"
                     f"{f(row['lat@1'])}{f(row['synth'])}")
    return "\n".join(lines), summary_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses", action="append", required=True)
    ap.add_argument("--suite", action="append", default=[], help="NAME=BENCH_DIR (repeatable)")
    ap.add_argument("--veval", help="path to verilog-eval clone")
    ap.add_argument("--out", required=True, help="per-sample CSV")
    ap.add_argument("--synth", action="store_true", help="also run Yosys on designs that pass simulation")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--golden-scores", help="per-sample CSV from scoring golden designs; tasks whose "
                    "golden design fails are excluded from the summary (unpassable for any model)")
    a = ap.parse_args()

    suites = {}
    for s in a.suite:
        name, _, path = s.partition("=")
        suites[name] = os.path.abspath(os.path.expanduser(path))
    veval = os.path.abspath(os.path.expanduser(a.veval)) if a.veval else None

    rows = []
    for path in a.responses:
        rows += [json.loads(l) for l in open(path) if l.strip()]
    jobs = [{"row": r, "suites": suites, "veval": veval, "synth": a.synth, "timeout": a.timeout} for r in rows]
    print(f"scoring {len(jobs)} samples with {a.jobs} workers", flush=True)

    results = []
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for i, res in enumerate(ex.map(evaluate, jobs, chunksize=2), 1):
            results.append(res)
            if i % 100 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)

    cols = ["tag", "suite", "task_id", "sample", "code_found", "syntax_ok", "sim_pass",
            "func_pass", "latency_pass", "synth_ok", "note"]
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in results:
            w.writerow({k: r.get(k, "") for k in cols})
    to_summarize = results
    if a.golden_scores:
        bad = set()
        for g in csv.DictReader(open(a.golden_scores)):
            if g["sim_pass"] != "1":
                bad.add((g["suite"], g["task_id"]))
        to_summarize = [r for r in results if (r["suite"], r["task_id"]) not in bad]
        print(f"excluded {len(bad)} task(s) whose golden design fails here: "
              + ", ".join(sorted(t for _, t in bad)))
    text, summary_rows = summarize(to_summarize)
    print(text)
    sum_path = os.path.splitext(a.out)[0] + "_summary.csv"
    with open(sum_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)
    print(f"\nper-sample results: {a.out}\nsummary: {sum_path}")


if __name__ == "__main__":
    main()

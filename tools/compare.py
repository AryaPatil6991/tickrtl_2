#!/usr/bin/env python3
"""Build the final results table (markdown + csv) from per-sample score CSVs.
Usage: compare.py --run base=base_all_scores.csv --run v1=tuned_v1_scores.csv ... [--golden golden_scores.csv]
Suite files may be given per run as name=file1,file2 . Only sample 0 is used for suites with n=1 evaluations
unless --all-samples is set. A task counts as passed only if sim_pass=1 (ALL TESTS PASSED)."""
import argparse, csv, collections, math

def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z*z/n
    c = (p + z*z/(2*n)) / d; h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return (max(0, c-h), min(1, c+h))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append", required=True, help="label=file[,file...]")
    ap.add_argument("--golden", help="golden per-sample CSV; tasks whose golden fails are excluded")
    ap.add_argument("--sample0", action="store_true", help="use only sample 0 per task")
    ap.add_argument("--out", default="results_table")
    a = ap.parse_args()
    bad = set()
    if a.golden:
        for g in csv.DictReader(open(a.golden)):
            if g["sim_pass"] != "1": bad.add((g["suite"], g["task_id"]))
    res = collections.OrderedDict()
    suites = []
    for spec in a.run:
        label, files = spec.split("=", 1)
        rows = []
        for f in files.split(","):
            rows += list(csv.DictReader(open(f)))
        res[label] = rows
        for r in rows:
            if r["suite"] not in suites: suites.append(r["suite"])
    table = []
    for suite in suites:
        for label, rows in res.items():
            rs = [r for r in rows if r["suite"] == suite and (suite, r["task_id"]) not in bad and (not a.sample0 or r["sample"] == "0")]
            if not rs: continue
            per = collections.defaultdict(list)
            for r in rs: per[r["task_id"]].append(r)
            ntask = len(per)
            comp = sum(r["syntax_ok"] == "1" for r in rs)
            ok = sum(r["sim_pass"] == "1" for r in rs)
            synth_ok = sum(r["synth_ok"] == "1" for r in rs if r["sim_pass"] == "1")
            lo, hi = wilson(ok, len(rs))
            table.append(dict(suite=suite, run=label, tasks=ntask, samples=len(rs), compile_pct=100*comp/len(rs),
                              pass_pct=100*ok/len(rs), passed=ok, ci95=f"{100*lo:.0f}-{100*hi:.0f}", synth_of_passed=f"{synth_ok}/{ok}"))
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0].keys())); w.writeheader(); w.writerows(table)
    md = ["| Suite | Run | Tasks | Samples | Compiles % | Passes % | Passed | 95% CI | Synthesizes (of passed) |", "|---|---|---|---|---|---|---|---|---|"]
    for t in table:
        md.append(f"| {t['suite']} | {t['run']} | {t['tasks']} | {t['samples']} | {t['compile_pct']:.1f} | {t['pass_pct']:.1f} | {t['passed']} | {t['ci95']} | {t['synth_of_passed']} |")
    open(a.out + ".md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))

if __name__ == "__main__":
    main()

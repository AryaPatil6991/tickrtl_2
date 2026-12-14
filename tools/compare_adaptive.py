#!/usr/bin/env python3
"""Compare original completions (train.jsonl) with Adaptive-Data rewrites that passed re-verification
(adapted_verified.jsonl), matched by row_id. Writes a markdown table and a PNG chart.
Usage: python3 tools/compare_adaptive.py --train data/train.jsonl --adapted data/adapted_verified.jsonl --out adaptive_compare"""
import argparse, json, re, statistics as st
from collections import defaultdict

def feats(code):
    lines = code.splitlines()
    return {
        "chars": len(code),
        "lines": len(lines),
        "comment_lines": sum(1 for l in lines if l.strip().startswith("//")),
        "always_blocks": len(re.findall(r"\balways\b", code)),
        "valid_mentions": len(re.findall(r"valid", code)),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="data/train.jsonl")
    ap.add_argument("--adapted", default="data/adapted_verified.jsonl")
    ap.add_argument("--out", default="adaptive_compare")
    a = ap.parse_args()
    orig = {r["row_id"]: r for r in map(json.loads, open(a.train))}
    pairs = []
    for r in map(json.loads, open(a.adapted)):
        o = orig.get(r["row_id"])
        if o: pairs.append((r.get("family", "?"), feats(o["completion"]), feats(r["completion"]), o["completion"].strip() == r["completion"].strip()))
    n = len(pairs)
    if not n: raise SystemExit("no matched rows")
    keys = ["chars", "lines", "comment_lines", "always_blocks", "valid_mentions"]
    md = [f"Matched pairs: {n}. Identical after rewrite: {sum(p[3] for p in pairs)}.\n",
          "| Metric | Original (median) | Rewritten (median) | Original (mean) | Rewritten (mean) |", "|---|---|---|---|---|"]
    for k in keys:
        o = [p[1][k] for p in pairs]; w = [p[2][k] for p in pairs]
        md.append(f"| {k} | {st.median(o):.0f} | {st.median(w):.0f} | {st.mean(o):.1f} | {st.mean(w):.1f} |")
    fam = defaultdict(list)
    for f, o, w, _ in pairs: fam[f].append((o["chars"], w["chars"]))
    md += ["", "| Family | n | Median chars original | Median chars rewritten |", "|---|---|---|---|"]
    for f in sorted(fam):
        v = fam[f]; md.append(f"| {f} | {len(v)} | {st.median(x[0] for x in v):.0f} | {st.median(x[1] for x in v):.0f} |")
    open(a.out + ".md", "w").write("\n".join(md) + "\n"); print("\n".join(md))
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        names = sorted(fam); import numpy as np
        x = np.arange(len(names)); w = 0.38
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.bar(x - w/2, [st.median(v[0] for v in fam[f]) for f in names], w, label="original", color="#9ecae1")
        ax.bar(x + w/2, [st.median(v[1] for v in fam[f]) for f in names], w, label="Adaptive Data rewrite", color="#3182bd")
        ax.set_xticks(x); ax.set_xticklabels(names, rotation=30, ha="right")
        ax.set_ylabel("median completion length (characters)")
        ax.set_title(f"Original vs Adaptive Data rewritten completions (n={n}, verified rows only)")
        ax.legend(); fig.tight_layout(); fig.savefig(a.out + ".png", dpi=160); print("wrote", a.out + ".png")
    except Exception as e:
        print("chart skipped:", e)
if __name__ == "__main__": main()

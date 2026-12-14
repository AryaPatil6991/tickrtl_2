#!/usr/bin/env python3
"""Build the verified TickRTL seed dataset.
Every kept row: golden RTL passes its generated testbench, every applicable mutant FAILS the testbench,
golden synthesizes in Yosys, and the description is not near-duplicate of any decontamination text."""
import argparse, csv, json, os, random, re, subprocess, sys, tempfile, shutil, collections
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from verify import check_problem
from fam_arith import PipeArith, FxMul, FxResize
from fam_misc import DelayLine, FieldOps, FindFirstSet, SeqGap, StreamFrameHdr
from tickrtl_common import build_prompt

FAMS = {c().name: c for c in (PipeArith, FxMul, FxResize, DelayLine, FieldOps, FindFirstSet, SeqGap, StreamFrameHdr)}
WEIGHTS = {"pipe_arith": 2, "fx_mul": 1.5, "fx_resize": 1.5, "delay_line": 0.5, "field_ops": 1.5,
           "find_first_set": 1, "seq_gap": 1, "stream_frame_hdr": 1.5}


def shingles(text, n=8):
    w = re.findall(r"[a-z0-9_]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))}


def load_decon(dirs):
    out = []
    for d in dirs:
        for root, _, files in os.walk(d):
            for f in files:
                if f in ("design_description.txt", "golden.v") or f.endswith("_prompt.txt"):
                    out.append((os.path.join(root, f), shingles(open(os.path.join(root, f), errors="ignore").read())))
    return out


def synth_ok(v, top):
    d = tempfile.mkdtemp(prefix="sy_")
    try:
        open(f"{d}/m.v", "w").write(v)
        r = subprocess.run(["yosys", "-q", "-p", f"read_verilog {d}/m.v; synth -top {top}"],
                           capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def work(job):
    fam, seed, variant, do_synth = job
    rng = random.Random(seed)
    F = FAMS[fam]()
    p = F.sample_params(rng)
    try:
        pr = F.build(p, rng, variant)
        ok, msg = check_problem(pr)
        if ok and do_synth and not synth_ok(pr.golden, pr.module):
            ok, msg = False, "yosys synth failed"
    except Exception as e:
        return dict(fam=fam, seed=seed, ok=False, msg=f"EXC {e!r}")
    return dict(fam=fam, seed=seed, ok=ok, msg=msg, key=(fam, pr.signature, p.get("style"), variant),
                params=json.dumps(p, default=str), module=pr.module, desc=pr.description, golden=pr.golden,
                tb=pr.tb, L=pr.L, nmut=len(pr.mutants), mutants=list(pr.mutants))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1100)
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--decon", action="append", default=[], help="dir with FinHardBench / TickRTL-ITCH tasks")
    ap.add_argument("--decon-thresh", type=float, default=0.30)
    ap.add_argument("--no-synth", action="store_true")
    ap.add_argument("--val-frac", type=float, default=0.05)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tot = sum(WEIGHTS.values())
    quota = {f: int(round(a.n * 1.35 * WEIGHTS[f] / tot)) for f in FAMS}  # oversample: some rows are dropped
    jobs = []
    s = a.seed * 1000
    for f, q in quota.items():
        for i in range(q * 3):  # extra candidates; duplicates/failures are discarded
            jobs.append((f, s, i % 2, not a.no_synth)); s += 1
    decon = load_decon(a.decon)
    print(f"{len(jobs)} candidates, {len(decon)} decon texts", flush=True)
    kept, seen, per_fam, stats = [], set(), collections.Counter(), collections.Counter()
    target = {f: int(round(a.n * WEIGHTS[f] / tot)) + 1 for f in FAMS}
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(work, jobs, chunksize=4):
            fam = r["fam"]
            if not r["ok"]:
                stats["fail:" + fam] += 1
                if stats["fail:" + fam] <= 3:
                    print("drop", fam, r["msg"][:120], flush=True)
                continue
            if r["key"] in seen:
                stats["dup"] += 1; continue
            if per_fam[fam] >= target[fam]:
                continue
            sh = shingles(r["desc"] + r["golden"])
            worst = max((len(sh & d) / max(1, min(len(sh), len(d))) for _, d in decon), default=0)
            if worst > a.decon_thresh:
                stats["decon"] += 1; continue
            seen.add(r["key"]); per_fam[fam] += 1
            r["decon"] = worst
            kept.append(r)
    random.Random(a.seed).shuffle(kept)
    for i, r in enumerate(kept):
        r["row_id"] = f"tr{i:05d}"
        r["prompt"] = build_prompt(r["desc"])
        r["completion"] = "```verilog\n" + r["golden"].rstrip() + "\n```"
    nval = max(20, int(len(kept) * a.val_frac))
    val, train = kept[:nval], kept[nval:]

    def dump(rows, name):
        with open(f"{a.out}/{name}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps({"row_id": r["row_id"], "prompt": r["prompt"], "completion": r["completion"],
                                    "family": r["fam"]}) + "\n")
    dump(train, "train"); dump(val, "val")
    for name, rows in (("train", train), ("val", val)):
        with open(f"{a.out}/{name}.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["row_id", "prompt", "completion"])
            for r in rows:
                w.writerow([r["row_id"], r["prompt"], r["completion"]])
    with open(f"{a.out}/artifacts.jsonl", "w") as f:
        for r in kept:
            f.write(json.dumps({"row_id": r["row_id"], "family": r["fam"], "module": r["module"], "params": r["params"],
                                "testbench": r["tb"], "mutants_killed": r["mutants"]}) + "\n")
    with open(f"{a.out}/verification_report.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["row_id", "family", "module", "latency", "mutants_killed", "max_decon_overlap", "params"])
        for r in kept:
            w.writerow([r["row_id"], r["fam"], r["module"], r["L"], r["nmut"], f"{r['decon']:.3f}", r["params"]])
    lens = sorted(len(r["completion"]) for r in kept)
    fams = collections.Counter(r["fam"] for r in kept)
    lat = collections.Counter(r["L"] for r in kept)
    with open(f"{a.out}/dataset_stats.json", "w") as f:
        json.dump(dict(rows=len(kept), train=len(train), val=len(val), families=fams, latency=lat, drops=stats,
                       completion_chars_median=lens[len(lens) // 2] if lens else 0), f, indent=1, default=str)
    print("kept", len(kept), "train", len(train), "val", len(val)); print(dict(fams)); print(dict(stats))


if __name__ == "__main__":
    main()

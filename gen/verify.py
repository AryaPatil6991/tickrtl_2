import os, subprocess, tempfile, shutil

def run_tb(module_v, tb_v, timeout=30):
    d = tempfile.mkdtemp(prefix="tv_")
    try:
        open(f"{d}/dut.v", "w").write(module_v)
        open(f"{d}/tb.v", "w").write(tb_v)
        c = subprocess.run(["iverilog", "-g2012", "-o", f"{d}/a.out", f"{d}/tb.v", f"{d}/dut.v"],
                           capture_output=True, text=True, timeout=timeout)
        if c.returncode:
            return False, "COMPILE: " + c.stderr[:300]
        r = subprocess.run(["vvp", f"{d}/a.out"], capture_output=True, text=True, timeout=timeout, cwd=d)
        return ("ALL TESTS PASSED" in r.stdout and "TIMEOUT" not in r.stdout), r.stdout[-200:]
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    finally:
        shutil.rmtree(d, ignore_errors=True)

def check_problem(pr):
    ok, msg = run_tb(pr.golden, pr.tb)
    if not ok:
        return False, "golden: " + msg
    for name, src in pr.mutants.items():
        mok, _ = run_tb(src, pr.tb)
        if mok:
            return False, f"mutant {name} survived"
    return True, "ok"

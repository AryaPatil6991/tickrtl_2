import sys, random, importlib
sys.path.insert(0, ".")
from verify import check_problem
fam_mod, cls, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
F = getattr(importlib.import_module(fam_mod), cls)()
rng = random.Random(1)
bad = 0
for i in range(n):
    p = F.sample_params(rng)
    pr = F.build(p, rng, i % 2)
    ok, msg = check_problem(pr)
    if not ok:
        bad += 1
        print("FAIL", p, msg)
print(cls, "fail", bad, "of", n)

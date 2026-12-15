import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=360) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("rounds", len(rnds))
mods = {"low7 (at snapshot)": M.make_sim(1, 1, "revert:7:1.0"), "late0": M2.make_late(chain, 0)}
for d in (5, 10, 15, 19): mods[f"late{d}"] = M2.make_late(chain, d)
mods["late19+roll.1"] = M2.make_late(chain, 19, roll_w=0.1); mods["late19_latest"] = M2.make_late(chain, 19, burn_fn=lambda v, S, n, f: f["latest"]); mods["late19_today"] = M2.make_late(chain, 19, burn_fn=lambda v, S, n, f: np.minimum(f["today"], f["latest"]))
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/late.parquet")
print(f"{'model':20s} {'n':>4s} {'mean':>8s} {'worst':>8s} {'max':>8s} {'median':>8s} {'won%':>5s}")
for m in mods:
    e = ((df.hurdle - df[m]) / 1e6).dropna()
    print(f"{m:20s} {len(e):4d} {e.mean():8.4f} {e.min():8.4f} {e.max():8.4f} {e.median():8.4f} {100 * (e > 0).mean():5.0f}")

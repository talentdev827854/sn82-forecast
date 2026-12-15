"""Young-subnet price drift (walk-forward, learned only from data before each origin)."""
import sys, os; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models3 as M3
OFF = int(os.environ.get("OFF", 0)); EDGES = tuple(float(x) for x in os.environ.get("EDGES", "3,14,60").split(","))
M3.AGE_EDGES = EDGES
chain = harness.Chain(offset=OFF)
rnds = [r for r in backtest.rounds(chain, every=360, offset=OFF) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
mods = {f"ad{a}": M3.make_late_tail(chain, 19, roll_w=0.1, age_drift=a, full_burn=1.0) for a in (0.0, 0.5, 1.0)}
df = backtest.run(chain, rnds, mods); tag = "_".join(str(int(e)) for e in EDGES)
df.to_parquet(f"research/exp4_{OFF}_{tag}.parquet")
df = df.dropna(subset=list(mods)); df["day"] = (df.S - harness.ANCHOR) // 7200
for m in mods:
    e = (df.hurdle - df[m]) / 1e6
    print(f"{m:6s} n {len(df)} edge {e.mean():+.4f} worst {e.min():+.4f} by day {e.groupby(df.day).mean().round(3).values}")

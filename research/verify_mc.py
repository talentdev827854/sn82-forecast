"""The production function itself (not the research copy): old vs new on every resolved round of the main grid."""
import sys, time; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, harness, backtest, models3 as M3
chain = harness.Chain(offset=0)
rnds = [r for r in backtest.rounds(chain, every=360) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
old = M3.make_late_tail(chain, 19, roll_w=0.1, age_drift=0.0, full_burn=1.0); new = M3.make_late_tail(chain, 19, roll_w=0.1, age_drift=0.0, full_burn=1.0, young_sd=0.5, young_age=30.0, paths=300)
t0 = time.time(); df = backtest.run(chain, rnds, {"old": old, "new": new}).dropna(subset=["old", "new"]); dt = time.time() - t0
df["day"] = (df.S - harness.ANCHOR) // 7200
for m in ("old", "new"):
    e = (df.hurdle - df[m]) / 1e6; print(m, "rounds", len(df), "edge %+.4f worst %+.4f" % (e.mean(), e.min()), "by day", e.groupby(df.day).mean().round(3).values)
print("new better on %.0f%% of rounds; %.1f s per round for both models" % (100 * (df.new < df.old).mean(), dt / len(df)))
r = rnds[-1]; a = new(chain.view(r["S"]), r); b = new(chain.view(r["S"]), r); print("repeatable:", a == b)

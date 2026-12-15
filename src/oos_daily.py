"""Daily out-of-sample check: score the production models on every mock round resolved since the last run.
Rounds with snapshot after 9617181 (2026-11-30) were never used for tuning. Appends to out/oos_live.parquet."""
import sys, os; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models2 as M2, production
OUT = "/home/user/Documents/sn82-forecast/out/oos_live.parquet"; TUNED_UNTIL = 9617181
chain = harness.Chain(offset=0)
old = pd.read_parquet(OUT) if os.path.exists(OUT) else None
seen = set(old.S) if old is not None else set()
rnds = [r for r in backtest.rounds(chain, every=360) if r["S"] > TUNED_UNTIL and r["S"] not in seen and chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
mods = {"snap": production.best(), "late": M2.make_late(chain, 19, roll_w=0.1)}
if rnds:
    df = backtest.run(chain, rnds, mods)
    old = df if old is None else pd.concat([old, df]).sort_values("S").reset_index(drop=True)
    old.to_parquet(OUT)
if old is None: print("oos: no resolved rounds yet"); sys.exit()
d = old.dropna(subset=list(mods)); day = d.date.str[:5]
print(f"oos: {len(rnds)} new, {len(d)} total rounds since tuning ended")
for m in mods:
    e = (d.hurdle - d[m]) / 1e6
    print(f"oos {m:5s} mean edge {e.mean():+.4f} worst {e.min():+.4f} max {e.max():+.4f} won {100 * (e > 0).mean():.0f}%  by day: {e.groupby(day).mean().round(3).to_dict()}")

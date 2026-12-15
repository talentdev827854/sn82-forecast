import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models2 as M2, models3 as M3
dfs = []
for off in (0, 180):
    chain = harness.Chain(offset=off)
    rnds = [r for r in backtest.rounds(chain, every=360, offset=off) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
    mods = {"prod": M2.make_late(chain, 19, roll_w=0.1), "age": M3.make_late_tail(chain, full_burn=0), "burn": M3.make_late_tail(chain, age_drift=0),
            "both": M3.make_late_tail(chain), "both_a.5": M3.make_late_tail(chain, age_drift=0.5), "both_b.5": M3.make_late_tail(chain, full_burn=0.5),
            "both_b2": M3.make_late_tail(chain, full_burn=2.0), "both_lb25": M3.make_late_tail(chain, lookback_days=25), "both_r0": M3.make_late_tail(chain, roll_w=0.0)}
    dfs.append(backtest.run(chain, rnds, mods)); print("offset", off, len(rnds), "last learned", mods["both"].last, flush=True)
df = pd.concat(dfs).sort_values("S").reset_index(drop=True).dropna(subset=list(mods)); df.to_parquet("out/bt19.parquet")
day = (df.S - harness.ANCHOR) // 7200
print(f"{'model':10s} {'n':>4s} {'mean':>7s} {'worst':>7s} {'max':>7s} {'>prod%':>6s}  L/M/N edge vs roll        edge by origin day")
for m in mods:
    e = (df.hurdle - df[m]) / 1e6; g = [round(float((df['roll|' + k] - df[m + '|' + k]).mean() / 1e6), 4) for k in ("large", "mid", "near")]
    print(f"{m:10s} {len(e):4d} {e.mean():7.4f} {e.min():7.4f} {e.max():7.4f} {100 * (df[m] < df['prod']).mean():6.0f}  {g}  {e.groupby(day).mean().round(3).values}")

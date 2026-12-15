import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models2 as M2, models3 as M3
dfs = []
for off in (0, 180):
    chain = harness.Chain(offset=off)
    rnds = [r for r in backtest.rounds(chain, every=360, offset=off) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
    mods = {"late": M2.make_late(chain, 19, roll_w=0.1), "drift1": M3.make_late_drift(chain, strength=1.0), "drift.5": M3.make_late_drift(chain, strength=0.5),
            "drift1.5": M3.make_late_drift(chain, strength=1.5), "drift1_b3": M3.make_late_drift(chain, bins=3), "drift1_b8": M3.make_late_drift(chain, bins=8),
            "drift1_lb14": M3.make_late_drift(chain, lookback_days=14)}
    dfs.append(backtest.run(chain, rnds, mods)); print("offset", off, len(rnds), flush=True)
df = pd.concat(dfs).sort_values("S").reset_index(drop=True).dropna(subset=list(mods)); df.to_parquet("out/bt17.parquet")
day = (df.S - harness.ANCHOR) // 7200
print(f"{'model':12s} {'n':>4s} {'mean':>8s} {'worst':>8s} {'max':>8s} {'beats late%':>11s}  L / M / N edge   daily means")
for m in mods:
    e = (df.hurdle - df[m]) / 1e6; g = [((df['roll|' + k] - df[m + '|' + k]).mean() / 1e6).round(4) for k in ("large", "mid", "near")]
    print(f"{m:12s} {len(e):4d} {e.mean():8.4f} {e.min():8.4f} {e.max():8.4f} {100 * (df[m] < df['late']).mean():11.0f}  {g}  {e.groupby(day).mean().round(3).values}")

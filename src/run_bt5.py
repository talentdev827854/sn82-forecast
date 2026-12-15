import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
k = dict(same_regime=True, min_pairs=300)
mods = {"production": production.best(),
        "mcb_h1": M.make_mc_burn(horizon_pairs=1, lookback_days=10, **k), "mcb_h2": M.make_mc_burn(horizon_pairs=2, lookback_days=10, **k),
        "mcb_h3": M.make_mc_burn(horizon_pairs=3, lookback_days=10, **k), "mcb_h1_lb5": M.make_mc_burn(horizon_pairs=1, lookback_days=5, **k),
        "mcb_h2_geo": M.make_mc_burn(horizon_pairs=2, lookback_days=10, agg="geo", **k)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt5.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in mods})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll"] + list(mods)})

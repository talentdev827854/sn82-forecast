import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
mods = dict(a.split("=") for a in []) 
mods = {"production": production.best(), "mcb": M.make_mc_burn(), "mcb_lb10": M.make_mc_burn(lookback_days=10), "mcb_h3": M.make_mc_burn(horizon_pairs=3),
        "mcb_regime": M.make_mc_burn(same_regime=True), "mcb_geo": M.make_mc_burn(agg="geo"), "mcb_s07": M.make_mc_burn(strength=0.7),
        "ens_mcb_prod": M.ensemble(M.make_mc_burn(), production.best())}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt4.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in ["production", "mcb", "ens_mcb_prod"]})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "production", "mcb", "mcb_geo", "ens_mcb_prod"]})

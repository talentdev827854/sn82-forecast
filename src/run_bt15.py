import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
import importlib
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=720) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
low7 = M.make_sim(1, 1, "revert:7:1.0")
G = lambda kept, **k: M.make_guarded(hedge=production.drift_ensemble(), h_days=3, lookback_days=6, margin=0.05, kept=kept, **k)
mods = {"low7": low7, "production_old": production.best(), "g_low7": G(low7), "g_low7+roll.9": G(M.blend(low7, M.roll, .9)), "g_low7+roll.85": G(M.blend(low7, M.roll, .85)),
        "low7+roll.9": M.blend(low7, M.roll, .9), "low7+roll.95": M.blend(low7, M.roll, .95), "low7+carry.9": M.blend(low7, M.carry, .9)}
kept = {k: [] for k in mods}
orig = backtest.run
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt15.parquet")
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
d = df.copy(); d["e_old"] = d["hurdle"] - d["production_old"] if "hurdle" in d else 0
print(df.columns.tolist()[:12])

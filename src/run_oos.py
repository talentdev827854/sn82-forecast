"""Out-of-period check: rounds entirely BEFORE the Nov 23 rule change (quantile gate).
The roll baseline does not exist there, so the hurdle is carry; plain simulator is shown as the roll stand-in."""
import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M
chain = harness.Chain()
allr = backtest.rounds(chain, every=1800)
pre = [r for r in allr if chain.snaps[r["S"]].get("EmissionBarRank", 0) == 0 and chain.snaps[r["T"]].get("EmissionBarRank", 0) == 0 and r["S"] - 7 * 7200 >= chain.blocks[0]]
print("grid", len(chain.blocks), "from block", chain.blocks[0], "| pre-change rounds with 7 days of prior history:", len(pre))
S = lambda d, w, bk=20: M.make_sim(1, bk, f"revert:{d}:{w}")
mods = {"sim_plain_b1": M.make_sim(1, 1), "sim_plain_b20": M.make_sim(1, 20), "rev7_10": S(7, 1.0), "rev7_10_b1": S(7, 1.0, 1), "rev5_10_b1": S(5, 1.0, 1), "rev10_10_b1": S(10, 1.0, 1), "rev7_05_b1": S(7, 0.5, 1)}
df = backtest.run(chain, pre, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/oos.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["carry"] + list(mods), "pre-change rounds (hurdle = carry)")
d = df.copy(); d["hurdle"] = np.minimum(d.carry, np.minimum(d.sim_plain_b1, d.sim_plain_b20))
backtest.summarise(d, list(mods), "same rounds, hurdle = best of carry and plain simulator each round (stricter stand-in for roll)")
print("per-day mean edge vs stricter hurdle:", {m: [int(v) for v in (d.hurdle - d[m]).groupby(d.day).mean().values] for m in ["rev7_10_b1", "rev7_10"]})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["carry", "sim_plain_b1", "rev7_10_b1"]})

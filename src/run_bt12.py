import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
every = int(sys.argv[1]) if len(sys.argv) > 1 else 720
rnds = [r for r in backtest.rounds(chain, every=every) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
Q = lambda d, q, bk=1: M.make_sim(1, bk, f"q:{d}:{q}")
mods = {"low7 (current primary)": M.make_sim(1, 1, "revert:7:1.0"), "q7_05": Q(7, .05), "q7_10": Q(7, .10), "q7_20": Q(7, .20), "q7_30": Q(7, .30), "q7_50": Q(7, .50),
        "q5_20": Q(5, .20), "q10_20": Q(10, .20), "q14_20": Q(14, .20), "q10_10": Q(10, .10), "q7_20_b3": Q(7, .20, 3)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt12.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in mods})

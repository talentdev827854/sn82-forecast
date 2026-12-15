import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=720) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
low7 = M.make_sim(1, 1, "revert:7:1.0"); best = production.best()
mods = {"low7": low7, "production_new": best}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt16.parquet")
backtest.summarise(df, ["roll", "carry"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll", "carry"] + list(mods), "rounds with >= 3 days of in-regime history")
df["edge"] = df.hurdle - df.production_new; df["day"] = (df.S - harness.ANCHOR) // 7200
days = df.groupby("day").edge.mean().values; rng = np.random.default_rng(0)
bs = [rng.choice(days, len(days)).mean() for _ in range(5000)]
print("days", len(days), "day-bootstrap 90%:", np.percentile(bs, [5, 50, 95]).round(0), "daily means:", days.round(0))

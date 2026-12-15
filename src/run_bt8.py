import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
R = lambda bs, **k: M.ensemble(*[M.make_drift(burn_k=b, h_days=h, burn_stat=bs, **k) for b in (20, 1) for h in (3, 2)])
mods = {"production": production.best(),
        "sim_rev7_05": M.make_sim(1, 20, "revert:7:0.5"), "sim_rev7_10": M.make_sim(1, 20, "revert:7:1.0"),
        "rev7_05": R("revert:7:0.5"), "rev7_10": R("revert:7:1.0"), "rev7_075": R("revert:7:0.75"), "rev3_05": R("revert:3:0.5"), "rev5_05": R("revert:5:0.5"), "rev10_05": R("revert:10:0.5"),
        "rev7_05_s12": R("revert:7:0.5", shrink=1.2)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt8.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [None if v != v else int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in ["production", "rev7_05", "rev7_10", "rev3_05"]})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "production", "sim_rev7_05", "rev7_05", "rev7_10"]})

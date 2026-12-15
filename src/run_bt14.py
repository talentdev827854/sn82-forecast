import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=720) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
L = "revert:7:1.0"; low7 = M.make_sim(1, 1, L)
D = lambda h, sh, lb=10: M.make_drift(burn_k=1, h_days=h, lookback_days=lb, shrink=sh, burn_stat=L)
mods = {"low7": low7, "production": production.best(),
        "dl_h3_1": D(3, 1.0), "dl_h3_.5": D(3, .5), "dl_h2_1": D(2, 1.0), "dl_h2_.5": D(2, .5), "dl_h1_.5": D(1, .5), "dl_h3_.5_lb5": D(3, .5, 5),
        "low7+roll(.8)": M.blend(low7, M.roll, .8), "low7+roll(.9)": M.blend(low7, M.roll, .9),
        "low7+mom3d": M.ensemble(low7, M2.make_custom(None, M2.momentum(.3, 3))),
        "low7+low14": M.ensemble(low7, M.make_sim(1, 1, "revert:14:1.0")), "low5": M.make_sim(1, 1, "revert:5:1.0"), "low10": M.make_sim(1, 1, "revert:10:1.0")}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt14.parquet")
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in mods})

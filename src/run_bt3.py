import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M
chain = harness.Chain(); rnds = [r for r in backtest.rounds(chain) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rank-regime rounds", len(rnds))
d20, d1 = M.make_drift(burn_k=20), M.make_drift(burn_k=1)
mods = {"drift_b20": d20, "drift_b1": d1, "ens_drift": M.ensemble(d20, d1), "drift_b5": M.make_drift(burn_k=5),
        "ens_drift_h2h3": M.ensemble(d20, d1, M.make_drift(burn_k=20, h_days=2), M.make_drift(burn_k=1, h_days=2)),
        "gbm_b20": M.make_gbm(burn_k=20), "gbm_b1": M.make_gbm(burn_k=1),
        "ens_all": M.ensemble(d20, d1, M.make_gbm(burn_k=20), M.make_gbm(burn_k=1))}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt3.parquet")
with pd.option_context("display.width", 250, "display.float_format", "{:,.0f}".format):
    print(df[["date", "carry", "roll", "hurdle"] + list(mods)].to_string(index=False))
backtest.summarise(df, ["carry", "roll"] + list(mods), "current rule, all 7 rounds")
backtest.summarise(df.iloc[2:], ["carry", "roll"] + list(mods), "rounds with >=3 days of in-regime history (last 5)")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "ens_drift", "gbm_b20", "ens_all"]})

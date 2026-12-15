import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M
chain = harness.Chain(); rnds = [r for r in backtest.rounds(chain) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rank-regime rounds", len(rnds))
mods = {"sim_p1_b20": M.make_sim(1, 20),
        "drift_h3": M.make_drift(h_days=3), "drift_h3_s07": M.make_drift(h_days=3, shrink=0.7), "drift_h3_s05": M.make_drift(h_days=3, shrink=0.5),
        "drift_h2": M.make_drift(h_days=2), "drift_h1": M.make_drift(h_days=1), "drift_h3_lb5": M.make_drift(h_days=3, lookback_days=5),
        "drift_h3_b1": M.make_drift(h_days=3, burn_k=1)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt2.parquet")
with pd.option_context("display.width", 250, "display.float_format", "{:,.0f}".format):
    print(df[["date", "carry", "roll", "hurdle"] + list(mods)].to_string(index=False))
backtest.summarise(df, ["carry", "roll"] + list(mods), "current rule")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["carry", "roll", "sim_p1_b20", "drift_h3", "drift_h3_s07"]})

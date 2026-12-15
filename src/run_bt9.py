import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
S = lambda d, w, bk=20, pk=1: M.make_sim(pk, bk, f"revert:{d}:{w}")
prod = production.best()
mods = {"production": prod, "rev7_10": S(7, 1.0), "rev3_10": S(3, 1.0), "rev5_10": S(5, 1.0), "rev10_10": S(10, 1.0), "rev14_10": S(14, 1.0),
        "rev7_08": S(7, 0.8), "rev7_10_b1": S(7, 1.0, 1), "rev7_10_p3": S(7, 1.0, 20, 3),
        "ens_rev7_prod": M.ensemble(S(7, 1.0), prod), "ens_rev5_7_10": M.ensemble(S(5, 1.0), S(7, 1.0), S(10, 1.0)),
        "ens_rev_multi_prod": M.ensemble(S(5, 1.0), S(7, 1.0), S(10, 1.0), prod)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt9.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [None if v != v else int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in ["production", "rev7_10", "rev10_10", "ens_rev7_prod", "ens_rev_multi_prod"]})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "production", "rev7_10", "rev10_10", "ens_rev7_prod", "ens_rev_multi_prod"]})

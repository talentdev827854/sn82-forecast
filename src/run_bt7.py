import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
P = lambda **k: M.ensemble(M.make_drift_pos(burn_k=20, **k), M.make_drift_pos(burn_k=1, **k))
G = lambda **k: M.ensemble(*[M.make_drift(burn_k=b, h_days=h, **k) for b in (20, 1) for h in (3, 2)])
mods = {"production": production.best(), "pos": P(), "pos_prior10": P(prior=10), "pos_prior150": P(prior=150), "pos_s12": P(shrink=1.2), "pos_lb5": P(lookback_days=5),
        "grp_s12": G(shrink=1.2), "grp_s14": G(shrink=1.4), "grp_lb5": G(lookback_days=5), "grp_lb7": G(lookback_days=7)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt7.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [None if v != v else int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in ["production", "pos", "grp_s12", "grp_lb5"]})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll"] + list(mods)})

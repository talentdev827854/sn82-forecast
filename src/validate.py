"""Wider validation of the production model: rounds started 4x per day, per-group results,
day-block bootstrap of the mean edge, and ablations."""
import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "| rank-regime rounds (4 per day):", len(rnds))
mods = {"production": production.best(), "old_production_drift": production.drift_ensemble(), "low7_only": M.make_sim(1, 1, "revert:7:1.0"), "sim_only": M.ensemble(M.make_sim(1, 20), M.make_sim(1, 1)),
        "drift_no_ensemble": M.make_drift(burn_k=20, h_days=3), "drift_half_strength": M.ensemble(M.make_drift(burn_k=20, shrink=.5), M.make_drift(burn_k=1, shrink=.5))}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/validate.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["carry", "roll"] + list(mods), "all rank-regime rounds")
late = df[df.S >= rnds[0]["S"] + 3 * 7200]
backtest.summarise(late, ["carry", "roll"] + list(mods), "rounds with >= 3 days of in-regime history")
rng = np.random.default_rng(0)
for label, d in (("all", df), ("with history", late)):
    edge = (d.hurdle - d.production).groupby(d.day).mean(); days = edge.index.values
    boots = [edge.loc[rng.choice(days, len(days))].mean() for _ in range(4000)]
    print(f"production mean edge [{label}]: {edge.mean():,.0f} micronats over {len(days)} days; 90% day-bootstrap interval {np.percentile(boots, 5):,.0f} .. {np.percentile(boots, 95):,.0f}; days won {int((edge > 0).sum())}/{len(days)}")
print("per-day mean edge (micronats):", {int(k): int(v) for k, v in (df.hurdle - df.production).groupby(df.day).mean().items()})
for g in ("large", "mid", "near"):
    print(f"group {g}: mean error", {m: round(late[f"{m}|{g}"].mean()) for m in ["carry", "roll", "sim_only", "production"]})

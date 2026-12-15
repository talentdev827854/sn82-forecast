import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
ev = M.make_events()
mods = {"production": production.best(), "events": ev, "events_x15": M.make_events(scale=1.5), "events_x2": M.make_events(scale=2.0), "events_geo": M.make_events(agg="geo"),
        "events_drift": M.make_events(drift=True), "ens_ev_prod": M.ensemble(M.make_events(drift=True), production.best())}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt6.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
print("last event rates:", ev.last)
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [None if v != v else int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in mods})
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll"] + list(mods)})

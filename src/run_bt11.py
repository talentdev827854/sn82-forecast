import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
prod = production.best(); rev = M.make_sim(1, 1, "revert:7:1.0"); kept = []
g21 = M.make_guarded(hedge=prod, primary_weight=2)
def g21t(view, rnd):
    p = g21(view, rnd); kept.append(g21.last["primary_kept"]); return p
mods = {"production_old": prod, "rev7_10_b1": rev, "ens_1to1": M.ensemble(rev, prod), "ens_2to1": M.ensemble(rev, rev, prod), "ens_3to1": M.ensemble(rev, rev, rev, prod),
        "guarded_2to1": g21t, "guarded_1to1": M.make_guarded(hedge=prod, primary_weight=1), "ens_rev_b1_b20_prod": M.ensemble(rev, M.make_sim(1, 20, "revert:7:1.0"), prod)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt11.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
late = df[df.S >= rnds[0]["S"] + 3 * 7200]
backtest.summarise(late, ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("guard kept the 7-day-low member in", sum(kept), "of", len(kept), "rounds")
rng = np.random.default_rng(0)
for m in ("guarded_2to1", "rev7_10_b1"):
    for label, d in (("all", df), ("with history", late)):
        e = (d.hurdle - d[m]).groupby(d.day).mean(); days = e.index.values
        bs = [e.loc[rng.choice(days, len(days))].mean() for _ in range(4000)]
        print(f"{m} [{label}]: mean edge {e.mean():,.0f}; 90% day-bootstrap {np.percentile(bs, 5):,.0f} .. {np.percentile(bs, 95):,.0f}; days won {int((e > 0).sum())}/{len(days)}; per day {[int(v) for v in e.values]}")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "production_old", "rev7_10_b1", "guarded_2to1"]})

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
prod = production.best(); picks = {}
def traced(name, m):
    def f(view, rnd):
        p = m(view, rnd); picks.setdefault(name, []).append(getattr(m, "last", {}).get("picked")); return p
    return f
ada = M.make_adaptive(); 
mods = {"production": prod, "rev7_10_b1": M.make_sim(1, 1, "revert:7:1.0"), "ada_top2": traced("ada_top2", ada), "ada_top1": M.make_adaptive(top=1), "ada_top3": M.make_adaptive(top=3),
        "ada_h2": M.make_adaptive(h_days=2), "ada_lb10": M.make_adaptive(lookback_days=10), "ens_ada_prod": M.ensemble(M.make_adaptive(), prod)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt10.parquet")
df["day"] = (df.S - harness.ANCHOR) // 7200
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
print("per-day mean edge:", {m: [None if v != v else int(v) for v in (df.hurdle - df[m]).groupby(df.day).mean().values] for m in ["production", "rev7_10_b1", "ada_top2", "ens_ada_prod"]})
print("settings picked by ada_top2 (first, middle, last round):", picks["ada_top2"][0], "|", picks["ada_top2"][len(rnds) // 2], "|", picks["ada_top2"][-1])
# pre-change period: does the adaptive pick avoid the 'low' settings there?
pre = [r for r in backtest.rounds(chain, every=3600) if chain.snaps[r["S"]].get("EmissionBarRank", 0) == 0 and chain.snaps[r["T"]].get("EmissionBarRank", 0) == 0 and r["S"] - 10 * 7200 >= chain.blocks[0]]
a2 = M.make_adaptive(); pk = []
for r in pre:
    a2(chain.view(r["S"]), r); pk.append(tuple(a2.last["picked"][0]) if getattr(a2, "last", None) else None)
print("pre-change rounds:", len(pre), "| top pick counts:", pd.Series(pk).value_counts().to_dict())

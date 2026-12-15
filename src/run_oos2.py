import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, production
chain = harness.Chain(offset=0)
rnds = [r for r in backtest.rounds(chain, every=360, offset=0) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "last block", max(chain.blocks), "rounds", len(rnds), "last S", rnds[-1]["S"], flush=True)
old = pd.read_parquet("out/bt200_all.parquet"); seen = set(old.S)
new = [r for r in rnds if r["S"] not in seen]
print("new rounds", len(new), flush=True)
mods = {"snap": production.best(), "late": M2.make_late(chain, 19, roll_w=0.1)}
df = backtest.run(chain, new, mods); df.to_parquet("out/oos_dec.parquet")
df = df.dropna(subset=list(mods))
for m in ["roll", "carry"] + list(mods):
    e = (df.hurdle - df[m]) / 1e6
    print(f"{m:8s} n={len(e)} mean={e.mean():.4f} worst={e.min():.4f} max={e.max():.4f} won={100*(e>0).mean():.0f}%")
df["day"] = df.date.str[:5]
print(df.groupby("day").apply(lambda x: pd.Series({"n": len(x), "hurdle": x.hurdle.mean()/1e6, "snap": (x.hurdle-x.snap).mean()/1e6, "late": (x.hurdle-x.late).mean()/1e6})).round(4))

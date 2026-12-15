import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, production
dfs = []
for off in (0, 180):
    chain = harness.Chain(offset=off)
    rnds = [r for r in backtest.rounds(chain, every=360, offset=off) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
    print("offset", off, "grid", len(chain.blocks), "rounds", len(rnds), flush=True)
    mods = {"at snapshot (previous production)": production.best(), "late19": M2.make_late(chain, 19), "late commit (new production)": M2.make_late(chain, 19, roll_w=0.1),
            "late19+roll.2": M2.make_late(chain, 19, roll_w=0.2), "late15+roll.1": M2.make_late(chain, 15, roll_w=0.1)}
    dfs.append(backtest.run(chain, rnds, mods))
df = pd.concat(dfs).sort_values("S").reset_index(drop=True); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt200_all.parquet")
df = df.dropna(subset=list(mods))
idx = np.unique(np.round(np.linspace(0, len(df) - 1, 200)).astype(int)); d = df.iloc[idx]
print("available", len(df), "chosen", len(d), "blocks", d.S.min(), "..", d.S.max())
print(f"{'model':36s} {'n':>4s} {'mean':>8s} {'worst':>8s} {'max':>8s} {'median':>8s} {'won%':>5s}")
for m in ["roll", "carry"] + list(mods):
    e = (d.hurdle - d[m]) / 1e6
    print(f"{m:36s} {len(e):4d} {e.mean():8.4f} {e.min():8.4f} {e.max():8.4f} {e.median():8.4f} {100 * (e > 0).mean():5.0f}")
e = (d.hurdle - d["late commit (new production)"]) / 1e6; day = (d.S - harness.ANCHOR) // 7200
dm = e.groupby(day).mean().values; rng = np.random.default_rng(0); bs = [rng.choice(dm, len(dm)).mean() for _ in range(5000)]
print("daily mean edges:", dm.round(3), " day-bootstrap 90%:", np.percentile(bs, [5, 95]).round(3))

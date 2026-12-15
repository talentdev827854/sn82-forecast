"""Is the 7-day relative price move predictable from what is known at the origin? Cross-sectional rank ICs."""
import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, decode
chain = harness.Chain(0); B = set(chain.blocks); DAY = 7200
def px(b):
    s = chain.snaps.get(b)
    if s is None or s.get("light"): return None
    return s
rows = []
for b in chain.blocks[::5]:
    s0, s7 = px(b), px(b + 7 * DAY)
    if s0 is None or s7 is None: continue
    past = {k: px(b - k * DAY) for k in (1, 3, 7)}
    tot_em = sum(s0["SubnetTaoInEmission"].values()) or 1
    for n, mech in s0.get("SubnetMechanism", {}).items():
        if mech != 1 or n == 0: continue
        p0, p7 = decode.spot_price(s0, n), decode.spot_price(s7, n) if n in s7.get("SubnetTAO", {}) else 0
        tao = s0["SubnetTAO"].get(n, 0)
        if p0 <= 0 or p7 <= 0 or tao <= 0: continue
        row = dict(b=b, net=n, y=np.log(p7 / p0), lnp=np.log(p0), lntao=np.log(tao),
                   gap=np.log(max(s0["SubnetMovingPrice"].get(n, p0), 1e-12) / p0),
                   em=s0["SubnetTaoInEmission"].get(n, 0) / tot_em, burn=min(s0["MinerBurned"].get(n, 0), 1.0),
                   infl=s0["SubnetTaoInEmission"].get(n, 0) * DAY / tao)
        for k, sp in past.items():
            pk = decode.spot_price(sp, n) if sp is not None and sp.get("SubnetTAO", {}).get(n, 0) > 0 else 0
            row[f"r{k}"] = np.log(p0 / pk) if pk > 0 else np.nan
        rows.append(row)
d = pd.DataFrame(rows); d.to_parquet("out/pdiag.parquet")
feats = ["r1", "r3", "r7", "gap", "lnp", "lntao", "em", "burn", "infl"]
d["week"] = (d.b - d.b.min()) // (7 * DAY)
print("origins", d.b.nunique(), "rows", len(d), "weeks", d.week.nunique(), " |y| median", d.y.abs().median().round(3))
ic = d.groupby("b").apply(lambda g: pd.Series({f: g[f].corr(g.y, method="spearman") for f in feats}))
ic["week"] = (ic.index - d.b.min()) // (7 * DAY)
print("mean rank IC per feature, by week of origin:"); print(ic.groupby("week").mean().round(3).to_string())
wk = ic.groupby("week").mean(); print("mean over weeks:", wk.mean().round(3).to_dict()); print("t over weeks:", (wk.mean() / (wk.std() / np.sqrt(len(wk)))).round(2).to_dict())

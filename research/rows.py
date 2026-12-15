import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab2 import *
chain, ctx = setup(0); G = lambda c, rng, P: gauss(c, rng, P); live = model(G, P=200)
rows = []
for c in ctx:
    p = live(c); r = c["r"]; sT = chain.snaps[r["T"]]; idx = {n: i for i, n in enumerate(c["nets"])}; c2 = harness.share_ppm(c["v2"], c["S2"], c["el"]) or r["origin"]
    for n in c["el"]:
        g = r["groups"][n]
        if g == "tail": continue
        i = idx.get(n)
        rows.append(dict(S=r["S"], day=c["day"], net=n, g=g, org=r["origin"][n], c2=c2[n], pred=p[n], truth=r["truth"][n], age=c["age"][i] if i is not None else np.nan,
                         b_used=c["burn_prod"][i] if i is not None else np.nan, b_latest=c["f"]["latest"][i] if i is not None else np.nan, bT=min(sT["MinerBurned"].get(n, 0.0), 1.0),
                         spot=c["spot"][i] if i is not None else np.nan, spotT=decode.spot_price(sT, n) if sT.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan))
d = pd.DataFrame(rows); d.to_parquet("research/rows_live.parquet")
L = lambda x: np.log(x + 100); d["res"] = L(d.truth) - L(d.pred); d["err"] = d.res.abs(); d["dp"] = np.log(d.spotT / d.spot); d["db"] = d.bT - d.b_used
pd.set_option("display.width", 250)
print("signed bias (truth - pred, log) and abs error by group:"); print(d.groupby("g").agg(n=("net", "size"), bias=("res", "mean"), med=("res", "median"), err=("err", "mean")).round(4))
print("\nmedian residual by group and origin day:"); print(d.groupby(["day", "g"]).res.median().unstack().round(3).T)
d["cat"] = np.where(d.db.abs() > 0.1, "burn changed", np.where(d.age < 30, "young", np.where(d.dp.abs() > 0.15, "price moved >15%", "quiet")))
t = d.groupby("cat").agg(rows=("net", "size"), err=("err", "mean"), share=("err", "sum")); t["share"] = (t.share / d.err.sum()).round(3); t["rows%"] = (t.rows / len(d)).round(3); print("\nerror by cause:"); print(t.round(3))
q = d[d.cat == "quiet"]; print("\nquiet rows by group:"); print(q.groupby("g").agg(n=("net", "size"), err=("err", "mean"), med=("res", "median")).round(4))
d["rel"] = np.log((d.org + 1) / 1.0); d["sz"] = pd.qcut(d.org, 8); print("\nresidual by origin size:"); print(d.groupby("sz", observed=True).agg(n=("net", "size"), med=("res", "median"), err=("err", "mean"), dp=("dp", "median")).round(3))
bc = d[d.cat == "burn changed"]; print("\nburn changed: direction"); print(bc.assign(up=bc.db > 0).groupby("up").agg(n=("net", "size"), nets=("net", "nunique"), err=("err", "mean"), used=("b_used", "mean"), latest=("b_latest", "mean"), bT=("bT", "mean")).round(3))

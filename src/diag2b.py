import numpy as np, pandas as pd
d = pd.read_parquet("/home/user/Documents/sn82-forecast/out/diag2.parquet"); d["a"] = d.res.abs()
d["cls"] = np.select([d.b_max < .02, (d.b_low < .02) & (d.b_max >= .02), d.b_low >= .02], ["never burned (7d)", "low ~0, burned in last 7d", "burning even at its low"], default="other")
print("by burn class:"); print(d.groupby("cls").agg(n=("a", "size"), share_of_total_err=("a", lambda v: v.sum() / d.a.sum()), mean_abs=("a", "mean"), median_res=("res", "median"), mean_res=("res", "mean")).round(3))
d["xb"] = pd.cut(d.x, [-9, -1.2, -.6, -.2, .2, .6, 1.2, 9])
print("\nby position vs bar:"); print(d.groupby("xb", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median")).round(3))
nb = d[d.cls == "never burned (7d)"]
print("\nnever-burned subnets, by position:"); print(nb.groupby("xb", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median"), med_dprice=("dprice", "median")).round(3))
print("\ncorr(res, own 7d price move) never-burned:", round(nb[["res", "dprice"]].corr().iloc[0, 1], 3), "| corr(res, spot-vs-moving gap):", round(d[["res", "gap"]].corr().iloc[0, 1], 3), "| corr(future price move, gap):", round(d[["dprice", "gap"]].corr().iloc[0, 1], 3))
bl = d[d.cls == "low ~0, burned in last 7d"]
print("\n'low ~0 but burned recently': by latest burn level:"); print(bl.assign(k=pd.cut(bl.b_inst, [-.01, .02, .5, 1.0])).groupby("k", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median"), mean_fut_burn=("b_fut", "mean"), p_fut_zero=("b_fut", lambda v: (v < .05).mean())).round(3))
bb = d[d.cls == "burning even at its low"]
print("\n'burning even at its low': by low level:"); print(bb.assign(k=pd.cut(bb.b_low, [0, .3, .7, .95, 1.0])).groupby("k", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median"), mean_low=("b_low", "mean"), mean_fut=("b_fut", "mean"), med_fut=("b_fut", "median"), p_cut=("b_fut", lambda v: 0)).round(3))
print("   of those: P(future burn < low - 0.1):", round(float((bb.b_fut < bb.b_low - .1).mean()), 3), "| P(future > low + 0.1):", round(float((bb.b_fut > bb.b_low + .1).mean()), 3))
print("\nyoung subnets (<60 days):", d[d.age < 60].groupby("g").agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median")).round(3).to_dict("index"))
top = d.groupby("n").a.sum().sort_values(ascending=False).head(12)
print("\nsubnets contributing most error (share of total):", {int(k): round(v / d.a.sum(), 3) for k, v in top.items()})
print(d[d.n.isin(top.index[:8])].groupby("n").agg(g=("g", "first"), b_inst=("b_inst", "mean"), b_low=("b_low", "mean"), b_max=("b_max", "mean"), b_fut=("b_fut", "mean"), mean_res=("res", "mean"), dprice=("dprice", "mean"), origin=("origin", "mean")).round(2))

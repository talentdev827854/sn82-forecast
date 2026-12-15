import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, sim, decode, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=720) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds (10 per day):", len(rnds))
low7 = M.make_sim(1, 1, "revert:7:1.0"); rows = []
for r in rnds:
    S = r["S"]; view = chain.view(S); s = chain.snaps[S]; p = low7(view, r)
    nets = sim.emit_set(s); mech1, m0, burn, en, first = sim.state_arrays(s, nets)
    _, _, _, blow = M.smoothed_inputs(view, S, 1, 1, "revert:7:1.0")
    bday = M._day_mean_burn(view, S, nets)
    hist = M._hist(view, S, 141); mat = np.array([[min(h["MinerBurned"].get(n, np.nan), 1.0) for n in nets] for h in hist])
    bmax = np.nanmax(mat, axis=0); bsd = np.nanstd(mat, axis=0)
    mp = np.where(mech1, m0, 1.0); w = mp / mp.sum() * (1 - blow); w = w / w.sum(); theta = np.sort(w)[::-1][47]
    wT = chain.snaps[r["T"]]
    for i, n in enumerate(nets):
        if n not in r["groups"] or r["groups"][n] == "tail": continue
        bf = float(np.mean([min(chain.snaps[r["T"] - k * 360]["MinerBurned"].get(n, 0), 1) for k in range(20)]))
        pT = decode.spot_price(wT, n); p0 = decode.spot_price(s, n)
        rows.append(dict(S=S, n=n, g=r["groups"][n], res=np.log((r["truth"][n] + 100) / (p[n] + 100)), x=np.log(max(w[i], 1e-9) / theta), b_inst=burn[i], b_day=bday[i], b_low=blow[i], b_max=bmax[i], b_sd=bsd[i], b_fut=bf,
                         dprice=np.log(pT / p0) if pT > 0 and p0 > 0 else np.nan, gap=np.log(p0 / m0[i]) if m0[i] > 0 and p0 > 0 else 0, age=(S - first[i]) / 7200, origin=r["origin"][n], pred=p[n], truth=r["truth"][n]))
d = pd.DataFrame(rows); d.to_parquet("/home/user/Documents/sn82-forecast/out/diag2.parquet"); d["a"] = d.res.abs()
print("overall mean |res| by group:", d.groupby("g").a.mean().round(3).to_dict(), "| median res by group:", d.groupby("g").res.median().round(3).to_dict())
d["cls"] = np.select([d.b_max < .02, (d.b_low < .02) & (d.b_max >= .02), d.b_low >= .02], ["never burned (7d)", "low now ~0, burned in last 7d", "burning even at its low"])
print("\nby burn class:"); print(d.groupby("cls").agg(n=("a", "size"), share_of_total_err=("a", lambda v: v.sum() / d.a.sum()), mean_abs=("a", "mean"), median_res=("res", "median"), mean_res=("res", "mean")).round(3))
print("\nby position vs bar (x = log(weight / bar), using low burn):"); d["xb"] = pd.cut(d.x, [-9, -1.2, -.6, -.2, .2, .6, 1.2, 9])
print(d.groupby("xb", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median")).round(3))
print("\nnever-burned subnets, by position:"); print(d[d.cls == "never burned (7d)"].groupby("xb", observed=True).agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median"), med_dprice=("dprice", "median")).round(3))
print("\nresidual vs own price move (never-burned): corr", round(d[d.cls == "never burned (7d)"][["res", "dprice"]].corr().iloc[0, 1], 3), "| corr(res, spot-vs-moving gap):", round(d[["res", "gap"]].corr().iloc[0, 1], 3), "| corr(dprice, gap):", round(d[["dprice", "gap"]].corr().iloc[0, 1], 3))
print("young subnets (<60 days):", d[d.age < 60].groupby("g").agg(n=("a", "size"), mean_abs=("a", "mean"), median_res=("res", "median")).round(3).to_dict("index"))
top = d.groupby("n").a.sum().sort_values(ascending=False).head(12)
print("\nsubnets contributing most error:", {int(k): round(v / d.a.sum(), 3) for k, v in top.items()})
print(d[d.n.isin(top.index[:6])].groupby("n").agg(g=("g", "first"), b_inst=("b_inst", "mean"), b_low=("b_low", "mean"), b_max=("b_max", "mean"), b_fut=("b_fut", "mean"), mean_res=("res", "mean"), dprice=("dprice", "mean")).round(2))

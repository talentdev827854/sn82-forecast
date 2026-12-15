import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, wfeat, models2 as M2, sim
chain = harness.Chain(); wb = set(wfeat.blocks()); H = int(sys.argv[1]) if len(sys.argv) > 1 else 7
rows = []
for S in sorted(wb):
    T = S + H * 7200
    if S not in chain.snaps or T not in chain.snaps or chain.snaps[S].get("light") or (9667221 - S) % 1800: continue
    view = chain.view(S); s = chain.snaps[S]; nets = sim.emit_set(s); f = M2.burn_feats(view, S, nets)
    fut = M2.burn_feats(chain.view(T), T, nets, days=1)["today"]
    for i, n in enumerate(nets):
        w = wfeat.feats(S, n)
        if w is None: continue
        rows.append(dict(S=S, n=n, rank=s.get("EmissionBarRank", 0), latest=f["latest"][i], today=f["today"][i], low=f["low"][i], fut=fut[i], **w))
d = pd.DataFrame(rows); d.to_parquet("/home/user/Documents/sn82-forecast/out/wdiag.parquet")
print("rows", len(d), "origins", d.S.nunique(), "rank-regime origins", d[d["rank"] > 0].S.nunique())
d["gap"] = d.wmean - d.latest; d["chg"] = d.fut - d.low; d["chg_latest"] = d.fut - d.latest
print("identity check: mean |inc_owner - latest| =", round((d.inc_owner - d.latest).abs().mean(), 4))
for lab, x in (("all", d), ("rank regime", d[d["rank"] > 0])):
    print("==", lab, len(x))
    for c in ("gap", "wmean", "wmed", "wq25", "frac_zero", "frac_full", "top_w", "wmin", "wmax", "nval", "top_share"):
        print(f"  corr(fut - latest, {c:9s}) = {np.corrcoef(x.chg_latest, x[c])[0, 1]:+.3f}    corr(fut - low7, ·) = {np.corrcoef(x.chg, x[c])[0, 1]:+.3f}")
    err = lambda p: (x.fut - p).abs().mean()
    print("  MAE of burn forecasts: latest %.4f  low7 %.4f  wmean %.4f  wmed %.4f  wq25 %.4f  min(low7,wmean) %.4f  min(low7,wq25) %.4f  wmin %.4f" % (
        err(x.latest), err(x.low), err(x.wmean), err(x.wmed), err(x.wq25), err(np.minimum(x.low, x.wmean)), err(np.minimum(x.low, x.wq25)), err(x.wmin)))
    b = x[x.latest > 0.02]; print("  burners only (n=%d): latest %.4f low7 %.4f wmean %.4f wq25 %.4f wmin %.4f" % (len(b), (b.fut - b.latest).abs().mean(), (b.fut - b.low).abs().mean(), (b.fut - b.wmean).abs().mean(), (b.fut - b.wq25).abs().mean(), (b.fut - b.wmin).abs().mean()))
    g = x[(x.gap.abs() > 0.05)]; print("  |gap|>0.05: n=%d  mean gap %.3f  mean(fut-latest) %.3f  corr %.3f" % (len(g), g.gap.mean(), g.chg_latest.mean(), np.corrcoef(g.gap, g.chg_latest)[0, 1] if len(g) > 5 else np.nan))

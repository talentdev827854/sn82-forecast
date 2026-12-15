"""Per-subnet panel at the late origin (S+19 steps) for every resolved round: parts, features, outcomes."""
import sys, os; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, decode, sim, models as M, models2 as M2, models3 as M3
DAY = 7200; LAG = int(os.environ.get("LAG", 19))
rows = []
for off in (0, 180):
    chain = harness.Chain(offset=off)
    rnds = [r for r in backtest.rounds(chain, every=360, offset=off) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
    parts_fn = M3.late_parts(chain, LAG); tail = M3.make_late_tail(chain, LAG, roll_w=0.1, age_drift=0.0, full_burn=1.0)
    tail0 = M3.make_late_tail(chain, LAG, roll_w=0.0, age_drift=0.0, full_burn=1.0)
    print("offset", off, "rounds", len(rnds), flush=True)
    for r in rnds:
        S, T = r["S"], r["T"]; S2 = S + LAG * 360; view = chain.view(S)
        p = parts_fn(view, r)
        if p is None: continue
        pt = tail(view, r); pt0 = tail0(view, r)
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s); idx = {n: i for i, n in enumerate(nets)}
        f = M2.burn_feats(v2, S2, nets); f1 = M2.burn_feats(v2, S2, nets, days=1); f3 = M2.burn_feats(v2, S2, nets, days=3)
        sT = chain.snaps.get(T); vT = chain.view(T)
        fT = M2.burn_feats(vT, T, nets, days=1) if sT is not None else None
        first = s.get("FirstEmissionBlockNumber", {})
        def px(snap, n):
            try:
                return decode.spot_price(snap, n) if snap is not None and snap.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan
            except Exception: return np.nan
        prev = {d: v2.snap(S2 - d * DAY) for d in (1, 3, 7)}
        b = harness.baselines(r)
        for n in r["eligible"]:
            i = idx.get(n)
            row = dict(off=off, S=S, net=n, group=r["groups"][n], origin=r["origin"][n], truth=r["truth"][n], rollp=(r["roll"] or {}).get(n, np.nan),
                       tail=pt[n] if pt else np.nan, tail0=pt0[n] if pt0 else np.nan, **{k: p[k][n] for k in p}, in_sim=i is not None)
            if i is not None:
                row.update(b_latest=f["latest"][i], b_today=f["today"][i], b_low=f["low"][i], b_high=f["high"][i], b_mean=f["mean"][i], b_fraclow=f["frac_low"][i],
                           b_low3=f3["low"][i], bT=fT["today"][i] if fT else np.nan, bT_latest=fT["latest"][i] if fT else np.nan,
                           spot=px(s, n), spotT=px(sT, n), mp=s["SubnetMovingPrice"].get(n, np.nan), tao=s.get("SubnetTAO", {}).get(n, np.nan),
                           age=(S2 - first.get(n, S2)) / DAY, mech=s["SubnetMechanism"].get(n, 0), en=bool(s["SubnetEmissionEnabled"].get(n, True)),
                           **{f"spot_m{d}": px(prev[d], n) for d in prev})
            rows.append(row)
df = pd.DataFrame(rows); df.to_parquet(f"research/panel{LAG}.parquet"); print(df.shape, df.S.nunique())

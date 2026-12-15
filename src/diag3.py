"""Where does the late model's remaining error come from? Per-subnet decomposition with oracles from the late origin."""
import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, sim, decode
chain = harness.Chain(offset=0)
rnds = [r for r in backtest.rounds(chain, every=360) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
rnds = rnds[::2]
late = M2.make_late(chain, 19, roll_w=0.1)
L = lambda p, t: np.log((p + 100) / (t + 100))
rows = []
for r in rnds:
    S, T = r["S"], r["T"]; S2 = S + 19 * 360
    if S2 not in chain.snaps or chain.snaps[S2].get("light"): continue
    p = late(chain.view(S), r)
    if p is None: continue
    v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s); el = r["eligible"]
    spot = np.array([decode.spot_price(s, n) for n in nets]); f = M2.burn_feats(v2, S2, nets)
    win = [chain.snaps[T - k * 360] for k in range(20)]
    p_fut = np.array([np.exp(np.mean([np.log(max(decode.spot_price(w, n), 1e-12)) for w in win if n in w["SubnetMovingPrice"]] or [np.log(max(spot[i], 1e-12))])) for i, n in enumerate(nets)])
    b_fut = np.array([np.mean([min(w["MinerBurned"].get(n, 0), 1) for w in win]) for n in nets])
    steps = (T - S2) // 360
    def run(price, burn):
        return sim.to_prediction(el, sim.project(s, S2, el, price, burn, price_start=spot, steps=steps)[0])
    ob, op, obp = run(spot, b_fut), run(p_fut, f["low"]), run(p_fut, b_fut)
    ix = {n: i for i, n in enumerate(nets)}
    for n in el:
        g = r["groups"][n]
        if g == "tail": continue
        i = ix.get(n); t = r["truth"][n]
        rows.append(dict(S=S, net=n, g=g, origin=r["origin"][n], truth=t, pred=p[n], roll=r["roll"][n],
                         e_model=L(p[n], t), e_roll=L(r["roll"][n], t), e_carry=L(r["origin"][n], t),
                         e_ob=L(ob[n], t), e_op=L(op[n], t), e_obp=L(obp[n], t),
                         b_low=f["low"][i] if i is not None else np.nan, b_latest=f["latest"][i] if i is not None else np.nan,
                         b_fut=b_fut[i] if i is not None else np.nan,
                         dlp=np.log(max(p_fut[i], 1e-12) / max(spot[i], 1e-12)) if i is not None else np.nan))
d = pd.DataFrame(rows); d.to_parquet("out/diag3.parquet"); print(len(rnds), "rounds", len(d), "rows")

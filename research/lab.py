"""Research harness: late-origin simulator runs with custom (price, burn, enabled) inputs, scored by round."""
import sys, os; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, decode, sim, models as M, models2 as M2, models3 as M3
DAY = 7200; A = harness.ANCHOR

def load(off=0, lag=19, every=360):
    chain = harness.Chain(offset=off)
    rnds = [r for r in backtest.rounds(chain, every=every, offset=off) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
    ctx = []
    for r in rnds:
        S2 = r["S"] + lag * 360
        if S2 not in chain.snaps or chain.snaps[S2].get("light"): continue
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s)
        c = dict(r=r, S2=S2, v2=v2, s=s, nets=nets, el=list(r["eligible"]), steps=(r["T"] - S2) // 360,
                 spot=np.array([decode.spot_price(s, n) for n in nets]), f=M2.burn_feats(v2, S2, nets),
                 age=np.array([(S2 - s.get("FirstEmissionBlockNumber", {}).get(n, 0)) / DAY for n in nets]),
                 en=np.array([bool(s["SubnetEmissionEnabled"].get(n, True)) for n in nets]),
                 org=np.array([r["origin"].get(n, 0) for n in nets]), roll=M.roll(chain.view(r["S"]), r), base=harness.baselines(r),
                 day=(r["S"] - A) // DAY)
        ctx.append(c)
    return chain, ctx

def run(c, price, burn, s=None, P=None):
    """Returns ppm array (P, len(el))."""
    return sim.project(s if s is not None else c["s"], c["S2"], c["el"], price, burn, price_start=c["spot"], steps=c["steps"])

def finish(c, ppm_row, roll_w=0.1):
    p = sim.to_prediction(c["el"], ppm_row)
    if roll_w > 0 and c["roll"] is not None:
        r = c["roll"]
        p = {n: int(max(0, round(np.exp((1 - roll_w) * np.log(p[n] + 100) + roll_w * np.log(r[n] + 100)) - 100))) for n in c["el"]}
    return p

def evaluate(ctx, models, base=None):
    rows = []
    for c in ctx:
        row = dict(S=c["r"]["S"], day=c["day"], hurdle=c["base"]["hurdle"] / 1e6)
        for name, m in models.items():
            p = m(c)
            tot, grp = harness.score(c["r"], p)
            row[name] = tot / 1e6
            for g, v in grp.items(): row[f"{name}|{g}"] = v / 1e6
        rows.append(row)
    return pd.DataFrame(rows)

def report(df, names, ref=None):
    ref = ref or names[0]
    print(f"{'model':22s} {'edge':>7s} {'worst':>7s} {'win%':>5s} {'>ref%':>6s} {'days>ref':>8s}  L/M/N err            edge by origin day")
    for m in names:
        e = df.hurdle - df[m]; dd = (df[ref] - df[m]).groupby(df.day).mean()
        g = [round(float(df[m + '|' + k].mean()), 4) for k in ("large", "mid", "near")]
        print(f"{m:22s} {e.mean():7.4f} {e.min():7.4f} {100*(e>0).mean():5.0f} {100*(df[m]<df[ref]).mean():6.0f} {int((dd>0).sum()):3d}/{len(dd):<3d}  {g}  {e.groupby(df.day).mean().round(3).values}")

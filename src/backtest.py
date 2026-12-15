"""Walk-forward backtest on mock rounds, scored with the validator's own functions."""
import sys, datetime, json
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd
import harness

def rounds(chain, every=7200, offset=0):
    out = []
    lo, hi = chain.blocks[0], chain.blocks[-1]
    S = harness.ANCHOR + offset
    while S - every >= lo: S -= every
    while S <= hi:
        r = harness.make_round(chain, S)
        if r is not None and r["truth"] is not None:
            out.append(r)
        S += every
    return out

def run(chain, rnds, models):
    rows = []
    for r in rnds:
        b = harness.baselines(r); view = chain.view(r["S"])
        row = {"S": r["S"], "date": datetime.datetime.fromtimestamp(r["ts_ms"] / 1000, datetime.UTC).strftime("%m-%d %H:%M"),
               "rank": chain.snaps[r["S"]].get("EmissionBarRank", 0), "carry": b["carry"], "roll": b["roll"], "hurdle": b["hurdle"]}
        for name, m in models.items():
            p = m(view, r)
            if p is None:
                row[name] = np.nan; continue
            total, groups = harness.score(r, p)
            row[name] = total
            for g, v in groups.items(): row[f"{name}|{g}"] = v
        for g in ("large", "mid", "near"):
            row[f"carry|{g}"] = b["carry_groups"][g]; row[f"roll|{g}"] = b["roll_groups"][g] if b["roll_groups"] else np.nan
        rows.append(row)
    return pd.DataFrame(rows)

def summarise(df, names, label=""):
    """Mean daily error, mean edge over the hurdle, share of rounds beating it, worst round."""
    out = []
    for n in names:
        d = df.dropna(subset=[n])
        if d.empty: continue
        edge = d.hurdle - d[n]
        out.append({"model": n, "rounds": len(d), "mean_err": d[n].mean(), "mean_hurdle": d.hurdle.mean(), "mean_edge": edge.mean(),
                    "win_rate": (edge > 0).mean(), "worst_edge": edge.min(),
                    "best_7d_edge": edge.rolling(7).mean().max() if len(d) >= 7 else np.nan,
                    "worst_7d_edge": edge.rolling(7).mean().min() if len(d) >= 7 else np.nan})
    t = pd.DataFrame(out)
    if label: print(f"\n== {label}")
    with pd.option_context("display.width", 220, "display.float_format", "{:,.0f}".format):
        t2 = t.copy(); t2["win_rate"] = (t2.win_rate * 100).round(0)
        print(t2.to_string(index=False))
    return t

import sys, datetime; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models3 as M3
V = {"low7": {"low7": 1}, "prod": {"low7": .9, "roll": .1}, "latest": {"latest": 1}, "today": {"today": 1}, "low3": {"low3": 1}, "midb": {"mid": 1},
     "carry2": {"carry2": 1}, "roll": {"roll": 1},
     "low7+c2.2": {"low7": .8, "carry2": .2}, "low7+c2.4": {"low7": .6, "carry2": .4}, "low7+c2.6": {"low7": .4, "carry2": .6},
     "latest+c2.3": {"latest": .7, "carry2": .3}, "latest+c2.5": {"latest": .5, "carry2": .5},
     "low7+latest": {"low7": .5, "latest": .5}, "l7+lt+c2": {"low7": .35, "latest": .35, "carry2": .3}, "l7+lt+c2+r": {"low7": .3, "latest": .3, "carry2": .3, "roll": .1},
     "low3+c2.3": {"low3": .7, "carry2": .3}, "today+c2.3": {"today": .7, "carry2": .3}}
rows = []
for off in (0, 180):
    chain = harness.Chain(offset=off); parts = M3.late_parts(chain)
    for r in backtest.rounds(chain, every=360, offset=off):
        if chain.snaps[r["S"]].get("EmissionBarRank", 0) <= 0: continue
        p = parts(chain.view(r["S"]), r)
        if p is None: continue
        b = harness.baselines(r); row = {"S": r["S"], "hurdle": b["hurdle"], "carry": b["carry"], "rollS": b["roll"]}
        for name, w in V.items():
            tot, g = harness.score(r, M3.blend_parts(p, w)); row[name] = tot
            for k, v in g.items(): row[f"{name}|{k}"] = v
        rows.append(row)
df = pd.DataFrame(rows).sort_values("S").reset_index(drop=True); df.to_parquet("out/bt18.parquet")
day = (df.S - harness.ANCHOR) // 7200
print("rounds", len(df), "per day", day.value_counts().sort_index().to_dict())
print(f"{'variant':12s} {'all':>7s} | edge by origin day (Nov 23 .. Nov 30)")
for name in V:
    e = (df.hurdle - df[name]) / 1e6
    print(f"{name:12s} {e.mean():7.4f} | {e.groupby(day).mean().round(3).values}")

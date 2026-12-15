"""Preview: my committed forecasts against the chain's shares so far (rounds not resolved yet)."""
import sys, json; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness
from noah.reports.forecast_truth import sample_block_numbers
R = "/home/user/Documents/sn82-forecast/out"
for date, f in (("2026-12-07", "2026-12-07.json"), ("2026-12-11", "2026-12-11.json"), ("2026-12-12", "2026-12-12.json")):
    doc = json.load(open(f"{R}/scan/rounds/{date}.json")); d = doc.get("round", doc); S = d["block_number"]
    chain = harness.Chain(align=S); rnd = harness.make_round(chain, S)
    if rnd is None: print(date, "origin not in local data"); continue
    pred = {int(k): v for k, v in json.load(open(f"{R}/predictions/{f}")).items()}
    E = max(b for b in chain.blocks if b <= S + 50400 and chain.has(sample_block_numbers(b)))
    rnd["truth"] = harness.share_ppm(chain, E, rnd["eligible"])
    b = harness.baselines(rnd); mine, g = harness.score(rnd, pred)
    print(f"{date} S={S} elapsed {(E-S)/7200:.2f}d of 7: carry {b['carry']/1e6:.4f} roll {b['roll']/1e6:.4f} mine {mine/1e6:.4f} edge so far {(b['hurdle']-mine)/1e6:+.4f}  groups {({k: round(v/1e6,3) for k,v in g.items()})}")

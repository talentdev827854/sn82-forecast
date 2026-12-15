import sys, json; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, numpy as np
from noah.reports.forecast_truth import sample_block_numbers
R = "/home/user/Documents/sn82-forecast/out"
for date in sys.argv[1:]:
    doc = json.load(open(f"{R}/scan/rounds/{date}.json")); d = doc.get("round", doc); S = d["block_number"]
    chain = harness.Chain(align=S); rnd = harness.make_round(chain, S)
    pred = {int(k): v for k, v in json.load(open(f"{R}/predictions/{date}.json")).items()}
    E = max(b for b in chain.blocks if b <= S + 50400 and chain.has(sample_block_numbers(b)))
    cur = harness.share_ppm(chain, E, rnd["eligible"]); s0 = chain.snaps[S]; s1 = chain.snaps[E]
    rows = []
    for n in rnd["eligible"]:
        g = rnd["groups"][n]
        if g == "tail": continue
        e = lambda p: abs(np.log((p + 100) / (cur[n] + 100)))
        rows.append((e(pred[n]) - e(rnd["origin"][n]), n, g, rnd["origin"][n], pred[n], cur[n], s0["MinerBurned"].get(n, 0), s1["MinerBurned"].get(n, 0)))
    rows.sort(reverse=True)
    print(date, "worst vs carry (err diff, net, group, origin, mine, now, burn@S, burn now)")
    for r in rows[:14]: print("  %+.3f net%3d %-5s org %6d mine %6d now %6d burn %.2f -> %.2f" % r)
    print("  best:")
    for r in rows[-6:]: print("  %+.3f net%3d %-5s org %6d mine %6d now %6d burn %.2f -> %.2f" % r)
    tail = [n for n in rnd["eligible"] if rnd["groups"][n] == "tail"]
    print("  scored sum: origin", sum(rnd["origin"][n] for n in rnd["eligible"] if n not in tail), "mine", sum(pred[n] for n in rnd["eligible"] if n not in tail), "now", sum(cur[n] for n in rnd["eligible"] if n not in tail))
    print("  spec", chain.meta[S][1], chain.meta[E][1], {k: s1.get(k) for k in ("EmissionBarRank", "EmissionBarQuantile", "SubnetMovingAlpha")})

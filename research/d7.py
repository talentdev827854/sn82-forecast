import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, production, models3, numpy as np
S = int(sys.argv[1]); chain = harness.Chain(align=S); rnd = harness.make_round(chain, S)
e = production.best()(chain.view(S), rnd); l = models3.make_late_tail(chain, 19, roll_w=0.1, age_drift=0.0, full_burn=1.0)(chain.view(S), rnd)
b = harness.baselines(rnd)
for nm, p in (("early", e), ("late", l), ("carry", rnd["origin"])):
    t, g = harness.score(rnd, p); print(nm, round(t / 1e6, 4), {k: round(v / 1e6, 3) for k, v in g.items()})
s0 = chain.snaps[S]; s2 = chain.snaps[S + 6840]; sT = chain.snaps[S + 50400]
rows = []
for n in rnd["eligible"]:
    g = rnd["groups"][n]
    if g == "tail": continue
    er = lambda p: abs(np.log((p + 100) / (rnd["truth"][n] + 100)))
    rows.append((er(l[n]) - er(e[n]), n, g, rnd["origin"][n], e[n], l[n], rnd["truth"][n], s0["MinerBurned"].get(n, 0), s2["MinerBurned"].get(n, 0), sT["MinerBurned"].get(n, 0)))
rows.sort(reverse=True); cnt = {g: sum(1 for r in rows if r[2] == g) for g in ("large", "mid", "near")}; print(cnt)
for r in rows[:12] + rows[-5:]: print("  %+.3f net%3d %-5s org %6d early %6d late %6d truth %6d burn S %.2f S2 %.2f T %.2f" % r)

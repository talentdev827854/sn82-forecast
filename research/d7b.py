import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, production, models2 as M2, models3 as M3, sim, decode, numpy as np
S = int(sys.argv[1]); chain = harness.Chain(align=S); rnd = harness.make_round(chain, S); b = harness.baselines(rnd)
for lag in (0, 4, 8, 12, 16, 19):
    for fb in (1.0, 0.0):
        p = M3.make_late_tail(chain, lag, roll_w=0.1, age_drift=0.0, full_burn=fb)(chain.view(S), rnd)
        t, g = harness.score(rnd, p); print("lag", lag, "full_burn", fb, "edge %+.4f" % ((b["hurdle"] - t) / 1e6), {k: round(v / 1e6, 3) for k, v in g.items()})
out = {}
for lag in (0, 19):
    S2 = S + lag * 360; v = chain.view(S2); s = v.snap(S2); nets = sim.emit_set(s); f = M2.burn_feats(v, S2, nets)
    spot = np.array([decode.spot_price(s, n) for n in nets]); mp = np.array([s["SubnetMovingPrice"].get(n, 0) for n in nets])
    out[lag] = {n: (f["low"][i], f["latest"][i], f["today"][i], spot[i], mp[i], bool(s["SubnetEmissionEnabled"].get(n, True))) for i, n in enumerate(nets)}
print("inputs that changed between S and S+19 steps (net: low7, latest, today, spot, moving, enabled):")
for n in sorted(set(out[0]) | set(out[19])):
    a, c = out[0].get(n), out[19].get(n)
    if a is None or c is None: print(" ", n, "only at", "S" if a else "S2", a or c); continue
    if abs(a[0] - c[0]) > 0.05 or abs(a[1] - c[1]) > 0.05 or abs(np.log(c[3] / a[3])) > 0.15 or a[5] != c[5]:
        print("  net%3d org %6d truth %6d | S: low %.2f latest %.2f today %.2f spot %.4f mp %.4f en %s | S2: low %.2f latest %.2f today %.2f spot %.4f mp %.4f en %s" % (n, rnd["origin"].get(n, -1), rnd["truth"].get(n, -1), *a, *c))

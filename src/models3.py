"""Round 3: price drift by pool size, learned walk-forward, on top of the late-commit simulator."""
import numpy as np
import decode, sim, harness as _h, models as M, models2 as M2
DAY = 7200

def _prices(s):
    out = {}
    if s is None or s.get("light"): return out
    for n, mech in s.get("SubnetMechanism", {}).items():
        if mech == 1 and n != 0 and s["SubnetTAO"].get(n, 0) > 0:
            p = decode.spot_price(s, n)
            if p > 0: out[n] = (p, s["SubnetTAO"][n])
    return out

def size_drift(view, S2, nets, bins=5, lookback_days=28, stride=1800, min_origins=8):
    """Median 7-day log price move relative to the cross-section, per pool-size bin, from origins fully resolved by S2.
    Returns per-net drift (0 where unknown)."""
    acc = [[] for _ in range(bins)]; used = 0
    b = S2 - 7 * DAY
    while b >= S2 - (7 + lookback_days) * DAY:
        p0, p1 = _prices(view.snap(b)), _prices(view.snap(b + 7 * DAY))
        common = [n for n in p0 if n in p1]
        if len(common) >= 40:
            y = np.array([np.log(p1[n][0] / p0[n][0]) for n in common]); y = y - np.median(y)
            r = np.argsort(np.argsort([p0[n][1] for n in common])); q = np.minimum(r * bins // len(common), bins - 1)
            for k in range(bins): acc[k].append(np.median(y[q == k]))
            used += 1
        b -= stride
    if used < min_origins: return np.zeros(len(nets))
    drift = np.array([np.median(a) for a in acc])
    now = _prices(view.snap(S2)); have = [n for n in nets if n in now]
    r = np.argsort(np.argsort([now[n][1] for n in have])); q = dict(zip(have, np.minimum(r * bins // max(len(have), 1), bins - 1)))
    return np.array([drift[q[n]] if n in q else 0.0 for n in nets])

def make_late_drift(chain, lag_steps=19, roll_w=0.1, strength=1.0, bins=5, lookback_days=28):
    def model(view, rnd):
        S, T = rnd["S"], rnd["T"]; S2 = S + lag_steps * 360
        if S2 not in chain.snaps or chain.snaps[S2].get("light"): return None
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s)
        spot = np.array([decode.spot_price(s, n) for n in nets]); f = M2.burn_feats(v2, S2, nets)
        dr = size_drift(v2, S2, nets, bins=bins, lookback_days=lookback_days) * strength * (T - S2) / (7 * DAY)
        el = list(rnd["eligible"])
        ppm = sim.project(s, S2, el, spot * np.exp(dr), f["low"], price_start=spot, steps=(T - S2) // 360)[0]
        p = sim.to_prediction(el, ppm)
        if roll_w > 0:
            r = M.roll(view, rnd)
            p = {n: int(max(0, round(np.exp((1 - roll_w) * np.log(p[n] + 100) + roll_w * np.log(r[n] + 100)) - 100))) for n in el}
        return p
    return model

# ---------------------------------------------------------------------------------------
def late_parts(chain, lag_steps=19):
    """Component forecasts at the late origin: simulator under several burn assumptions, late carry, snapshot roll.
    Returns fn(view, rnd) -> dict name -> {net: ppm} (or None)."""
    def parts(view, rnd):
        S, T = rnd["S"], rnd["T"]; S2 = S + lag_steps * 360
        if S2 not in chain.snaps or chain.snaps[S2].get("light"): return None
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s); el = list(rnd["eligible"])
        spot = np.array([decode.spot_price(s, n) for n in nets]); f = M2.burn_feats(v2, S2, nets)
        f3 = M2.burn_feats(v2, S2, nets, days=3)
        steps = (T - S2) // 360
        run = lambda burn: sim.to_prediction(el, sim.project(s, S2, el, spot, burn, price_start=spot, steps=steps)[0])
        out = {"low7": run(f["low"]), "latest": run(f["latest"]), "today": run(np.minimum(f["today"], f["latest"])), "low3": run(f3["low"]),
               "mid": run(0.5 * (f["low"] + f["latest"])), "roll": M.roll(view, rnd)}
        c2 = _h.share_ppm(v2, S2, el)
        out["carry2"] = c2 if c2 is not None else rnd["origin"]
        return out
    return parts

def blend_parts(p, weights):
    el = list(next(iter(p.values())).keys()); tot = sum(weights.values())
    return {n: int(max(0, round(np.exp(sum(w * np.log(p[k][n] + 100) for k, w in weights.items()) / tot) - 100))) for n in el}

# ---------------------------------------------------------------------------------------
# Round 4: tail mass. Unscored subnets (new ones, 100%-burn ones) take a growing share by the target date and
# dilute every scored subnet. Two walk-forward estimates, both from outcomes fully known at the forecast origin:
AGE_EDGES = (3.0, 14.0, 60.0)          # days since the subnet's emission start

def _age_bucket(age):
    for i, e in enumerate(AGE_EDGES):
        if age <= e: return i
    return len(AGE_EDGES)

def learn_tail(view, S2, lookback_days=45, stride=1800, prior_off=(0.10, 0.40), prior_n=20.0):
    """Returns (drift[bucket] = median 7-day log price move relative to the cross-section, by age bucket (old = 0),
                p_off[young?] = shrunk rate at which a 100%-burn subnet has burn < 0.5 seven days later)."""
    rel = [[] for _ in AGE_EDGES]; k = [0.0, 0.0]; n = [0.0, 0.0]
    now = view.snap(S2); b = S2 - 7 * DAY
    while b >= S2 - (7 + lookback_days) * DAY:
        s0, s1 = view.snap(b), view.snap(b + 7 * DAY)
        if s0 is not None and s1 is not None and not s0.get("light") and not s1.get("light"):
            p0, p1 = _prices(s0), _prices(s1); common = [m for m in p0 if m in p1]
            if len(common) >= 40:
                y = {m: np.log(p1[m][0] / p0[m][0]) for m in common}; med = np.median(list(y.values()))
                first = s0.get("FirstEmissionBlockNumber", {})
                for m in common:
                    if m in first:
                        a = _age_bucket((b - first[m]) / DAY)
                        if a < len(AGE_EDGES): rel[a].append(y[m] - med)
                if M._same_regime(s0, now):
                    for m in sim.emit_set(s0):
                        if min(s0["MinerBurned"].get(m, 0.0), 1.0) >= 0.99 and m in s1["MinerBurned"]:
                            yg = int((b - s0["FirstEmissionBlockNumber"].get(m, 0)) / DAY < 14)
                            n[yg] += 1; k[yg] += float(min(s1["MinerBurned"][m], 1.0) < 0.5)
        b -= stride
    drift = [float(np.median(r)) if len(r) >= 8 else 0.0 for r in rel] + [0.0]
    # the same subnets recur across overlapping origins: weight the evidence down to ~independent weeks
    eff = stride / (7 * DAY)
    p_off = [(k[i] * eff + prior_off[i] * prior_n) / (n[i] * eff + prior_n) for i in (0, 1)]
    return drift, p_off

def make_late_tail(chain, lag_steps=19, roll_w=0.1, age_drift=1.0, full_burn=1.0, lookback_days=45, fixed=None,
                   young_sd=0.0, young_age=30.0, paths=300):
    """Late-commit simulator + young-subnet price decay + expected weight for 100%-burn subnets (unscored).
    young_sd > 0: subnets younger than young_age days get random 7-day log price moves (sd = young_sd) over `paths`
    simulated paths and the forecast is the per-subnet median (their prices decide who crosses the emission gate)."""
    cache = {}
    def model(view, rnd):
        S, T = rnd["S"], rnd["T"]; S2 = S + lag_steps * 360
        if S2 not in chain.snaps or chain.snaps[S2].get("light"): return None
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s); el = list(rnd["eligible"])
        spot = np.array([decode.spot_price(s, n) for n in nets]); f = M2.burn_feats(v2, S2, nets)
        if fixed is not None: drift, p_off = fixed
        else:
            if S2 not in cache: cache.clear(); cache[S2] = learn_tail(v2, S2, lookback_days)
            drift, p_off = cache[S2]
        model.last = (drift, p_off)
        hfrac = (T - S2) / (7 * DAY); first = s.get("FirstEmissionBlockNumber", {})
        age = np.array([(S2 - first.get(n, 0)) / DAY for n in nets])
        dr = np.array([drift[_age_bucket(a)] for a in age]) * age_drift * hfrac
        burn = f["low"].copy()
        if full_burn > 0:
            origin = rnd["origin"]
            for i, n in enumerate(nets):
                if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and origin.get(n, 0) < 100:
                    burn[i] = 1.0 - full_burn * p_off[int(age[i] < 14)]
        steps = (T - S2) // 360
        if young_sd > 0 and (age < young_age).any():
            rng = np.random.default_rng(S % 1_000_003)          # fixed per round: reruns give the same forecast
            z = rng.standard_normal((paths, len(nets))) * np.where(age < young_age, young_sd, 0.0) * np.sqrt(steps / sim.HORIZON_STEPS)
            ppm = np.median(sim.project(s, S2, el, spot * np.exp(dr) * np.exp(z), np.broadcast_to(burn, z.shape), price_start=spot, steps=steps), axis=0)
        else:
            ppm = sim.project(s, S2, el, spot * np.exp(dr), burn, price_start=spot, steps=steps)[0]
        p = sim.to_prediction(el, ppm)
        if roll_w > 0:
            r = M.roll(view, rnd)
            p = {n: int(max(0, round(np.exp((1 - roll_w) * np.log(p[n] + 100) + roll_w * np.log(r[n] + 100)) - 100))) for n in el}
        return p
    return model

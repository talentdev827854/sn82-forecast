"""Forecast models. Each takes (view, rnd) and returns {netuid: ppm}. `view` is cut at the
round's snapshot block, so nothing here can read the future."""
import sys
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np
import decode, sim

STEP = 360

def _hist(view, S, k):
    """Up to k most recent grid snapshots ending at S (newest first), skipping gaps."""
    out = []
    for j in range(k):
        s = view.snap(S - j * STEP)
        if s is not None:
            out.append(s)
    return out

def smoothed_inputs(view, S, price_k=1, burn_k=1, burn_stat="mean"):
    s = view.snap(S); nets = sim.emit_set(s)
    ph = _hist(view, S, price_k); bh = _hist(view, S, burn_k)
    price = np.array([np.exp(np.mean([np.log(max(decode.spot_price(h, n), 1e-12)) for h in ph if n in h["SubnetMovingPrice"]] or
                                     [np.log(max(decode.spot_price(s, n), 1e-12))])) for n in nets])
    if isinstance(burn_stat, str) and burn_stat.startswith("revert"):
        # burn mean-reverts toward its own recent low: blend today's level with the lowest
        # 1-day mean of the last `days` days.   burn_stat = "revert:<days>:<weight on the low>"
        _, days, wlow = burn_stat.split(":"); days = int(days); wlow = float(wlow)
        hist = _hist(view, S, (days + 1) * 20)
        mat = np.array([[min(h["MinerBurned"].get(n, np.nan), 1.0) for n in nets] for h in hist])      # newest first
        today = np.nanmean(mat[:20], axis=0)
        lows = [np.nanmean(mat[k:k + 20], axis=0) for k in range(0, max(len(mat) - 19, 1), 5)]
        low = np.nanmin(np.array(lows), axis=0)
        level = np.nanmean(mat[:max(burn_k, 1)], axis=0)
        burn = np.where(np.isfinite(level), level, 0.0)
        low = np.where(np.isfinite(low), np.minimum(low, burn), burn)
        return s, nets, price, (1 - wlow) * burn + wlow * low
    if isinstance(burn_stat, str) and burn_stat.startswith("q:"):
        # burn = min(latest level, q-th quantile of the raw per-tempo values of the last `days` days):
        # where the subnet's burn spent the lower part of its recent time, ignoring brief dips.
        _, days, q = burn_stat.split(":"); days = int(days); q = float(q)
        hist = _hist(view, S, days * 20)
        mat = np.array([[min(h["MinerBurned"].get(n, np.nan), 1.0) for n in nets] for h in hist])
        level = np.nanmean(mat[:max(burn_k, 1)], axis=0); level = np.where(np.isfinite(level), level, 0.0)
        with np.errstate(all="ignore"):
            qv = np.nanquantile(mat, q, axis=0)
        qv = np.where(np.isfinite(qv), qv, level)
        return s, nets, price, np.minimum(level, qv)
    f = np.mean if burn_stat == "mean" else np.median
    burn = np.array([f([min(h["MinerBurned"].get(n, 0.0), 1.0) for h in bh if n in h.get("NetworksAdded", {})] or
                       [min(s["MinerBurned"].get(n, 0.0), 1.0)]) for n in nets])
    return s, nets, price, burn

def carry(view, rnd):
    return dict(rnd["origin"])

def roll(view, rnd):
    return None if rnd["roll"] is None else dict(rnd["roll"])

def make_sim(price_k=1, burn_k=1, burn_stat="mean", start_at_spot=True):
    def model(view, rnd):
        S = rnd["S"]
        s, nets, price, burn = smoothed_inputs(view, S, price_k, burn_k, burn_stat)
        spot_now = np.array([decode.spot_price(s, n) for n in nets])
        ppm = sim.project(s, S, rnd["eligible"], price, burn, price_start=spot_now if start_at_spot else None)
        return sim.to_prediction(rnd["eligible"], ppm[0])
    return model

def blend(model_a, model_b, w):
    """Log-space blend in the metric's own coordinates: (p+100)."""
    def model(view, rnd):
        a, b = model_a(view, rnd), model_b(view, rnd)
        if a is None or b is None:
            return a or b
        return {n: int(max(0, round(np.exp(w * np.log(a[n] + 100) + (1 - w) * np.log(b[n] + 100)) - 100))) for n in rnd["eligible"]}
    return model

def _daily_log_returns(view, S, nets, days):
    """(days, N) daily log returns of spot ending at S; NaN where unavailable."""
    rows = []
    for d in range(days):
        a, b = view.snap(S - d * 7200), view.snap(S - (d + 1) * 7200)
        if a is None or b is None:
            continue
        rows.append([np.log(decode.spot_price(a, n) / decode.spot_price(b, n))
                     if n in a["SubnetMovingPrice"] and n in b["SubnetMovingPrice"] and decode.spot_price(a, n) > 0 and decode.spot_price(b, n) > 0
                     else np.nan for n in nets])
    return np.array(rows) if rows else np.zeros((0, len(nets)))

def make_mc(paths=400, price_k=3, burn_k=20, vol_days=21, drift=0.0, burn_resample_days=3, seed=7, stat="median"):
    """Monte Carlo over 7-day price moves and recent burn levels; per-subnet median of the
    simulated truth. The gate bar is recomputed inside every path."""
    def model(view, rnd):
        S = rnd["S"]
        s, nets, price, burn = smoothed_inputs(view, S, price_k, burn_k)
        spot_now = np.array([decode.spot_price(s, n) for n in nets])
        rets = _daily_log_returns(view, S, nets, vol_days)
        if len(rets) >= 4:
            sd = np.nanstd(rets, axis=0); pooled = np.nanmedian(sd[np.isfinite(sd) & (sd > 0)]) if np.isfinite(sd).any() else 0.03
            cnt = np.isfinite(rets).sum(0)
            sd = np.where(np.isfinite(sd) & (cnt >= 4), (cnt * sd + 5 * pooled) / (cnt + 5), pooled)
            market = np.nanmedian(rets, axis=1, keepdims=True)
            resid = (rets - market) / np.where(sd > 0, sd, 1)
            pool = resid[np.isfinite(resid)]
        else:
            sd = np.full(len(nets), 0.03); pool = np.random.default_rng(seed).standard_normal(500)
        rng = np.random.default_rng(seed + S % 100003)
        shocks = rng.choice(pool, size=(paths, 7, len(nets))).sum(1) * sd
        price_end = price * np.exp(drift + shocks)
        hist = [h for h in _hist(view, S, burn_resample_days * 20)]
        bmat = np.array([[min(h["MinerBurned"].get(n, 0.0), 1.0) if n in h.get("NetworksAdded", {}) else np.nan for n in nets] for h in hist])
        pick = rng.integers(0, len(hist), size=(paths, len(nets)))
        burn_end = np.take_along_axis(bmat, pick, axis=0) if len(hist) else np.broadcast_to(burn, (paths, len(nets)))
        burn_end = np.where(np.isfinite(burn_end), burn_end, burn)
        ppm = sim.project(s, S, rnd["eligible"], price_end, burn_end, price_start=spot_now)
        agg = np.median(ppm + 100, axis=0) - 100 if stat == "median" else np.exp(np.mean(np.log(ppm + 100), axis=0)) - 100
        return sim.to_prediction(rnd["eligible"], agg)
    return model


# ---------------------------------------------------------------------------------------
# Drift correction learned from recent short-horizon outcomes (no 7-day label lag).
#
# For past origins S' with S' + h days <= S, run the same base simulator h days forward and
# compare with what actually happened. The median residual per group, in the metric's own
# log(p + 100) units, is scaled to 7 days and applied to the 7-day base forecast.
import harness as _h
from noah.reports.forecast_score import group_of as _group_of

def _base_h(view, S0, eligible, price_k, burn_k, steps, burn_stat="mean"):
    s, nets, price, burn = smoothed_inputs(view, S0, price_k, burn_k, burn_stat)
    spot_now = np.array([decode.spot_price(s, n) for n in nets])
    return sim.project(s, S0, eligible, price, burn, price_start=spot_now, steps=steps)[0]

def _same_regime(a, b):
    return (a.get("EmissionBarRank", 0) == b.get("EmissionBarRank", 0)
            and abs(a.get("SubnetMovingAlpha", 0) - b.get("SubnetMovingAlpha", 0)) < 1e-12)

def residual_table(view, S, *, h_days, lookback_days, price_k, burn_k, stride=1800, burn_stat="mean"):
    """Rows (group, x_position, base_ppm, origin_ppm, residual) from origins inside the current regime."""
    now = view.snap(S); rows = []
    S0 = S - h_days * 7200
    first = S0 - lookback_days * 7200
    while S0 >= first:
        s0 = view.snap(S0)
        if s0 is not None and _same_regime(s0, now) and not s0.get("light"):
            eligible = _h.eligible_at(s0)
            origin = _h.share_ppm(view, S0, eligible)
            truth = _h.share_ppm(view, S0 + h_days * 7200, eligible)
            if origin is not None and truth is not None:
                base = _base_h(view.__class__(view._c, S0), S0, eligible, price_k, burn_k, h_days * 20, burn_stat)
                for i, n in enumerate(eligible):
                    g = _group_of(origin[n])
                    if g != "tail":
                        rows.append((g, np.log(origin[n] + 100), base[i], origin[n], np.log((truth[n] + 100) / (base[i] + 100))))
        S0 -= stride
    return rows

def make_drift(price_k=1, burn_k=20, h_days=3, lookback_days=10, shrink=1.0, min_rows=60, stat="median", burn_stat="mean"):
    base7 = make_sim(price_k, burn_k, burn_stat)
    def model(view, rnd):
        S = rnd["S"]; p = base7(view, rnd)
        rows, h = [], h_days
        while h >= 1:                       # use the longest horizon that has enough in-regime history
            rows = residual_table(view, S, h_days=h, lookback_days=lookback_days, price_k=price_k, burn_k=burn_k, burn_stat=burn_stat)
            if len(rows) >= min_rows:
                break
            h -= 1
        if len(rows) < min_rows:
            return p
        f = np.median if stat == "median" else np.mean
        c = {}
        for g in ("large", "mid", "near"):
            r = [x[4] for x in rows if x[0] == g]
            c[g] = shrink * (7.0 / h) * float(f(r)) if len(r) >= 15 else 0.0
        c["tail"] = c["near"]
        out = {}
        for n in rnd["eligible"]:
            g = rnd["groups"][n]
            out[n] = int(max(0, min(1_000_000, np.floor((p[n] + 100) * np.exp(c[g]) - 100))))
        model.last = {"h": h, "rows": len(rows), "c": {k: round(v, 4) for k, v in c.items()}}
        return out
    return model


# ---------------------------------------------------------------------------------------
# Feature-based correction (model D) and ensembles.
def _features(view, S0, eligible, origin, base):
    s = view.snap(S0); nets = sim.emit_set(s)
    mech1, m0, burn, en, first = sim.state_arrays(s, nets)
    mp = np.where(mech1, m0, 1.0); tot = mp.sum()
    w = mp / tot * (1 - burn) if tot > 0 else mp; tw = w.sum(); w = w / tw if tw > 0 else w
    theta = s.get("EmissionGateBar", 0.0) or np.nan
    pos = {n: i for i, n in enumerate(nets)}
    prev = view.snap(S0 - 7200); hist = _hist(view, S0, 20)
    feats = []
    for i, n in enumerate(eligible):
        j = pos.get(n)
        x = np.log(w[j] / theta) if j is not None and w[j] > 0 and theta == theta else -6.0
        b = burn[j] if j is not None else 0.0
        bsd = float(np.std([min(h["MinerBurned"].get(n, 0.0), 1.0) for h in hist])) if hist else 0.0
        mom = 0.0
        if prev is not None and n in prev["SubnetMovingPrice"] and n in s["SubnetMovingPrice"] and prev["SubnetMovingPrice"][n] > 0 and s["SubnetMovingPrice"][n] > 0:
            mom = np.log(s["SubnetMovingPrice"][n] / prev["SubnetMovingPrice"][n])
        gap = np.log(max(decode.spot_price(s, n), 1e-12) / max(s["SubnetMovingPrice"].get(n, 0.0), 1e-12)) if n in s["SubnetMovingPrice"] and s["SubnetMovingPrice"].get(n, 0) > 0 else 0.0
        feats.append([np.log(origin[n] + 100), np.log(base[i] + 100) - np.log(origin[n] + 100), max(min(x, 4), -6), b, bsd, mom, max(min(gap, 1), -1)])
    return np.array(feats)

def make_gbm(price_k=1, burn_k=20, h_days=3, lookback_days=10, shrink=1.0, min_rows=600, stride=1800):
    import lightgbm as lgb
    base7 = make_sim(price_k, burn_k)
    fallback = make_drift(price_k, burn_k, h_days=h_days, lookback_days=lookback_days)
    def model(view, rnd):
        S = rnd["S"]; now = view.snap(S); X, y, wts = [], [], []
        S0 = S - h_days * 7200; first = S0 - lookback_days * 7200
        while S0 >= first:
            s0 = view.snap(S0)
            if s0 is not None and _same_regime(s0, now) and not s0.get("light"):
                eligible = _h.eligible_at(s0); origin = _h.share_ppm(view, S0, eligible); truth = _h.share_ppm(view, S0 + h_days * 7200, eligible)
                if origin is not None and truth is not None:
                    v0 = view.__class__(view._c, S0)
                    base = _base_h(v0, S0, eligible, price_k, burn_k, h_days * 20)
                    F = _features(v0, S0, eligible, origin, base)
                    groups = [_group_of(origin[n]) for n in eligible]
                    cnt = {g: max(groups.count(g), 1) for g in ("large", "mid", "near")}
                    for i, n in enumerate(eligible):
                        if groups[i] != "tail":
                            X.append(F[i]); y.append(np.log((truth[n] + 100) / (base[i] + 100))); wts.append(1.0 / cnt[groups[i]])
            S0 -= stride
        if len(y) < min_rows:
            return fallback(view, rnd)
        reg = lgb.LGBMRegressor(objective="quantile", alpha=0.5, n_estimators=150, learning_rate=0.05, num_leaves=6, min_child_samples=40,
                                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0, verbose=-1, n_jobs=2, random_state=0)
        reg.fit(np.array(X), np.array(y), sample_weight=np.array(wts))
        p = base7(view, rnd); base = np.array([p[n] for n in rnd["eligible"]], float)
        F = _features(view, S, rnd["eligible"], rnd["origin"], base)
        c = np.clip(shrink * (7.0 / h_days) * reg.predict(F), -1.5, 1.5)
        return {n: int(max(0, min(1_000_000, np.floor((base[i] + 100) * np.exp(c[i]) - 100)))) for i, n in enumerate(rnd["eligible"])}
    return model

def ensemble(*members):
    """Geometric mean in the metric's log(p + 100) coordinates."""
    def model(view, rnd):
        ps = [m(view, rnd) for m in members]; ps = [p for p in ps if p is not None]
        return {n: int(max(0, round(np.exp(np.mean([np.log(p[n] + 100) for p in ps])) - 100))) for n in rnd["eligible"]}
    return model


# ---------------------------------------------------------------------------------------
# Burn-transition Monte Carlo. Burn (share of miner emission withheld) is the main driver of
# share changes. Sample each subnet's 7-day burn move from moves actually seen in history
# (same starting-level bin), push every path through the chain rule, take per-subnet medians.
BURN_BINS = np.array([0.02, 0.2, 0.5, 0.8, 0.95])

def _day_mean_burn(view, S, nets, k=20):
    hist = _hist(view, S, k)
    return np.array([np.mean([min(h["MinerBurned"].get(n, 0.0), 1.0) for h in hist if n in h.get("NetworksAdded", {n: 1})] or [0.0]) for n in nets])

def burn_pairs(view, S, horizon_days=7, lookback_days=21, stride=1800, same_regime=False):
    """(now, future) 1-day-mean burn pairs, all subnets, with future <= S."""
    now = view.snap(S); pairs = []
    t = S - horizon_days * 7200; first = t - lookback_days * 7200
    while t >= first:
        s0, s1 = view.snap(t), view.snap(t + horizon_days * 7200)
        if s0 is not None and s1 is not None and (not same_regime or _same_regime(s0, now)):
            nets = [n for n in s0["MinerBurned"] if n != 0 and n in s1["MinerBurned"]]
            a = _day_mean_burn(view, t, nets); b = _day_mean_burn(view, t + horizon_days * 7200, nets)
            pairs.append(np.stack([a, b], 1))
        t -= stride
    return np.concatenate(pairs) if pairs else np.zeros((0, 2))

def make_mc_burn(paths=300, horizon_pairs=7, lookback_days=21, price_k=1, min_pairs=400, seed=11, strength=1.0, same_regime=False, agg="median"):
    def model(view, rnd):
        S = rnd["S"]; s = view.snap(S); nets = sim.emit_set(s)
        spot_now = np.array([decode.spot_price(s, n) for n in nets])
        _, _, price, _ = smoothed_inputs(view, S, price_k, 1)
        b_now = _day_mean_burn(view, S, nets)
        h = horizon_pairs; pairs = burn_pairs(view, S, h, lookback_days, same_regime=same_regime)
        while len(pairs) < min_pairs and h > 1:
            h -= 2 if h > 3 else 1
            pairs = burn_pairs(view, S, h, lookback_days, same_regime=same_regime)
        if len(pairs) < min_pairs:
            return None
        reps = max(1, int(round(7 / h)))            # compose shorter moves when 7-day history is thin
        rng = np.random.default_rng(seed + S % 100003)
        pb = np.digitize(pairs[:, 0], BURN_BINS)
        by_bin = {k: pairs[pb == k] for k in range(len(BURN_BINS) + 1)}
        b = np.broadcast_to(b_now, (paths, len(nets))).copy()
        for _ in range(reps):
            cur_bin = np.digitize(b, BURN_BINS); new = b.copy()
            for k, pool in by_bin.items():
                m = cur_bin == k
                if not m.any() or len(pool) == 0:
                    continue
                pick = pool[rng.integers(0, len(pool), size=int(m.sum()))]
                move = pick[:, 1] - pick[:, 0]
                # keep the sampled end level for the extreme bins, the sampled move elsewhere
                end = np.where((k == 0) | (k == len(BURN_BINS)), pick[:, 1], b[m] + move)
                keep = rng.random(int(m.sum())) < strength
                new[m] = np.where(keep, np.clip(end, 0.0, 1.0), b[m])
            b = new
        ppm = sim.project(s, S, rnd["eligible"], price, b, price_start=spot_now)
        if agg == "median":
            out = np.median(ppm, axis=0)
        else:
            out = np.exp(np.mean(np.log(ppm + 100), axis=0)) - 100
        model.last = {"h": h, "pairs": len(pairs), "reps": reps}
        return sim.to_prediction(rnd["eligible"], out)
    return model


# ---------------------------------------------------------------------------------------
# Burn-event model. Two events, with daily hazards measured on recent in-regime history:
#   A: a subnet with burn > 0.2 cuts burn to ~0     B: a zero-burn subnet starts burning
# Each path samples the events, the chain rule turns them into shares (gate bar recomputed),
# and the per-subnet median over paths is the forecast. Dilution lands where the rule puts it.
def event_rates(view, S, h_days=3, lookback_days=10, stride=1800):
    now = view.snap(S); nA = kA = nB = kB = 0; levels = []
    t = S - h_days * 7200; first = t - lookback_days * 7200
    while t >= first:
        s0, s1 = view.snap(t), view.snap(t + h_days * 7200)
        if s0 is not None and s1 is not None and _same_regime(s0, now):
            nets = [n for n in s0["MinerBurned"] if n != 0 and n in s1["MinerBurned"] and n in s0["SubnetTaoInEmission"]]
            a = _day_mean_burn(view, t, nets); b = _day_mean_burn(view, t + h_days * 7200, nets)
            A = a > 0.2; Z = a < 0.02
            nA += int(A.sum()); kA += int((A & (b < 0.05)).sum()); nB += int(Z.sum()); kB += int((Z & (b > 0.2)).sum())
            levels.extend(b[Z & (b > 0.2)].tolist())
        t -= stride
    if nA < 30 or nB < 30:
        return None
    pa = (kA + 0.5) / (nA + 10); pb = (kB + 0.25) / (nB + 20)
    return {"A_day": 1 - (1 - pa) ** (1 / h_days), "B_day": 1 - (1 - pb) ** (1 / h_days), "levels": levels or [0.5], "nA": nA, "kA": kA, "nB": nB, "kB": kB}

def _event_base(view, S0, eligible, rates, steps, paths, seed, price_k=1, scale=1.0, agg="median"):
    s, nets, price, _ = smoothed_inputs(view, S0, price_k, 1)
    spot_now = np.array([decode.spot_price(s, n) for n in nets])
    b_inst = np.array([min(s["MinerBurned"].get(n, 0.0), 1.0) for n in nets]); b_day = _day_mean_burn(view, S0, nets)
    b0 = 0.5 * (b_inst + b_day)
    days = max(steps / 20.0 - 0.5, 0.0)
    pA = 1 - (1 - min(rates["A_day"] * scale, 0.5)) ** days; pB = 1 - (1 - min(rates["B_day"] * scale, 0.5)) ** days
    rng = np.random.default_rng(seed + S0 % 100003 + steps)
    u = rng.random((paths, len(nets)))
    b = np.broadcast_to(b0, (paths, len(nets))).copy()
    A = b_day > 0.2; Z = b_day < 0.02
    lv = rng.choice(np.array(rates["levels"]), size=(paths, len(nets)))
    b = np.where(A & (u < pA), 0.0, b)
    b = np.where(Z & (u < pB), lv, b)
    ppm = sim.project(s, S0, eligible, price, b, price_start=spot_now, steps=steps)
    return np.median(ppm, axis=0) if agg == "median" else np.exp(np.mean(np.log(ppm + 100), axis=0)) - 100

def make_events(paths=300, h_days=3, lookback_days=10, scale=1.0, seed=5, agg="median", drift=False, drift_h=(2, 3), drift_lookback=10, drift_shrink=1.0):
    """Burn-event Monte Carlo; with drift=True, a per-group residual drift is added on top
    (measured the same way as in make_drift, but against this event base)."""
    def model(view, rnd):
        S = rnd["S"]; now = view.snap(S)
        rates = event_rates(view, S, h_days, lookback_days)
        if rates is None:
            return None
        base = _event_base(view, S, rnd["eligible"], rates, sim.HORIZON_STEPS, paths, seed, scale=scale, agg=agg)
        model.last = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in rates.items() if k != "levels"}
        if not drift:
            return sim.to_prediction(rnd["eligible"], base)
        cs = []
        for h in drift_h:
            res = {"large": [], "mid": [], "near": []}
            S0 = S - h * 7200; first = S0 - drift_lookback * 7200
            while S0 >= first:
                s0 = view.snap(S0)
                if s0 is not None and _same_regime(s0, now) and not s0.get("light"):
                    v0 = view.__class__(view._c, S0); r0 = event_rates(v0, S0, h_days, lookback_days)
                    eligible = _h.eligible_at(s0); origin = _h.share_ppm(view, S0, eligible); truth = _h.share_ppm(view, S0 + h * 7200, eligible)
                    if r0 is not None and origin is not None and truth is not None:
                        bh = _event_base(v0, S0, eligible, r0, h * 20, 120, seed, scale=scale, agg=agg)
                        for i, n in enumerate(eligible):
                            g = _group_of(origin[n])
                            if g != "tail":
                                res[g].append(np.log((truth[n] + 100) / (bh[i] + 100)))
                S0 -= 1800
            if all(len(v) >= 15 for v in res.values()):
                cs.append({g: drift_shrink * (7.0 / h) * float(np.median(v)) for g, v in res.items()})
        if not cs:
            return sim.to_prediction(rnd["eligible"], base)
        c = {g: float(np.mean([x[g] for x in cs])) for g in ("large", "mid", "near")}; c["tail"] = c["near"]
        model.last["drift"] = {k: round(v, 3) for k, v in c.items()}
        out = [(base[i] + 100) * np.exp(c[rnd["groups"][n]]) - 100 for i, n in enumerate(rnd["eligible"])]
        return sim.to_prediction(rnd["eligible"], out)
    return model


# ---------------------------------------------------------------------------------------
# Position-aware drift: the same residual drift as make_drift, but by origin-share band,
# each band shrunk toward its group's median (bands with few rows lean on the group).
BANDS = np.log(np.array([100, 300, 1000, 2500, 5000, 10000, 30000]) + 100.0)
_BAND_GROUP = {0: "near", 1: "near", 2: "mid", 3: "mid", 4: "mid", 5: "large", 6: "large"}

def make_drift_pos(price_k=1, burn_k=20, h_list=(2, 3), lookback_days=10, shrink=1.0, prior=40, min_rows=60):
    base7 = make_sim(price_k, burn_k)
    def model(view, rnd):
        S = rnd["S"]; p = base7(view, rnd); cs = []
        for h in h_list:
            rows = residual_table(view, S, h_days=h, lookback_days=lookback_days, price_k=price_k, burn_k=burn_k)
            if len(rows) < min_rows:
                continue
            lo = np.array([r[1] for r in rows]); res = np.array([r[4] for r in rows]); grp = np.array([r[0] for r in rows])
            band = np.clip(np.digitize(lo, BANDS) - 1, 0, 6)
            gmed = {g: float(np.median(res[grp == g])) if (grp == g).sum() >= 15 else 0.0 for g in ("large", "mid", "near")}
            c = {}
            for k in range(7):
                m = band == k; n = int(m.sum()); g = _BAND_GROUP[k]
                c[k] = (7.0 / h) * ((n * float(np.median(res[m])) + prior * gmed[g]) / (n + prior) if n else gmed[g])
            cs.append(c)
        if not cs:
            return p
        c = {k: shrink * float(np.mean([x[k] for x in cs])) for k in range(7)}
        model.last = {k: round(v, 3) for k, v in c.items()}
        out = {}
        for n in rnd["eligible"]:
            k = int(np.clip(np.digitize(np.log(rnd["origin"][n] + 100), BANDS) - 1, 0, 6))
            out[n] = int(max(0, min(1_000_000, np.floor((p[n] + 100) * np.exp(c[k]) - 100))))
        return out
    return model


# ---------------------------------------------------------------------------------------
# Adaptive burn setting. Whether burn should be read as "today's level" or "its own recent
# low" depends on what subnet owners are currently doing, and that changes over time. Each
# round, score every candidate setting on the most recent h-day outcomes (same metric as the
# validator, everything before S) and use the best ones.
from noah.reports.forecast_score import day_error as _day_error, day_void_reason as _void_reason

BURN_SETTINGS = [(1, "mean"), (20, "mean"), (1, "revert:7:0.5"), (1, "revert:7:1.0"), (20, "revert:7:1.0"), (1, "revert:3:1.0"), (1, "revert:14:1.0")]

def recent_scores(view, S, settings, h_days=3, lookback_days=6, stride=1800, price_k=1):
    """Mean h-day validator error per setting over recent origins; None if history is too thin."""
    tot = np.zeros(len(settings)); cnt = 0
    S0 = S - h_days * 7200; first = S0 - lookback_days * 7200
    now = view.snap(S)
    while S0 >= first:
        s0 = view.snap(S0)
        if s0 is not None and not s0.get("light") and _same_regime(s0, now):     # evidence from the current chain rules only
            eligible = _h.eligible_at(s0); origin = _h.share_ppm(view, S0, eligible); truth = _h.share_ppm(view, S0 + h_days * 7200, eligible)
            if origin is not None and truth is not None and not _void_reason(origin):
                v0 = view.__class__(view._c, S0)
                for i, (bk, bs) in enumerate(settings):
                    base = _base_h(v0, S0, eligible, price_k, bk, h_days * 20, bs)
                    tot[i] += _day_error(origin, sim.to_prediction(eligible, base), truth)
                cnt += 1
        S0 -= stride
    return (tot / cnt, cnt) if cnt >= 6 else (None, cnt)

def make_adaptive(h_days=3, lookback_days=6, top=2, settings=None, fallback=None):
    settings = settings or BURN_SETTINGS
    def model(view, rnd):
        S = rnd["S"]
        scores, cnt = recent_scores(view, S, settings, h_days, lookback_days)
        if scores is None:
            return fallback(view, rnd) if fallback else None
        order = np.argsort(scores)[:top]
        model.last = {"picked": [settings[i] for i in order], "scores": [int(x) for x in scores], "origins": cnt}
        members = [make_sim(1, settings[i][0], settings[i][1]) for i in order]
        return ensemble(*members)(view, rnd)
    return model


def make_guarded(primary_setting=(1, "revert:7:1.0"), plain_setting=(1, "mean"), hedge=None, h_days=3, lookback_days=10, margin=0.0, primary_weight=2, kept=None):
    """Primary = simulator with burn at its own 7-day low. It is a bet that owners keep cutting
    burn, so it is kept only while it beats the plain setting on recent resolved history;
    otherwise the hedge (self-adjusting drift model) runs alone."""
    primary = make_sim(1, primary_setting[0], primary_setting[1])
    def model(view, rnd):
        scores, cnt = recent_scores(view, rnd["S"], [primary_setting, plain_setting], h_days, lookback_days)
        keep = scores is None or scores[0] <= scores[1] * (1 + margin)
        model.last = {"primary_kept": bool(keep), "recent_primary": None if scores is None else int(scores[0]), "recent_plain": None if scores is None else int(scores[1]), "origins": cnt}
        if not keep:
            return hedge(view, rnd)
        if kept is not None:                 # explicit model to run while the primary is trusted
            return kept(view, rnd)
        members = [primary] * primary_weight + ([hedge] if hedge else [])
        return ensemble(*members)(view, rnd)
    return model

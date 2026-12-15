"""Experimental models (round 2): custom burn / price inputs for the simulator."""
import numpy as np
import decode, sim, harness as _h, models as M

def burn_feats(view, S, nets, days=7):
    hist = M._hist(view, S, (days + 1) * 20)
    mat = np.array([[min(h["MinerBurned"].get(n, np.nan), 1.0) for n in nets] for h in hist])   # newest first
    with np.errstate(all="ignore"):
        latest = mat[0]; today = np.nanmean(mat[:20], axis=0)
        lows = np.array([np.nanmean(mat[k:k + 20], axis=0) for k in range(0, max(len(mat) - 19, 1), 5)])
        low = np.nanmin(lows, axis=0); high = np.nanmax(lows, axis=0); mean = np.nanmean(mat, axis=0)
        frac_low = np.nanmean(mat <= (low + 0.1)[None, :], axis=0)       # share of the week spent near the low
    z = lambda a, d: np.where(np.isfinite(a), a, d)
    latest = z(latest, 0.0); today = z(today, latest); low = np.minimum(z(low, today), latest)
    return dict(latest=latest, today=today, low=low, high=z(high, today), mean=z(mean, today), frac_low=z(frac_low, 1.0))

def make_custom(burn_fn=None, price_fn=None):
    def model(view, rnd):
        S = rnd["S"]; s = view.snap(S); nets = sim.emit_set(s)
        spot = np.array([decode.spot_price(s, n) for n in nets])
        f = burn_feats(view, S, nets)
        burn = f["low"] if burn_fn is None else np.clip(burn_fn(view, S, nets, f), 0.0, 1.0)
        price = spot if price_fn is None else price_fn(view, S, nets, spot)
        ppm = sim.project(s, S, rnd["eligible"], price, burn, price_start=spot)
        return sim.to_prediction(rnd["eligible"], ppm[0])
    return model

def cond_low(thr=0.5, w_hi=0.5, min_frac=0.0):
    """7-day low, except where burn is high now and the low was only a brief dip."""
    def fn(view, S, nets, f):
        brief = (f["today"] > thr) & (f["low"] < 0.1) & (f["frac_low"] <= (min_frac if min_frac > 0 else 1.0))
        return np.where(brief, (1 - w_hi) * f["today"] + w_hi * f["low"], f["low"])
    return fn

def frac_blend(power=1.0):
    """Weight on the low = share of the week the subnet actually spent near it (raised to power)."""
    def fn(view, S, nets, f):
        w = np.clip(f["frac_low"], 0, 1) ** power
        return w * f["low"] + (1 - w) * np.minimum(f["today"], f["mean"])
    return fn

def fit_burn(h_days=3, lookback_days=8, stride=1800, ridge=1.0, prior=(1.0, 0.0, 0.0)):
    """Regress realised burn (day mean h days later) on (low7, today, latest), in-regime, walk-forward;
    ridge shrinks toward the prior weights (default: pure 7-day low)."""
    def fn(view, S, nets, f):
        now = view.snap(S); X, y = [], []
        S0 = S - h_days * 7200; first = S0 - lookback_days * 7200
        while S0 >= first:
            s0 = view.snap(S0)
            if s0 is not None and M._same_regime(s0, now) and not s0.get("light"):
                n0 = sim.emit_set(s0); f0 = burn_feats(view.__class__(view._c, S0), S0, n0)
                fut = burn_feats(view, S0 + h_days * 7200, n0, days=1)["today"]
                m = (f0["today"] > 0.01) | (f0["latest"] > 0.01)
                X.append(np.c_[f0["low"], f0["today"], f0["latest"]][m]); y.append(fut[m])
            S0 -= stride
        p = np.array(prior)
        if not X or sum(len(a) for a in X) < 100:
            fn.last = None; return f["low"]
        X = np.vstack(X); y = np.concatenate(y)
        A = X.T @ X + ridge * len(X) * 0.01 * np.eye(3); b = X.T @ y + ridge * len(X) * 0.01 * p
        w = np.clip(np.linalg.solve(A, b), 0, None)
        w = w / max(w.sum(), 1.0)
        fn.last = [round(float(v), 3) for v in w]
        return w[0] * f["low"] + w[1] * f["today"] + w[2] * f["latest"]
    return fn

def momentum(k=0.3, days=7, cap=0.5, relative=True):
    def fn(view, S, nets, spot):
        prev = view.snap(S - days * 7200)
        if prev is None: return spot
        r = np.array([np.log(max(spot[i], 1e-12) / max(decode.spot_price(prev, n), 1e-12)) if n in prev["SubnetMovingPrice"] and prev.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan for i, n in enumerate(nets)])
        if relative: r = r - np.nanmedian(r)
        r = np.clip(np.where(np.isfinite(r), r, 0.0), -cap, cap)
        return spot * np.exp(k * r)
    return fn

# ---------------------------------------------------------------------------------------
# Late commit: the commit window is [S, S+7200), so the forecast may use chain state up to
# shortly before it closes. The hurdle (carry / roll) is fixed at S; the forecast is not.
def make_late(chain, lag_steps=19, burn_fn=None, roll_w=0.0):
    """Simulate from the state at S + lag_steps*360 (<= 19 keeps a 360-block margin) to the target."""
    def model(view, rnd):
        S, T = rnd["S"], rnd["T"]; S2 = S + lag_steps * 360
        if S2 not in chain.snaps or chain.snaps[S2].get("light"):
            return None
        v2 = chain.view(S2); s = v2.snap(S2); nets = sim.emit_set(s)
        spot = np.array([decode.spot_price(s, n) for n in nets])
        f = burn_feats(v2, S2, nets)
        burn = f["low"] if burn_fn is None else np.clip(burn_fn(v2, S2, nets, f), 0.0, 1.0)
        el = [n for n in rnd["eligible"]]
        ppm = sim.project(s, S2, el, spot, burn, price_start=spot, steps=(T - S2) // 360)[0]
        p = sim.to_prediction(el, ppm)
        if roll_w > 0:
            r = M.roll(view, rnd)
            p = {n: int(max(0, round(np.exp((1 - roll_w) * np.log(p[n] + 100) + roll_w * np.log(r[n] + 100)) - 100))) for n in el}
        return p
    return model

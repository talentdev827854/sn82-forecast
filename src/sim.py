"""Forward simulator of the chain's emission-share rule (vectorised over Monte Carlo paths).

Chain rule (pallets/subtensor/src/coinbase/subnet_emissions.rs, checked against real blocks):
  share_i  ~ moving_price_i * (1 - burn_i)            -> normalise
  gate     : w_i / (1 + (theta / w_i)^h), theta = rank-th largest w   -> normalise
  disabled : zeroed, rest renormalised
Moving price per block: m += a * (min(spot, 1) - m), a = MovingAlpha * b / (b + 201600),
b = blocks since the subnet's start call.
"""
import numpy as np

HALVING = 201_600
STEP = 360
HORIZON_STEPS = 140           # 50,400 blocks
TRUTH_SAMPLES = 20
GATE_H = 3.0

def emit_set(s):
    return sorted(n for n in s["SubnetTaoInEmission"] if n != 0 and n in s.get("FirstEmissionBlockNumber", {}))

def gate_shares(mp, keep, enabled, rank, quantile=0.75, h=GATE_H):
    """mp, keep: arrays (..., N). Returns emission shares (..., N)."""
    mp = np.asarray(mp, float)
    tot = mp.sum(-1, keepdims=True)
    sh = np.divide(mp, tot, out=np.zeros_like(mp), where=tot > 0)
    w = sh * keep
    tw = w.sum(-1, keepdims=True)
    w = np.where(tw > 0, np.divide(w, tw, out=np.zeros_like(w), where=tw > 0), sh)
    srt = -np.sort(-w, axis=-1)
    npos = (srt > 0).sum(-1, keepdims=True)
    if rank and rank > 0:
        idx = np.minimum(rank, np.maximum(npos, 1)) - 1
        theta = np.take_along_axis(srt, idx, axis=-1)
    else:
        cum = np.cumsum(srt, axis=-1)
        idx = np.minimum((cum < quantile).sum(-1, keepdims=True), srt.shape[-1] - 1)
        theta = np.take_along_axis(srt, idx, axis=-1)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        ratio = np.where(w > 0, theta / np.where(w > 0, w, 1.0), np.inf)
        g = np.where(w > 0, w / (1.0 + ratio ** h), 0.0)
    tg = g.sum(-1, keepdims=True)
    w = np.where((theta > 0) & (tg > 0), np.divide(g, tg, out=np.zeros_like(g), where=tg > 0), w)
    en = np.broadcast_to(enabled, w.shape)
    if not en.all():
        te = (w * en).sum(-1, keepdims=True)
        w = np.where(en & (te > 0), np.divide(w, te, out=np.zeros_like(w), where=te > 0), 0.0)
    return w

def state_arrays(s, nets):
    mech1 = np.array([s["SubnetMechanism"].get(n, 0) == 1 for n in nets])
    m0 = np.array([s["SubnetMovingPrice"].get(n, 0.0) for n in nets])
    burn = np.array([min(s["MinerBurned"].get(n, 0.0), 1.0) for n in nets])
    enabled = np.array([bool(s["SubnetEmissionEnabled"].get(n, True)) for n in nets])
    first = np.array([s["FirstEmissionBlockNumber"].get(n, 0) for n in nets], float)
    return mech1, m0, burn, enabled, first

def project(s, S, eligible, price_end, burn_end, *, price_start=None, rank=None, moving_alpha=None, steps=HORIZON_STEPS):
    """Predicted truth ppm per eligible subnet.

    price_end / burn_end: arrays (N,) or (P, N) over emit_set(s): spot price and burn at the
    target block. Price moves geometrically from price_start (default: price_end, i.e. flat).
    Returns (nets_eligible, ppm array (P, len(eligible)) of float ppm).
    """
    nets = emit_set(s)
    mech1, m0, burn0, enabled, first = state_arrays(s, nets)
    price_end = np.atleast_2d(np.asarray(price_end, float)); burn_end = np.atleast_2d(np.asarray(burn_end, float))
    P = max(price_end.shape[0], burn_end.shape[0])
    p1 = np.broadcast_to(price_end, (P, len(nets)))
    p0 = p1 if price_start is None else np.broadcast_to(np.atleast_2d(np.asarray(price_start, float)), (P, len(nets)))
    b1 = np.broadcast_to(burn_end, (P, len(nets)))
    ma = s.get("SubnetMovingAlpha", 0.0003) if moving_alpha is None else moving_alpha
    rank = s.get("EmissionBarRank", 0) if rank is None else rank
    quantile = s.get("EmissionBarQuantile", 0.75)
    m = np.broadcast_to(m0, (P, len(nets))).copy()
    el_idx = np.array([nets.index(n) for n in eligible if n in nets], int)
    el_nets = [n for n in eligible if n in nets]
    acc = np.zeros((P, len(el_idx)))
    lp0, lp1 = np.log(np.maximum(p0, 1e-12)), np.log(np.maximum(p1, 1e-12))
    for j in range(1, steps + 1):
        frac = (j - 0.5) / steps
        price = np.minimum(np.exp(lp0 + (lp1 - lp0) * frac), 1.0)
        b = np.maximum(S + (j - 0.5) * STEP - (first - 1), 0.0)
        a = ma * b / (b + HALVING)
        d = (1.0 - a) ** STEP
        m = price + (m - price) * d
        if j > steps - TRUTH_SAMPLES:
            mp = np.where(mech1, m, 1.0)
            w = gate_shares(mp, 1.0 - b1, enabled, rank, quantile)
            sub = w[:, el_idx]
            tot = sub.sum(-1, keepdims=True)
            acc += np.floor(1e6 * np.divide(sub, tot, out=np.zeros_like(sub), where=tot > 0))
    ppm = acc / TRUTH_SAMPLES
    out = np.zeros((P, len(eligible)))
    pos = {n: i for i, n in enumerate(el_nets)}
    for k, n in enumerate(eligible):
        if n in pos:
            out[:, k] = ppm[:, pos[n]]
    return out

def to_prediction(eligible, ppm_row):
    return {n: int(max(0, min(1_000_000, np.floor(v)))) for n, v in zip(eligible, ppm_row)}

"""Stage search around the path-median model. Shared setup: production burn, walk-forward table of young-subnet price moves."""
import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
EDG = (3.0, 7.0, 14.0, 30.0)
def bucket(a): return int(np.searchsorted(EDG, a, side="right"))          # 0..3 young, 4 = old
def setup(off):
    chain, ctx = load(off)
    # every (origin b, subnet): 7-day log price move relative to the cross-section median, with age at b
    tab = []; B = [b for b in chain.blocks if (b - chain.blocks[0]) % 1800 == 0]
    for b in B:
        s0, s1 = chain.snaps.get(b), chain.snaps.get(b + 7 * DAY)
        if s0 is None or s1 is None or s0.get("light") or s1.get("light"): continue
        p0, p1 = M3._prices(s0), M3._prices(s1); com = [n for n in p0 if n in p1]
        if len(com) < 40: continue
        y = {n: np.log(p1[n][0] / p0[n][0]) for n in com}; med = np.median(list(y.values())); first = s0.get("FirstEmissionBlockNumber", {})
        for n in com:
            if n in first: tab.append((b, n, (b - first[n]) / DAY, y[n] - med))
    tab = np.array(tab)
    for c in ctx:
        f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
        drift, p_off = M3.learn_tail(v2, c["S2"], 45)
        full = np.zeros(len(c["nets"]), bool)
        for i, n in enumerate(c["nets"]):
            if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]; full[i] = True
        c["burn_prod"] = burn; c["full"] = full; c["p_off"] = p_off; c["base_ppm"] = run(c, c["spot"], burn)[0]
        c["bk"] = np.array([bucket(a) for a in c["age"]])
        known = tab[tab[:, 0] + 7 * DAY <= c["S2"]] if len(tab) else tab
        c["pool"] = [known[(np.array([bucket(a) for a in known[:, 2]]) == k), 3] if len(known) else np.array([]) for k in range(5)]
        c["hs"] = np.sqrt(c["steps"] / 140)
    return chain, ctx
def rng_for(c, seed=5): return np.random.default_rng(seed + c["r"]["S"] % 100000)
def agg(ppm, q=0.5): return np.median(ppm, axis=0) if q == 0.5 else np.quantile(ppm, q, axis=0)
def gauss(c, rng, P, sd_young=0.5, amax=30.0, sd_old=0.0):
    return rng.standard_normal((P, len(c["nets"]))) * np.where(c["age"] < amax, sd_young, sd_old) * c["hs"]
def empirical(c, rng, P, center=True, shrink=1.0, min_pool=25, fallback=0.5, drift_w=0.0):
    """Young subnets draw their move from past young subnets of the same age bucket (only outcomes known at S2)."""
    z = np.zeros((P, len(c["nets"])))
    for i, k in enumerate(c["bk"]):
        if k >= 4: continue
        pool = c["pool"][k]
        if len(pool) >= min_pool:
            med = np.median(pool); d = rng.choice(pool, P)
            z[:, i] = ((d - med) * shrink + (0.0 if center else med) + drift_w * med) * c["hs"]
        else: z[:, i] = rng.standard_normal(P) * fallback * c["hs"]
    return z
def model(zfn, P=150, q=0.5, seed=5, rw=0.1, burnfn=None, center=None):
    def m(c):
        rng = rng_for(c, seed); z = zfn(c, rng, P)
        burn = np.broadcast_to(c["burn_prod"], z.shape) if burnfn is None else burnfn(c, rng, P)
        return finish(c, agg(run(c, (c["spot"] if center is None else c[center]) * np.exp(z), burn), q), rw)
    return m

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
OFF = int(os.environ.get("OFF", 0))
chain, ctx = load(OFF)
print("rounds", len(ctx), flush=True)
def px(snap, nets, fallback):
    out = []
    for i, n in enumerate(nets):
        try: v = decode.spot_price(snap, n) if snap is not None and snap.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan
        except Exception: v = np.nan
        out.append(v)
    return np.array(out)
for c in ctx:
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
    drift, p_off = M3.learn_tail(v2, c["S2"], 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    c["burn_prod"] = burn
    for d in (1, 3, 7):
        p = px(v2.snap(c["S2"] - d * DAY), c["nets"], None)
        r = np.log(c["spot"] / p); r = r - np.nanmedian(r); c[f"r{d}"] = np.where(np.isfinite(r), r, 0.0)
    lt = np.log(np.array([max(c["s"].get("SubnetTAO", {}).get(n, 0), 1) for n in c["nets"]], float)); c["ltao"] = lt - np.median(lt)
    c["base_ppm"] = run(c, c["spot"], c["burn_prod"])[0]
    c["carry2"] = harness.share_ppm(v2, c["S2"], c["el"])
def mk(price=None, burn=None, rw=0.1, post=None):
    def m(c):
        if price is None and burn is None: ppm = c["base_ppm"]
        else: ppm = run(c, c["spot"] if price is None else price(c), c["burn_prod"] if burn is None else burn(c))[0]
        p = finish(c, ppm, rw)
        return post(c, p) if post else p
    return m
def partial(lam, ref="mean"):
    def b(c):
        f = c["f"]; bp = c["burn_prod"].copy(); m = (f["low"] > 0.02) & (f["low"] < 0.98)
        tgt = np.minimum(f[ref], f["latest"]) if ref == "minml" else f[ref]
        bp[m] = f["low"][m] + lam * np.maximum(tgt[m] - f["low"][m], 0); return bp
    return b
def mom(k, key="r7", cap=0.5, k2=0.0):
    return lambda c: c["spot"] * np.exp(k * np.clip(c[key], -cap, cap) + k2 * np.clip(c["ltao"], -3, 3))
def shrink(beta):
    def post(c, p):
        c2 = c["carry2"]
        if c2 is None: return p
        return {n: int(max(0, round(np.exp(beta * np.log(p[n] + 100) + (1 - beta) * np.log(c2[n] + 100)) - 100))) for n in p}
    return post
models = {"prod": mk()}
for lam in (0.25, 0.5, 1.0): models[f"part_mean{lam}"] = mk(burn=partial(lam))
models["part_today.5"] = mk(burn=partial(0.5, "today")); models["part_latest.5"] = mk(burn=partial(0.5, "latest")); models["part_latest1"] = mk(burn=partial(1.0, "latest"))
for k in (0.1, 0.2, 0.4): models[f"mom7_{k}"] = mk(price=mom(k))
models["mom3_.2"] = mk(price=mom(0.2, "r3")); models["size_.01"] = mk(price=mom(0, k2=0.01)); models["size_.02"] = mk(price=mom(0, k2=0.02))
models["mom7.2+size.01"] = mk(price=mom(0.2, k2=0.01))
for rw in (0.0, 0.2, 0.3): models[f"rw{rw}"] = mk(rw=rw)
for b in (0.9, 0.8): models[f"shrink{b}"] = mk(post=shrink(b))
df = evaluate(ctx, models); df.to_parquet(f"research/exp2_{OFF}.parquet"); report(df, list(models))

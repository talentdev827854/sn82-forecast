import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
OFF = int(os.environ.get("OFF", 0))
chain, ctx = load(OFF); print("rounds", len(ctx), flush=True)
def px(snap, nets):
    out = []
    for n in nets:
        try: v = decode.spot_price(snap, n) if snap is not None and not snap.get("light") and snap.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan
        except Exception: v = np.nan
        out.append(v)
    return np.array(out)
for c in ctx:
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
    drift, p_off = M3.learn_tail(v2, c["S2"], 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    c["burn_prod"] = burn; c["base_ppm"] = run(c, c["spot"], burn)[0]
    with np.errstate(all="ignore"):
        H = np.array([np.log(px(v2.snap(c["S2"] - k * 360), c["nets"])) for k in range(0, 41)])
        for w in (20, 40):
            a = np.exp(np.nanmean(H[:w + 1], axis=0)); c[f"sm{w}"] = np.where((c["age"] < 14) & np.isfinite(a), a, c["spot"])
def mc(sd, center="spot", P=100, amax=14, seed=5):
    def m(c):
        rng = np.random.default_rng(seed + c["r"]["S"] % 100000)
        z = rng.standard_normal((P, len(c["nets"]))) * np.where(c["age"] < amax, sd, 0.0) * np.sqrt(c["steps"] / 140)
        ppm = run(c, c[center] * np.exp(z), np.broadcast_to(c["burn_prod"], z.shape))
        return finish(c, np.median(ppm, axis=0))
    return m
models = {"prod": lambda c: finish(c, c["base_ppm"]), "sm20": lambda c: finish(c, run(c, c["sm20"], c["burn_prod"])[0]), "sm40": lambda c: finish(c, run(c, c["sm40"], c["burn_prod"])[0])}
for sd in (0.3, 0.5, 0.8): models[f"mc{sd}"] = mc(sd)
for sd in (0.3, 0.5): models[f"mc{sd}_sm20"] = mc(sd, "sm20"); models[f"mc{sd}_sm40"] = mc(sd, "sm40")
models["mc.5_a30"] = mc(0.5, amax=30)
df = evaluate(ctx, models); df.to_parquet(f"research/exp7_{OFF}.parquet"); report(df, list(models))

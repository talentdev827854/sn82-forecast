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
    H = np.array([np.log(px(v2.snap(c["S2"] - k * 360), c["nets"])) for k in range(0, 41)])   # newest first
    c["H"] = H
def sm(win, amax):
    def m(c):
        with np.errstate(all="ignore"): avg = np.exp(np.nanmean(c["H"][:win + 1], axis=0))
        price = np.where((c["age"] < amax) & np.isfinite(avg), avg, c["spot"])
        return finish(c, run(c, price, c["burn_prod"])[0])
    return m
models = {"prod": lambda c: finish(c, c["base_ppm"])}
for win in (10, 20, 40):
    for amax in (14, 30, 1e9): models[f"sm{win}_a{int(min(amax, 999))}"] = sm(win, amax)
df = evaluate(ctx, models); df.to_parquet(f"research/exp6_{OFF}.parquet"); report(df, list(models))

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
OFF = int(os.environ.get("OFF", 0))
chain, ctx = load(OFF)
print("rounds", len(ctx), flush=True)
def spots(snap, nets):
    out = []
    for n in nets:
        try: v = decode.spot_price(snap, n) if snap is not None and snap.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan
        except Exception: v = np.nan
        out.append(v)
    return np.array(out)
rng = np.random.default_rng(3)
for c in ctx:
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]; S2 = c["S2"]
    drift, p_off = M3.learn_tail(v2, S2, 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    c["burn_prod"] = burn
    hist = np.array([spots(v2.snap(S2 - j * 360), c["nets"]) for j in range(0, 6)])      # newest first
    with np.errstate(all="ignore"):
        lh = np.log(hist)
        for k in (2, 3, 6):
            m = np.nanmean(lh[:k], axis=0); c[f"sm{k}"] = np.where(np.isfinite(m), np.exp(m), c["spot"])
        # daily relative log-return volatility over the last 14 days
        days = np.array([np.log(spots(v2.snap(S2 - d * DAY), c["nets"])) for d in range(0, 15)])
        r = -np.diff(days, axis=0); r = r - np.nanmedian(r, axis=1, keepdims=True)
        sd = np.nanstd(r, axis=0); sd = np.where(np.isfinite(sd) & (sd > 0), sd, np.nanmedian(sd)); c["sd"] = np.clip(sd, 0.005, 0.25)
    c["base_ppm"] = run(c, c["spot"], c["burn_prod"])[0]
def mk(price=None, rw=0.1):
    def m(c):
        ppm = c["base_ppm"] if price is None else run(c, price(c), c["burn_prod"])[0]
        return finish(c, ppm, rw)
    return m
def mc(P=120, scale=1.0, agg="median"):
    def m(c):
        hd = c["steps"] * 360 / DAY
        z = rng.standard_normal((P, len(c["nets"]))) * c["sd"] * np.sqrt(hd) * scale
        ppm = run(c, c["spot"] * np.exp(z), np.broadcast_to(c["burn_prod"], z.shape))
        row = np.median(ppm, axis=0) if agg == "median" else np.exp(np.mean(np.log(ppm + 100), axis=0)) - 100
        return finish(c, row, 0.1)
    return m
# walk-forward bias correction
def biased(inner, look_days=3, shrink=0.5, by_group=True):
    hist = []      # (T, group -> median residual)
    def m(c):
        p = inner(c); r = c["r"]
        avail = [h for h in hist if h[0] <= c["S2"] and h[0] >= c["S2"] - look_days * DAY]
        out = dict(p)
        if len(avail) >= 5:
            for g in ("large", "mid", "near"):
                adj = shrink * float(np.median([h[1][g if by_group else "all"] for h in avail]))
                for n, gg in r["groups"].items():
                    if gg == g: out[n] = int(max(0, round((p[n] + 100) * np.exp(adj) - 100)))
        res = {g: [] for g in ("large", "mid", "near", "all")}
        for n, gg in r["groups"].items():
            if gg in res:
                v = np.log(r["truth"][n] + 100) - np.log(p[n] + 100); res[gg].append(v); res["all"].append(v)
        hist.append((r["T"], {g: float(np.median(v)) for g, v in res.items()}))
        return out
    return m
models = {"prod": mk(), "sm2": mk(lambda c: c["sm2"]), "sm3": mk(lambda c: c["sm3"]), "sm6": mk(lambda c: c["sm6"]),
          "mc_med": mc(), "mc_med.5": mc(scale=0.5), "mc_geo": mc(agg="geo"),
          "bias_g3_.5": biased(mk()), "bias_g3_1": biased(mk(), shrink=1.0), "bias_g5_.5": biased(mk(), look_days=5), "bias_all3_.5": biased(mk(), by_group=False),
          "bias_large": None}
def bias_large(inner=mk(), look_days=3, shrink=0.5):
    b = biased(inner, look_days, shrink)
    def m(c):
        p0 = inner(c); p1 = b(c)
        return {n: (p1[n] if c["r"]["groups"][n] == "large" else p0[n]) for n in p0}
    return m
models["bias_large"] = bias_large()
df = evaluate(ctx, models); df.to_parquet(f"research/exp3_{OFF}.parquet"); report(df, list(models))

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
import production
OFF = int(os.environ.get("OFF", 0))
chain, ctx = load(OFF); print("rounds", len(ctx), flush=True)
early = production.best()
for c in ctx:
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
    drift, p_off = M3.learn_tail(v2, c["S2"], 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    c["burn_prod"] = burn; c["base_ppm"] = run(c, c["spot"], burn)[0]
    c["carry2"] = harness.share_ppm(v2, c["S2"], c["el"]); c["early"] = early(chain.view(c["r"]["S"]), c["r"])
    c["agemap"] = dict(zip(c["nets"], c["age"]))
G = lambda a, b, w: int(max(0, round(np.exp((1 - w) * np.log(a + 100) + w * np.log(b + 100)) - 100)))
def blend_early(w):
    def m(c):
        p = finish(c, c["base_ppm"]); e = c["early"]
        return p if e is None else {n: G(p[n], e[n], w) for n in p}
    return m
def young_hedge(w, amax):
    def m(c):
        p = finish(c, c["base_ppm"]); c2 = c["carry2"]
        if c2 is None: return p
        return {n: (G(p[n], c2[n], w) if c["agemap"].get(n, 999) < amax else p[n]) for n in p}
    return m
def young_fixed(d3, d7):
    def m(c):
        h = c["steps"] / 140; dr = np.where(c["age"] <= 3, d3, np.where(c["age"] <= 7, d7, 0.0)) * h
        return finish(c, run(c, c["spot"] * np.exp(dr), c["burn_prod"])[0])
    return m
models = {"prod": lambda c: finish(c, c["base_ppm"])}
for w in (0.1, 0.2, 0.3, 0.5): models[f"early{w}"] = blend_early(w)
for w, a in ((0.3, 7), (0.5, 7), (0.3, 14), (0.5, 14)): models[f"yhedge{w}_{a}"] = young_hedge(w, a)
models["yfix-.5-.25"] = young_fixed(-0.5, -0.25); models["yfix-.25-.1"] = young_fixed(-0.25, -0.1)
df = evaluate(ctx, models); df.to_parquet(f"research/exp5_{OFF}.parquet"); report(df, list(models))

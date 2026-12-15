import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
OFF = int(os.environ.get("OFF", 0))
chain, ctx = load(OFF); print("rounds", len(ctx), flush=True)
for c in ctx:
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
    drift, p_off = M3.learn_tail(v2, c["S2"], 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    c["burn_prod"] = burn; c["base_ppm"] = run(c, c["spot"], burn)[0]
TAB = lambda age: np.where(age < 7, 0.7, np.where(age < 14, 0.45, np.where(age < 30, 0.2, 0.0)))
def mc(sdf, P=100, seed=5, agg="median"):
    def m(c):
        rng = np.random.default_rng(seed + c["r"]["S"] % 100000)
        z = rng.standard_normal((P, len(c["nets"]))) * sdf(c["age"]) * np.sqrt(c["steps"] / 140)
        ppm = run(c, c["spot"] * np.exp(z), np.broadcast_to(c["burn_prod"], z.shape))
        return finish(c, np.median(ppm, axis=0) if agg == "median" else np.exp(np.mean(np.log(ppm + 100), axis=0)) - 100)
    return m
f30 = lambda a: np.where(a < 30, 0.5, 0.0); f14 = lambda a: np.where(a < 14, 0.8, 0.0)
models = {"prod": lambda c: finish(c, c["base_ppm"]),
          "a30_s5": mc(f30), "a30_s11": mc(f30, seed=11), "a30_P300": mc(f30, P=300, seed=7),
          "a14_s5": mc(f14), "a14_s11": mc(f14, seed=11),
          "tab_s5": mc(TAB), "tab_s11": mc(TAB, seed=11), "tab_P300": mc(TAB, P=300, seed=7), "tab_geo": mc(TAB, agg="geo"),
          "a60_.5": mc(lambda a: np.where(a < 60, 0.5, 0.0)), "a30_.3": mc(lambda a: np.where(a < 30, 0.3, 0.0))}
df = evaluate(ctx, models); df.to_parquet(f"research/exp8_{OFF}.parquet"); report(df, list(models))

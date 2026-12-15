import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab2 import *
OFF = int(os.environ.get("OFF", 0)); chain, ctx = setup(OFF); print("rounds", len(ctx), "pool sizes at last round", [len(p) for p in ctx[-1]["pool"]], flush=True)
G = lambda **k: (lambda c, rng, P: gauss(c, rng, P, **k)); E_ = lambda **k: (lambda c, rng, P: empirical(c, rng, P, **k))
def burn_bern(c, rng, P):         # 100%-burn subnets switch on with their learned probability, per path
    b = np.broadcast_to(c["burn_prod"], (P, len(c["nets"]))).copy()
    for i in np.where(c["full"])[0]: b[:, i] = np.where(rng.random(P) < c["p_off"][int(c["age"][i] < 14)], 0.0, 1.0)
    return b
def burn_mix(c, rng, P):          # subnets whose burn moved this week: each path picks low / latest / week mean
    f = c["f"]; b = np.broadcast_to(c["burn_prod"], (P, len(c["nets"]))).copy()
    mv = np.where((np.maximum(f["latest"], f["mean"]) - f["low"] > 0.1) & ~c["full"])[0]
    for i in mv: b[:, i] = rng.choice([f["low"][i], f["low"][i], min(f["latest"][i], 1.0), f["mean"][i]], P)
    return b
models = {"prod": lambda c: finish(c, c["base_ppm"]), "live": model(G())}
models.update({"old.05": model(G(sd_old=0.05)), "old.10": model(G(sd_old=0.10)), "q45": model(G(), q=0.45), "q55": model(G(), q=0.55),
               "emp_c": model(E_(center=True)), "emp_d": model(E_(center=False)), "emp_c.7": model(E_(center=True, shrink=0.7)), "emp_d.5": model(E_(center=True, drift_w=0.5)),
               "bern": model(G(), burnfn=burn_bern), "bmix": model(G(), burnfn=burn_mix), "rw0": model(G(), rw=0.0), "rw.2": model(G(), rw=0.2),
               "a30_.7": model(G(sd_young=0.7)), "a45_.5": model(G(amax=45.0))})
df = evaluate(ctx, models); df.to_parquet(f"research/exp9_{OFF}.parquet"); report(df, list(models), ref="live")

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab2 import *
OFF = int(os.environ.get("OFF", 0)); chain, ctx = setup(OFF); print("rounds", len(ctx), flush=True)
G = lambda **k: (lambda c, rng, P: gauss(c, rng, P, **k))
def yfb(p_stay, amax=14.0, det=False):
    """Young subnets at ~100% burn for the whole last day, whose 7-day low is lower: stay at 100% with p_stay, else the low."""
    def fn(c, rng, P):
        f = c["f"]; b = np.broadcast_to(c["burn_prod"], (P, len(c["nets"]))).copy()
        for i in np.where((f["latest"] >= 0.99) & (f["today"] >= 0.9) & (f["low"] < 0.99) & (c["age"] < amax))[0]:
            b[:, i] = 1.0 if det else np.where(rng.random(P) < p_stay, 1.0, f["low"][i])
        return b
    return fn
models = {"live": model(G()), "q45": model(G(), q=0.45), "q47": model(G(), q=0.47), "old.05": model(G(sd_old=0.05)), "q45+old.05": model(G(sd_old=0.05), q=0.45),
          ".7+q45": model(G(sd_young=0.7), q=0.45), ".6": model(G(sd_young=0.6)), ".6+q47": model(G(sd_young=0.6), q=0.47),
          "yfb.55": model(G(), burnfn=yfb(0.55)), "yfb.7": model(G(), burnfn=yfb(0.7)), "yfb_det": model(G(), burnfn=yfb(1, det=True)), "yfb.55_a30": model(G(), burnfn=yfb(0.55, 30.0)),
          "yfb.55_all": model(G(), burnfn=yfb(0.3, 1e9)), "yfb.55+q45": model(G(), q=0.45, burnfn=yfb(0.55)), "yfb.55+q45+old": model(G(sd_old=0.05), q=0.45, burnfn=yfb(0.55))}
df = evaluate(ctx, models); df.to_parquet(f"research/exp10_{OFF}.parquet"); report(df, list(models), ref="live")

import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/research")
from lab import *
chain, ctx = load(0)
print("rounds", len(ctx), flush=True)
def tail_burn(c):
    f = c["f"]; burn = f["low"].copy(); v2 = c["v2"]
    drift, p_off = M3.learn_tail(v2, c["S2"], 45)
    for i, n in enumerate(c["nets"]):
        if f["latest"][i] >= 0.99 and burn[i] >= 0.99 and c["org"][i] < 100: burn[i] = 1.0 - p_off[int(c["age"][i] < 14)]
    return burn
for c in ctx:
    c["burn_prod"] = tail_burn(c)
    T = c["r"]["T"]; sT = chain.snaps[T]; vT = chain.view(T)
    c["bT"] = M2.burn_feats(vT, T, c["nets"], days=1)["today"]
    c["pT"] = np.array([decode.spot_price(sT, n) if sT.get("SubnetTAO", {}).get(n, 0) > 0 and n in sT["SubnetMovingPrice"] else c["spot"][i] for i, n in enumerate(c["nets"])])
    c["enT"] = np.array([bool(sT["SubnetEmissionEnabled"].get(n, True)) for n in c["nets"]])
    c["tailm"] = c["org"] < 100
def mk(price=None, burn=None, en=False, rw=0.1):
    def m(c):
        p = c["spot"] if price is None else price(c); b = c["burn_prod"] if burn is None else burn(c)
        s = c["s"]
        if en:
            s = dict(s); s["SubnetEmissionEnabled"] = {n: bool(e) for n, e in zip(c["nets"], c["enT"])}
        return finish(c, run(c, p, b, s=s)[0], rw)
    return m
W = lambda mask, a, b: np.where(mask, a, b)
models = {"prod": mk(),
          "prod_r0": mk(rw=0),
          "orc_burn_all": mk(burn=lambda c: c["bT"], rw=0),
          "orc_burn_tail": mk(burn=lambda c: W(c["tailm"], c["bT"], c["burn_prod"]), rw=0),
          "orc_burn_scored": mk(burn=lambda c: W(~c["tailm"], c["bT"], c["burn_prod"]), rw=0),
          "orc_price_all": mk(price=lambda c: c["pT"], rw=0),
          "orc_price_tail": mk(price=lambda c: W(c["tailm"], c["pT"], c["spot"]), rw=0),
          "orc_price_scored": mk(price=lambda c: W(~c["tailm"], c["pT"], c["spot"]), rw=0),
          "orc_tail_all": mk(price=lambda c: W(c["tailm"], c["pT"], c["spot"]), burn=lambda c: W(c["tailm"], c["bT"], c["burn_prod"]), en=True, rw=0),
          "orc_en": mk(en=True, rw=0),
          "orc_everything": mk(price=lambda c: c["pT"], burn=lambda c: c["bT"], en=True, rw=0)}
df = evaluate(ctx, models); df.to_parquet("research/exp1.parquet"); report(df, list(models))

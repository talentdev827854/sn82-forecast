import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2, sim, decode, production
chain = harness.Chain()
allr = [r for r in backtest.rounds(chain, every=360) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
idx = np.unique(np.round(np.linspace(0, len(allr) - 1, 100)).astype(int)); rnds = [allr[i] for i in idx]
print("available", len(allr), "chosen", len(rnds), "from", rnds[0]["S"], "to", rnds[-1]["S"])
def oracle(use_price, use_burn):
    def model(view, rnd):
        S, T = rnd["S"], rnd["T"]; s = chain.snaps[S]; nets = sim.emit_set(s)
        win = [chain.snaps[T - k * 360] for k in range(20)]
        p_now = np.array([decode.spot_price(s, n) for n in nets]); b_now = np.array([min(s["MinerBurned"].get(n, 0), 1) for n in nets])
        p_fut = np.array([np.exp(np.mean([np.log(max(decode.spot_price(w, n), 1e-12)) for w in win if n in w["SubnetMovingPrice"]] or [np.log(max(decode.spot_price(s, n), 1e-12))])) for n in nets])
        b_fut = np.array([np.mean([min(w["MinerBurned"].get(n, 0), 1) for w in win]) for n in nets])
        ppm = sim.project(s, S, rnd["eligible"], p_fut if use_price else p_now, b_fut if use_burn else b_now, price_start=p_now)
        return sim.to_prediction(rnd["eligible"], ppm[0])
    return model
def trend(k):          # burn already at its weekly low and falling over the week: extrapolate further down
    def fn(view, S, nets, f):
        falling = (f["latest"] <= f["low"] + 0.02) & (f["high"] > f["low"] + 0.1)
        return np.where(falling, np.maximum(f["low"] - k * (f["high"] - f["low"]), 0.0), f["low"])
    return fn
def scale(c):
    return lambda view, S, nets, f: c * f["low"]
def shifted(base, c):
    def model(view, rnd):
        p = base(view, rnd)
        return {n: int(max(0, np.floor((p[n] + 100) * np.exp(c.get(rnd["groups"][n], c["near"])) - 100))) for n in rnd["eligible"]}
    return model
low7 = M.make_sim(1, 1, "revert:7:1.0"); C = M2.make_custom
mods = {"production": production.best(), "low7": low7,
        "trend_.5": C(trend(.5)), "trend_1": C(trend(1.0)), "scale_.7": C(scale(.7)), "scale_.4": C(scale(.4)), "scale_0": C(scale(0.0)),
        "shift": shifted(low7, {"large": -0.02, "mid": -0.03, "near": -0.04}),
        "ORACLE_burn": oracle(False, True), "ORACLE_price": oracle(True, False), "ORACLE_both": oracle(True, True)}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt100.parquet")
print(f"{'model':14s} {'mean':>8s} {'worst':>8s} {'max':>8s} {'median':>8s} {'won%':>5s}")
for m in mods:
    e = (df.hurdle - df[m]) / 1e6
    print(f"{m:14s} {e.mean():8.4f} {e.min():8.4f} {e.max():8.4f} {e.median():8.4f} {100 * (e > 0).mean():5.0f}")

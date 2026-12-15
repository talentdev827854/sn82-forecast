import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, sim, decode, production
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=1800) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
def oracle(use_price, use_burn):
    def model(view, rnd):
        S, T = rnd["S"], rnd["T"]; s = chain.snaps[S]; nets = sim.emit_set(s)
        # mean of realised spot / burn over the truth window (this is cheating on purpose)
        win = [chain.snaps[T - k * 360] for k in range(20)]
        p_now = np.array([decode.spot_price(s, n) for n in nets]); b_now = np.array([min(s["MinerBurned"].get(n, 0), 1) for n in nets])
        p_fut = np.array([np.exp(np.mean([np.log(max(decode.spot_price(w, n), 1e-12)) for w in win if n in w["SubnetMovingPrice"]] or [np.log(max(decode.spot_price(s, n), 1e-12))])) for n in nets])
        b_fut = np.array([np.mean([min(w["MinerBurned"].get(n, 0), 1) for w in win]) for n in nets])
        ppm = sim.project(s, S, rnd["eligible"], p_fut if use_price else p_now, b_fut if use_burn else b_now, price_start=p_now)
        return sim.to_prediction(rnd["eligible"], ppm[0])
    return model
mods = {"production": production.best(), "sim": M.make_sim(1, 1), "oracle_price": oracle(True, False), "oracle_burn": oracle(False, True), "oracle_both": oracle(True, True)}
df = backtest.run(chain, rnds, mods)
backtest.summarise(df, ["carry", "roll"] + list(mods), "oracle decomposition (oracles see the future; they show what each input is worth)")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in ["roll", "sim", "production", "oracle_price", "oracle_burn", "oracle_both"]})

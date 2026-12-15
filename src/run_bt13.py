import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M, models2 as M2
chain = harness.Chain()
rnds = [r for r in backtest.rounds(chain, every=720) if chain.snaps[r["S"]].get("EmissionBarRank", 0) > 0]
print("grid", len(chain.blocks), "rounds", len(rnds))
C = M2.make_custom
mods = {"low7": M.make_sim(1, 1, "revert:7:1.0"), "custom_low": C(),
        "cond_.5_.5": C(M2.cond_low(.5, .5)), "cond_.5_0": C(M2.cond_low(.5, 0.0)), "cond_.3_.5": C(M2.cond_low(.3, .5)), "cond_.5_.5_f.3": C(M2.cond_low(.5, .5, .3)),
        "frac_1": C(M2.frac_blend(1.0)), "frac_.5": C(M2.frac_blend(.5)), "frac_.25": C(M2.frac_blend(.25)),
        "fit_r1": C(M2.fit_burn(ridge=1)), "fit_r5": C(M2.fit_burn(ridge=5)), "fit_r.2": C(M2.fit_burn(ridge=.2)),
        "mom+.3": C(None, M2.momentum(.3)), "mom-.3": C(None, M2.momentum(-.3)), "mom+.3_3d": C(None, M2.momentum(.3, 3)), "mom-.3_3d": C(None, M2.momentum(-.3, 3)), "mom+.3_abs": C(None, M2.momentum(.3, 7, .5, False))}
df = backtest.run(chain, rnds, mods); df.to_parquet("/home/user/Documents/sn82-forecast/out/bt13.parquet")
backtest.summarise(df, ["roll"] + list(mods), "all rank-regime rounds")
backtest.summarise(df[df.S >= rnds[0]["S"] + 3 * 7200], ["roll"] + list(mods), "rounds with >= 3 days of in-regime history")
for g in ("large", "mid", "near"):
    print(g, {m: round(df[f"{m}|{g}"].mean()) for m in mods})

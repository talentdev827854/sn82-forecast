import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd, harness, backtest, models as M
chain = harness.Chain()
print("grid snapshots", len(chain.blocks), chain.blocks[0], "..", chain.blocks[-1])
every = int(sys.argv[1]) if len(sys.argv) > 1 else 7200
rnds = backtest.rounds(chain, every=every)
print("rounds with truth:", len(rnds), "first S", rnds[0]["S"] if rnds else None)
simA = M.make_sim(1, 1)
mods = {"simA": simA, "sim_p3_b20": M.make_sim(3, 20), "sim_p1_b20": M.make_sim(1, 20), "sim_p20_b20": M.make_sim(20, 20),
        "sim_p3_b60": M.make_sim(3, 60), "sim_p3_b20med": M.make_sim(3, 20, "median"),
        "blend50": M.blend(M.make_sim(3, 20), M.carry, 0.5), "blend75": M.blend(M.make_sim(3, 20), M.carry, 0.75),
        "mc": M.make_mc(paths=300)}
df = backtest.run(chain, rnds, mods)
df.to_parquet("/home/user/Documents/sn82-forecast/out/bt.parquet")
with pd.option_context("display.width", 250, "display.float_format", "{:,.0f}".format):
    print(df[["date", "rank", "carry", "roll", "hurdle"] + list(mods)].to_string(index=False))
backtest.summarise(df, ["carry", "roll"] + list(mods), "all rounds")
cur = df[df["rank"] > 0]
if len(cur): backtest.summarise(cur, ["carry", "roll"] + list(mods), "current rule only (rank gate)")
for g in ("large", "mid", "near"):
    print(g, {m: round(cur[f"{m}|{g}"].mean()) for m in ["carry", "roll", "simA", "sim_p3_b20", "mc"] if f"{m}|{g}" in cur})

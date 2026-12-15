import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, decode, numpy as np
chain = harness.Chain(offset=0); B = chain.blocks; last = chain.snaps[B[-1]]
first = last["FirstEmissionBlockNumber"]; DAY = 7200
young = sorted((b, n) for n, b in first.items() if b > B[-1] - 60 * DAY)
print("head", B[-1], "subnets started in last 60d:", len(young))
def px(s, n):
    try: return decode.spot_price(s, n) if s.get("SubnetTAO", {}).get(n, 0) > 0 else np.nan
    except Exception: return np.nan
for b, n in young:
    line = []
    for d in (0.25, 1, 2, 3, 5, 7, 10, 14, 21, 28):
        g = min(B, key=lambda x: abs(x - (b + d * DAY)))
        if abs(g - (b + d * DAY)) > 400 or chain.snaps[g].get("light"): line.append("   -  "); continue
        s = chain.snaps[g]; line.append(f"{px(s, n):6.4f}")
    s = last
    print(f"net{n:4d} start {b} age {(B[-1]-b)/DAY:5.1f}d burn {s['MinerBurned'].get(n,0):.2f} mp {s['SubnetMovingPrice'].get(n,0):.4f} | " + " ".join(line))

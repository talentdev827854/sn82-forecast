import sys; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, decode, numpy as np
S = int(sys.argv[1]); nets = [int(x) for x in sys.argv[2].split(",")]; chain = harness.Chain(align=S)
print("step(360 blk) from S | spot per net", nets)
for k in list(range(-20, 21, 2)) + [19] + list(range(30, 141, 10)):
    s = chain.snaps.get(S + k * 360)
    if s is None: continue
    print("%4d " % k + " ".join("%.4f" % decode.spot_price(s, n) if s.get("SubnetTAO", {}).get(n, 0) > 0 else "   -  " for n in nets) + "   mp " + " ".join("%.4f" % s["SubnetMovingPrice"].get(n, 0) for n in nets))

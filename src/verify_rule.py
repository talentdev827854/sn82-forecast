import asyncio, sys
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import decode
from rpc import Rpc

def model_shares(s, theta=None, h=3.0):
    nets = [n for n in s["SubnetTaoInEmission"] if n != 0 and n in s.get("FirstEmissionBlockNumber", {})]
    mp = {n: (s["SubnetMovingPrice"].get(n, 0.0) if s["SubnetMechanism"].get(n, 0) == 1 else 1.0) for n in nets}
    tot = sum(mp.values()); sh = {n: mp[n] / tot for n in nets}
    w = {n: sh[n] * (1 - min(s["MinerBurned"].get(n, 0.0), 1.0)) for n in nets}
    tw = sum(w.values()); w = {n: v / tw for n, v in w.items()} if tw > 0 else sh
    theta = s.get("EmissionGateBar", 0.0) if theta is None else theta
    if theta > 0:
        g = {n: (v / (1 + (theta / v) ** h) if v > 0 else 0.0) for n, v in w.items()}
        tg = sum(g.values()); w = {n: v / tg for n, v in g.items()} if tg > 0 else w
    en = {n: s["SubnetEmissionEnabled"].get(n, True) for n in nets}
    if not all(en.values()):
        te = sum(v for n, v in w.items() if en[n]); w = {n: (v / te if en[n] and te > 0 else 0.0) for n, v in w.items()}
    return w

def real_shares(s):
    e = {n: s["SubnetTaoInEmission"].get(n, 0) + s["SubnetExcessTao"].get(n, 0) for n in s["SubnetTaoInEmission"] if n != 0}
    t = sum(e.values()); return {n: v / t for n, v in e.items()} if t else {}

async def price_check(con, block):
    s = decode.snapshot(con, block); r = Rpc()
    h = await r.call("chain_getBlockHash", [block]); worst = 0
    for n in sorted(s["SubnetTAO"])[1:40]:
        v = await r.call("state_call", ["SwapRuntimeApi_current_alpha_price", "0x" + n.to_bytes(2, "little").hex(), h])
        chain = int.from_bytes(bytes.fromhex(v[2:]), "little") / 1e9; mine = decode.spot_price(s, n)
        if chain > 0: worst = max(worst, abs(mine / chain - 1))
    await r.close(); print(f"spot price formula vs chain call @ {block}: worst relative error {worst:.2e} over 39 subnets")

if __name__ == "__main__":
    con = decode.connect(); bl = decode.blocks(con)
    print("snapshots", len(bl), bl[0][0], "..", bl[-1][0])
    asyncio.run(price_check(con, bl[-1][0]))
    for b, ts, spec in bl[:: max(1, len(bl) // 12)]:
        s = decode.snapshot(con, b); m = model_shares(s); r = real_shares(s)
        errs = sorted(((abs(m.get(n, 0) - r.get(n, 0)), n) for n in set(m) | set(r)), reverse=True)
        rel = max((abs(m.get(n, 0) / r[n] - 1) for n in r if r[n] > 1e-4), default=0)
        print(f"block {b} spec {spec} rank {s.get('EmissionBarRank')} bar {s.get('EmissionGateBar', 0):.6f} nets {len(m)}/{len(r)} "
              f"max_abs_share_err {errs[0][0]:.2e} (net {errs[0][1]}) max_rel_err(>100ppm) {rel:.2e} emitted/block {sum(s['SubnetTaoInEmission'].values()) + sum(s['SubnetExcessTao'].values())} of {s.get('BlockEmission')}")

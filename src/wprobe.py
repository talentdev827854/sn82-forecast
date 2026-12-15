import sys, asyncio, time; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
from rpc import Rpc, prefix
async def keys(rpc, pre, h):
    out, start = [], None
    while True:
        page = await rpc.call("state_getKeysPaged", ["0x" + pre.hex(), 1000, start, h])
        out += page
        if len(page) < 1000: return out
        start = page[-1]
async def main(block):
    rpc = Rpc(); t = time.time()
    h = await rpc.call("chain_getBlockHash", [block])
    wk = await keys(rpc, prefix("SubtensorModule", "Weights"), h); print("weights keys", len(wk), round(time.time() - t, 1))
    size = 0; vals = {}
    for i in range(0, len(wk), 400):
        res = await rpc.call("state_queryStorageAt", [wk[i:i + 400], h])
        for k, v in res[0]["changes"]:
            vals[k] = v; size += len(v or "") // 2
    print("weights bytes", size, round(time.time() - t, 1))
    for item in ("Incentive", "StakeWeight", "ValidatorPermit"):
        ks = await keys(rpc, prefix("SubtensorModule", item), h); print(item, len(ks), round(time.time() - t, 1))
    nets = {}
    for k in wk:
        idx = int.from_bytes(bytes.fromhex(k[2 + 64:2 + 68]), "little"); nets[idx] = nets.get(idx, 0) + 1
    print("indices", len(nets), "max idx", max(nets), "mech>0:", sorted(i for i in nets if i >= 4096)[:20])
asyncio.run(main(int(sys.argv[1])))

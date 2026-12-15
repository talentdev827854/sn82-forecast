import asyncio, json, sys
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
from rpc import Rpc, prefix
ITEMS = sys.argv[1:]
async def main():
    r = Rpc(); head = await r.call("chain_getFinalizedHead", [])
    for full in ITEMS:
        pal, item = full.split(".")
        p = "0x" + prefix(pal, item).hex()
        keys = await r.call("state_getKeysPaged", [p, 300, None, head])
        plain = await r.call("state_getStorage", [p, head])
        lens = sorted({(len(k) - len(p)) // 2 for k in keys})
        v = (await r.call("state_getStorage", [keys[0], head])) if keys else plain
        print(f"{full:45s} keys={len(keys):4d} suffix_len={lens} sample={v}")
    await r.close()
asyncio.run(main())

"""Archive collector: raw storage snapshots on a fixed block grid -> SQLite.

Read-only. Raw hex is stored so decoders can be fixed without re-fetching.
Usage: collect.py [--days 60] [--step 120] [--workers 3] [--follow]
"""
import argparse, asyncio, json, sqlite3, sys, time
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
from rpc import Rpc, prefix, suffix

DB = "/home/user/Documents/sn82-forecast/data/chain.sqlite"
GRID_OFFSET = 141         # validator sampling blocks are == 141 (mod 360), == 21 (mod 120)
MAX_NETUID = 160
MAPS = {  # item -> (pallet, hasher)
    "SubnetTaoInEmission": ("SubtensorModule", "identity"),
    "SubnetExcessTao": ("SubtensorModule", "identity"),
    "SubnetAlphaInEmission": ("SubtensorModule", "identity"),
    "SubnetAlphaOutEmission": ("SubtensorModule", "identity"),
    "SubnetMovingPrice": ("SubtensorModule", "identity"),
    "SubnetTAO": ("SubtensorModule", "identity"),
    "SubnetAlphaIn": ("SubtensorModule", "identity"),
    "SubnetAlphaOut": ("SubtensorModule", "identity"),
    "SubnetVolume": ("SubtensorModule", "identity"),
    "SubnetEmissionEnabled": ("SubtensorModule", "identity"),
    "NetworksAdded": ("SubtensorModule", "identity"),
    "MinerBurned": ("SubtensorModule", "identity"),
    "SubnetTaoFlow": ("SubtensorModule", "identity"),
    "SubnetEmaTaoFlow": ("SubtensorModule", "identity"),
    "SubnetProtocolFlow": ("SubtensorModule", "identity"),
    "SubnetEmaProtocolFlow": ("SubtensorModule", "identity"),
    "FirstEmissionBlockNumber": ("SubtensorModule", "identity"),
    "NetworkRegisteredAt": ("SubtensorModule", "identity"),
    "SubnetMechanism": ("SubtensorModule", "identity"),
    "SwapBalancer": ("Swap", "twox64concat"),
}
PLAIN = {
    "SubnetMovingAlpha": "SubtensorModule", "EmissionBarQuantile": "SubtensorModule",
    "EmissionBarRank": "SubtensorModule", "EmissionGateExponent": "SubtensorModule",
    "EmissionGateBar": "SubtensorModule", "NetTaoFlowEnabled": "SubtensorModule",
    "TaoFlowCutoff": "SubtensorModule", "FlowNormExponent": "SubtensorModule",
    "FlowEmaSmoothingFactor": "SubtensorModule", "BlockEmission": "SubtensorModule",
    "EMAPriceHalvingBlocks": "SubtensorModule", "TotalIssuance": "SubtensorModule",
    "TotalStake": "SubtensorModule", "Now": "Timestamp",
}

def build_keys():
    keys = {}
    for item, (pallet, hasher) in MAPS.items():
        p = prefix(pallet, item)
        for n in range(MAX_NETUID + 1):
            keys["0x" + (p + suffix(hasher, n)).hex()] = (item, n)
    for item, pallet in PLAIN.items():
        keys["0x" + prefix(pallet, item).hex()] = (item, None)
    return keys

KEYS = build_keys()
TIER_A = {"SubnetTaoInEmission", "SubnetExcessTao", "SubnetMovingPrice", "SubnetTAO", "SubnetAlphaIn", "SwapBalancer",
          "MinerBurned", "SubnetEmissionEnabled", "NetworksAdded", "SubnetMechanism", "FirstEmissionBlockNumber"} | set(PLAIN)
KEYLIST = list(KEYS)
CHUNK = 1800
TIER = "all"

def set_tier(tier):
    global KEYLIST, TIER
    TIER = tier
    if tier == "A":
        KEYLIST = [k for k, (item, n) in KEYS.items() if item in TIER_A and (n is None or n <= 145)]
    elif tier == "E":   # light: just what drives and defines the shares
        light = {"SubnetTaoInEmission", "SubnetExcessTao", "SubnetMovingPrice", "MinerBurned", "NetworksAdded",
                 "EmissionBarRank", "EmissionGateBar", "EmissionBarQuantile", "SubnetMovingAlpha", "Now"}
        KEYLIST = [k for k, (item, n) in KEYS.items() if item in light and (n is None or n <= 140)]
    elif tier == "B":
        KEYLIST = [k for k, (item, n) in KEYS.items() if item not in TIER_A and (n is None or n <= 145)]

def db():
    con = sqlite3.connect(DB, timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS snap (block INTEGER PRIMARY KEY, hash TEXT, ts_ms INTEGER, spec INTEGER)")
    con.execute("CREATE TABLE IF NOT EXISTS kv (block INTEGER, item TEXT, vals TEXT, PRIMARY KEY (block, item))")
    return con

async def fetch(rpc, block):
    h = await rpc.call("chain_getBlockHash", [block])
    if h is None:
        return None
    out = {}
    for i in range(0, len(KEYLIST), CHUNK):
        res = await rpc.call("state_queryStorageAt", [KEYLIST[i:i + CHUNK], h])
        for k, v in res[0]["changes"]:
            if v is not None:
                item, n = KEYS[k]
                out.setdefault(item, {})["_" if n is None else str(n)] = v
    if TIER == "B":
        return h, None, None, out
    spec = (await rpc.call("state_getRuntimeVersion", [h]))["specVersion"]
    now = out.get("Now", {}).get("_")
    ts = int.from_bytes(bytes.fromhex(now[2:]), "little") if now else None
    return h, ts, spec, out

LIVE = "wss://entrypoint-finney.opentensor.ai:443"    # keeps state for only the last ~250 blocks, but its head is current
LIVE_WINDOW = 200

async def worker(name, queue, con, stats, url=None):
    rpc = Rpc(url) if url else Rpc()
    while True:
        try:
            block = queue.get_nowait()
        except asyncio.QueueEmpty:
            break
        try:
            got = await fetch(rpc, block)
            if got is None:
                stats["skipped"] += 1
                continue
            h, ts, spec, out = got
            if TIER == "B":
                out["_tierB"] = {"_": "0x01"}
            else:
                con.execute("INSERT OR REPLACE INTO snap VALUES (?,?,?,?)", (block, h, ts, spec))
            con.executemany("INSERT OR REPLACE INTO kv VALUES (?,?,?)",
                            [(block, item, json.dumps(vals, separators=(",", ":"))) for item, vals in out.items()])
            con.commit()
            stats["done"] += 1
        except Exception as error:
            stats["failed"] += 1
            print(f"[{name}] block {block} failed: {error!r}"[:300], flush=True)
        await asyncio.sleep(0.25)   # stay polite to the public node
    await rpc.close()

async def run(days, step, workers):
    con = db()
    rpc = Rpc()
    head = int((await rpc.call("chain_getHeader", [await rpc.call("chain_getFinalizedHead", [])]))["number"], 16)
    await rpc.close()
    first = head - days * 7200
    first += (GRID_OFFSET - first) % step
    have = {b for (b,) in con.execute("SELECT block FROM snap")}
    if TIER == "B":
        full = {b for (b,) in con.execute("SELECT block FROM kv WHERE item IN ('_tierB', 'SubnetVolume')")}
        todo = [b for b in have if b not in full and b >= first]
    else:
        todo = [b for b in range(first, head + 1, step) if b not in have]
    # validator sampling grid (== 141 mod 360) first, newest first; the finer grid fills in afterwards
    todo.sort(key=lambda b: (b % 360 != 141, -b))
    queue = asyncio.Queue()
    for b in todo:
        queue.put_nowait(b)
    stats = {"done": 0, "failed": 0, "skipped": 0}
    print(f"head {head}; grid {first}..{head} step {step}; have {len(have)}; todo {len(todo)}", flush=True)
    start = time.time()
    async def report():
        while not queue.empty():
            await asyncio.sleep(60)
            print(f"{time.strftime('%H:%M:%S')} done {stats['done']} failed {stats['failed']} left {queue.qsize()} "
                  f"({stats['done'] / max(time.time() - start, 1) * 60:.0f}/min)", flush=True)
    await asyncio.gather(report(), *(worker(f"w{i}", queue, con, stats) for i in range(workers)))
    print(f"finished: {stats}", flush=True)
    return stats

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--step", type=int, default=120)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--tier", default="all")
    a = ap.parse_args()
    set_tier(a.tier)
    asyncio.run(run(a.days, a.step, a.workers))


async def _head(url=None):
    rpc = Rpc(url) if url else Rpc()
    try:
        return int((await rpc.call("chain_getHeader", [await rpc.call("chain_getFinalizedHead", [])], retries=3))["number"], 16)
    finally:
        await rpc.close()

async def heads():
    """(archive head, live head). The archive node can lag the chain by hours; None if an endpoint is down."""
    out = []
    for url in (None, LIVE):
        try: out.append(await asyncio.wait_for(_head(url), 90))
        except Exception: out.append(None)
    return tuple(out)

async def ensure_blocks(blocks, tier="A"):
    """Fetch specific blocks that are not in the DB yet (used by the daily agent).
    Blocks the archive node has not reached yet are read from the live endpoint while it still holds their state."""
    set_tier(tier)
    con = db()
    have = {b for (b,) in con.execute("SELECT block FROM snap")}
    todo = [b for b in blocks if b not in have]
    stats = {"done": 0, "failed": 0, "skipped": 0}
    if not todo:
        return stats, 0
    arch, live = await heads()
    top = max(h for h in (arch, live, 0) if h is not None)
    q_arch, q_live = asyncio.Queue(), asyncio.Queue()
    for b in todo:
        if arch is not None and b <= arch: q_arch.put_nowait(b)
        elif live is not None and b <= live and live - b <= LIVE_WINDOW: q_live.put_nowait(b)
        else: stats["failed"] += 1          # not reachable on either endpoint right now
    jobs = [worker(f"w{i}", q_arch, con, stats) for i in range(2)] if not q_arch.empty() else []
    if not q_live.empty(): jobs.append(worker("live", q_live, con, stats, LIVE))
    if jobs: await asyncio.gather(*jobs)
    return stats, len(todo)

async def finalized_head():
    arch, live = await heads()
    if arch is None and live is None:
        raise RuntimeError("no endpoint reachable")
    return max(h for h in (arch, live) if h is not None)

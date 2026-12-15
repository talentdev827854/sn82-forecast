"""Scan block bodies for SN82 forecast / report commitments from every miner (public data, read-only).
Usage: scan_commits.py FIRST LAST  -> appends to out/scan/commits.jsonl, progress in out/scan/progress.txt"""
import sys, json, asyncio, os, websockets
URL = "wss://entrypoint-finney.opentensor.ai:443"; OUT = "/home/user/Documents/sn82-forecast/out/scan"
DOMS = {b"noah-fct-c1".hex(): "fct_commit", b"noah-fct-v1".hex(): "fct_reveal", b"noah-rpt-c1".hex(): "rpt_commit", b"noah-rpt-v1".hex(): "rpt_reveal"}
def compact_len(h):
    b0 = int(h[:2], 16); m = b0 & 3
    return {0: 2, 1: 4, 2: 8}.get(m, 2 + 2 * ((b0 >> 2) + 4))
def parse(n, xt):
    out = []; h = xt[2:]
    for dom, kind in DOMS.items():
        i = h.find(dom)
        if i < 0: continue
        body = h[compact_len(h):]; signer = body[4:68] if body[:2] in ("84", "85") and body[2:4] == "00" else None
        rec = {"block": n, "kind": kind, "signer": signer}
        p = h[i:]
        if kind.endswith("commit"):
            rec.update(netuid=int.from_bytes(bytes.fromhex(p[22:26]), "little"), aux=int.from_bytes(bytes.fromhex(p[26:30]), "little"), round=p[30:94], hash=p[94:158])
        elif kind == "rpt_reveal": rec["payload"] = p[:406]
        else: rec["payload_len"] = len(p) // 2; rec["payload"] = p[:1024]
        out.append(rec)
    return out
async def main(first, last):
    done = first - 1
    if os.path.exists(OUT + "/progress.txt"):
        a, b = map(int, open(OUT + "/progress.txt").read().split()); 
        if a == first: done = b
    async with websockets.connect(URL, max_size=2**26, ping_interval=20) as ws:
        rid = 0
        async def call(batch):
            nonlocal rid
            ids = {}
            for m, p, tag in batch:
                rid += 1; ids[rid] = tag; await ws.send(json.dumps({"jsonrpc": "2.0", "id": rid, "method": m, "params": p}))
            res = {}
            while len(res) < len(ids):
                r = json.loads(await ws.recv())
                if r.get("id") in ids:
                    if "error" in r: raise RuntimeError(str(r["error"])[:200])
                    res[ids[r["id"]]] = r["result"]
            return res
        n = done + 1
        with open(OUT + "/commits.jsonl", "a") as f:
            while n <= last:
                nums = list(range(n, min(n + 25, last + 1)))
                hs = await call([("chain_getBlockHash", [k], k) for k in nums])
                bl = await call([("chain_getBlock", [hs[k]], k) for k in nums])
                for k in nums:
                    for xt in bl[k]["block"]["extrinsics"]:
                        if "6e6f61682d" in xt:
                            for rec in parse(k, xt): f.write(json.dumps(rec) + "\n")
                f.flush(); n = nums[-1] + 1
                open(OUT + "/progress.txt", "w").write(f"{first} {nums[-1]}")
                await asyncio.sleep(0.15)
first, last = int(sys.argv[1]), int(sys.argv[2])
for attempt in range(200):
    try:
        asyncio.run(main(first, last)); break
    except Exception as e:
        print("retry", type(e).__name__, str(e)[:150], flush=True); import time; time.sleep(20)
print("done", open(OUT + "/progress.txt").read())

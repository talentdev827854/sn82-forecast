"""Collect validator weights + stake weights + incentive + owner UIDs per block -> table wsnap(block, data zlib-json).
Per subnet index we store, for every validator that set weights, (stake weight, share of its weight on owner UIDs)."""
import sys, asyncio, time, json, zlib, hashlib, sqlite3; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
from rpc import Rpc, prefix
P = lambda item: prefix("SubtensorModule", item)
b2c = lambda raw: hashlib.blake2b(raw, digest_size=16).digest() + raw
def clen(b):                                   # SCALE compact length -> (value, offset)
    m = b[0] & 3
    if m == 0: return b[0] >> 2, 1
    if m == 1: return int.from_bytes(b[:2], "little") >> 2, 2
    if m == 2: return int.from_bytes(b[:4], "little") >> 2, 4
    n = (b[0] >> 2) + 4; return int.from_bytes(b[1:1 + n], "little"), 1 + n
def vec_u16(h):
    if not h: return []
    b = bytes.fromhex(h[2:]); n, o = clen(b); return [int.from_bytes(b[o + 2 * i:o + 2 * i + 2], "little") for i in range(n)]
def vec_pairs(h):
    if not h: return []
    b = bytes.fromhex(h[2:]); n, o = clen(b)
    return [(int.from_bytes(b[o + 4 * i:o + 4 * i + 2], "little"), int.from_bytes(b[o + 4 * i + 2:o + 4 * i + 4], "little")) for i in range(n)]
def vec_acc(h):
    if not h: return []
    b = bytes.fromhex(h[2:]); n, o = clen(b); return [b[o + 32 * i:o + 32 * i + 32] for i in range(n)]
async def keys(rpc, pre, h):
    out, start = [], None
    while True:
        page = await rpc.call("state_getKeysPaged", ["0x" + pre.hex(), 1000, start, h]); out += page
        if len(page) < 1000: return out
        start = page[-1]
async def query(rpc, ks, h):
    out = {}
    for i in range(0, len(ks), 400):
        res = await rpc.call("state_queryStorageAt", [ks[i:i + 400], h])
        for k, v in res[0]["changes"]: out[k] = v
    return out
async def snapshot(rpc, block):
    h = await rpc.call("chain_getBlockHash", [block])
    wk = await keys(rpc, P("Weights"), h); ik = await keys(rpc, P("Incentive"), h); sk = await keys(rpc, P("StakeWeight"), h)
    vals = await query(rpc, wk + ik + sk, h)
    tail = lambda k, n: bytes.fromhex(k[2 + 64:2 + 64 + 2 * n])
    stake = {int.from_bytes(tail(k, 2), "little"): vec_u16(vals.get(k)) for k in sk}
    inc = {int.from_bytes(tail(k, 2), "little"): vec_u16(vals.get(k)) for k in ik}
    nets = sorted(stake)
    ok = ["0x" + (P("SubnetOwner") + n.to_bytes(2, "little")).hex() for n in nets]; hk = ["0x" + (P("SubnetOwnerHotkey") + n.to_bytes(2, "little")).hex() for n in nets]
    ov = await query(rpc, ok + hk, h)
    cold = {n: bytes.fromhex((ov.get(k) or "0x")[2:]) for n, k in zip(nets, ok)}; ohot = {n: bytes.fromhex((ov.get(k) or "0x")[2:]) for n, k in zip(nets, hk)}
    colds = sorted({c for c in cold.values() if len(c) == 32})
    hv = await query(rpc, ["0x" + (P("OwnedHotkeys") + b2c(c)).hex() for c in colds], h)
    owned = {c: vec_acc(hv.get("0x" + (P("OwnedHotkeys") + b2c(c)).hex())) for c in colds}
    uk = {}
    for n in nets:
        cands = set(owned.get(cold[n], [])) | ({ohot[n]} if len(ohot[n]) == 32 else set())
        for hot in cands: uk["0x" + (P("Uids") + n.to_bytes(2, "little") + b2c(hot)).hex()] = n
    uv = await query(rpc, list(uk), h) if uk else {}
    owner_uids = {n: [] for n in nets}
    for k, n in uk.items():
        v = uv.get(k)
        if v: owner_uids[n].append(int.from_bytes(bytes.fromhex(v[2:6]), "little"))
    out = {}
    for k in wk:
        t = tail(k, 4); idx = int.from_bytes(t[:2], "little"); uid = int.from_bytes(t[2:], "little"); n = idx % 4096
        pairs = vec_pairs(vals.get(k)); tot = sum(w for _, w in pairs)
        if tot == 0: continue
        ou = set(owner_uids.get(n, [])); sw = stake.get(n, []); iv = inc.get(idx, [])
        d = out.setdefault(str(idx), {"owner_uids": sorted(ou), "inc_owner": sum(iv[u] for u in ou if u < len(iv)), "inc_total": sum(iv), "v": []})
        d["v"].append([uid, sw[uid] if uid < len(sw) else 0, round(sum(w for u, w in pairs if u in ou) / tot, 5), len(pairs)])
    return h, out
async def main(lo, hi, step, first_step):
    con = sqlite3.connect("/home/user/Documents/sn82-forecast/data/chain.sqlite", timeout=60)
    con.execute("create table if not exists wsnap(block integer primary key, data blob)"); con.commit()
    have = {r[0] for r in con.execute("select block from wsnap")}
    allb = [b for b in range(hi, lo - 1, -step)]
    todo = [b for b in allb if (hi - b) % first_step == 0 and b not in have] + [b for b in allb if (hi - b) % first_step and b not in have]
    print("todo", len(todo), flush=True); rpc = Rpc(); t0 = time.time()
    for i, b in enumerate(todo):
        try:
            _, out = await snapshot(rpc, b)
        except Exception as e:
            print("fail", b, str(e)[:120], flush=True); await asyncio.sleep(20); continue
        con.execute("insert or replace into wsnap values(?,?)", (b, zlib.compress(json.dumps(out).encode()))); con.commit()
        if i % 10 == 0: print(i, b, len(out), round(time.time() - t0), flush=True)
    print("done", flush=True)
if __name__ == "__main__":
    lo, hi, step, fs = map(int, sys.argv[1:5]); asyncio.run(main(lo, hi, step, fs))

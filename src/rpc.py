"""Minimal JSON-RPC client for a Subtensor archive node (read-only)."""
import asyncio, json, hashlib, sys
sys.path.insert(0, "/home/user/Documents/NOAH")
from noah.reports.forecast_chain_reader import twox128, xxh64
import websockets

ARCHIVE = "wss://archive.chain.opentensor.ai:443"

def prefix(pallet, item):
    return twox128(pallet.encode()) + twox128(item.encode())

def suffix(hasher, netuid):
    raw = netuid.to_bytes(2, "little")
    if hasher == "identity":
        return raw
    if hasher == "twox64concat":
        return xxh64(raw, 0).to_bytes(8, "little") + raw
    if hasher == "blake2_128concat":
        return hashlib.blake2b(raw, digest_size=16).digest() + raw
    raise ValueError(hasher)

HASHER_BY_LEN = {2: "identity", 10: "twox64concat", 18: "blake2_128concat"}

class Rpc:
    def __init__(self, url=ARCHIVE):
        self.url, self.ws, self.n = url, None, 0
    async def connect(self):
        self.ws = await websockets.connect(self.url, max_size=2**26, ping_interval=20, open_timeout=30)
    async def call(self, method, params, retries=10):
        for attempt in range(retries):
            try:
                if self.ws is None:
                    await self.connect()
                self.n += 1
                await self.ws.send(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}))
                while True:
                    r = json.loads(await asyncio.wait_for(self.ws.recv(), 60))
                    if r.get("id") == self.n:
                        break
                if "error" in r:
                    err = r["error"]
                    if isinstance(err, dict) and err.get("code") == -32004 and attempt + 1 < retries:
                        data = err.get("data") or {}
                        if data.get("reason") == "budget_exhausted":
                            await asyncio.sleep(12 + 6 * attempt)      # node-wide historical budget: wait for refill
                        else:
                            await asyncio.sleep(data.get("retry_after_ms", 500) / 1000 * (attempt + 1) + 0.5)
                        continue
                    raise RuntimeError(f"{method}: {err}")
                return r["result"]
            except RuntimeError:
                raise
            except Exception:
                try:
                    if self.ws: await self.ws.close()
                except Exception: pass
                self.ws = None
                await asyncio.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"{method}: connection failed after retries")
    async def close(self):
        if self.ws: await self.ws.close()

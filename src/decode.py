"""Decode raw snapshots from chain.sqlite into Python numbers."""
import json, sqlite3
DB = "/home/user/Documents/sn82-forecast/data/chain.sqlite"

def _le(h):
    return int.from_bytes(bytes.fromhex(h[2:]), "little")
def _le_signed(h):
    b = bytes.fromhex(h[2:]); return int.from_bytes(b, "little", signed=True)

U64 = _le
def fx32(h):  return _le_signed(h) / 2**32          # I96F32 / U96F32
def fx64(h):  return _le(h) / 2**64                 # U64F64
def ema_flow(h):                                     # (u64 block, I64F64)
    b = bytes.fromhex(h[2:]); return int.from_bytes(b[:8], "little"), int.from_bytes(b[8:], "little", signed=True) / 2**64
def perquintill(h): return _le(h) / 1e18

MAP_DECODERS = {
    "SubnetTaoInEmission": U64, "SubnetExcessTao": U64, "SubnetAlphaInEmission": U64, "SubnetAlphaOutEmission": U64,
    "SubnetMovingPrice": fx32, "SubnetTAO": U64, "SubnetAlphaIn": U64, "SubnetAlphaOut": U64, "SubnetVolume": U64,
    "SubnetEmissionEnabled": lambda h: h == "0x01", "NetworksAdded": lambda h: h == "0x01", "MinerBurned": fx32,
    "SubnetTaoFlow": _le_signed, "SubnetEmaTaoFlow": lambda h: ema_flow(h)[1], "SubnetProtocolFlow": _le_signed,
    "SubnetEmaProtocolFlow": lambda h: ema_flow(h)[1], "FirstEmissionBlockNumber": U64, "NetworkRegisteredAt": U64,
    "SubnetMechanism": U64, "SwapBalancer": perquintill,
}
PLAIN_DECODERS = {
    "SubnetMovingAlpha": fx32, "EmissionBarQuantile": fx64, "EmissionBarRank": U64, "EmissionGateExponent": fx64,
    "EmissionGateBar": fx64, "BlockEmission": U64, "TotalIssuance": U64, "TotalStake": U64, "Now": U64,
    "FlowEmaSmoothingFactor": U64, "FlowNormExponent": fx64,
}

def connect():
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=60)

def blocks(con, lo=None, hi=None):
    q = "SELECT block, ts_ms, spec FROM snap WHERE 1=1"
    if lo is not None: q += f" AND block >= {int(lo)}"
    if hi is not None: q += f" AND block <= {int(hi)}"
    return con.execute(q + " ORDER BY block").fetchall()

def snapshot(con, block):
    """{item: {netuid: value}} for maps and {item: value} for plain values."""
    out = {}
    for item, vals in con.execute("SELECT item, vals FROM kv WHERE block = ?", (block,)):
        vals = json.loads(vals)
        if item in MAP_DECODERS:
            f = MAP_DECODERS[item]; out[item] = {int(k): f(v) for k, v in vals.items()}
        elif item in PLAIN_DECODERS:
            out[item] = PLAIN_DECODERS[item](vals["_"])
    if "SubnetTaoInEmission" in out and "SubnetTAO" not in out:     # light snapshot defaults
        out["light"] = True
        out.setdefault("SubnetMechanism", {n: 1 for n in out["SubnetTaoInEmission"]})
        out.setdefault("FirstEmissionBlockNumber", {n: 0 for n in out["SubnetTaoInEmission"]})
        out.setdefault("SubnetEmissionEnabled", {})
    return out

def spot_price(s, n):
    """Balancer spot price in TAO per alpha: (w_base / w_quote) * tao / alpha."""
    if "SubnetTAO" not in s:                      # light snapshot: moving price stands in for spot
        return s["SubnetMovingPrice"].get(n, 0.0)
    if s.get("SubnetMechanism", {}).get(n, 0) != 1:
        return 1.0
    a = s["SubnetAlphaIn"].get(n, 0); t = s["SubnetTAO"].get(n, 0)
    q = s.get("SwapBalancer", {}).get(n, 0.5)
    if a == 0 or q == 0: return 0.0
    return (1 - q) / q * t / a

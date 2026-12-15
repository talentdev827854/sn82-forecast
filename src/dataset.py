"""Build tidy panel tables (per block x subnet, and per block) from the raw snapshot DB."""
import sys
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import numpy as np, pandas as pd
import decode

DATA = "/home/user/Documents/sn82-forecast/data"

def build(step_mod=None):
    con = decode.connect()
    rows, glob = [], []
    for block, ts, spec in decode.blocks(con):
        if step_mod is not None and block % step_mod[0] != step_mod[1]:
            continue
        s = decode.snapshot(con, block)
        if "SubnetTaoInEmission" not in s or "NetworksAdded" not in s:
            continue
        glob.append(dict(block=block, ts_ms=ts, spec=spec, rank=s.get("EmissionBarRank", 0), bar=s.get("EmissionGateBar", 0.0),
                         quantile=s.get("EmissionBarQuantile", np.nan), exponent=s.get("EmissionGateExponent", 3.0),
                         moving_alpha=s.get("SubnetMovingAlpha", np.nan), block_emission=s.get("BlockEmission", 0)))
        for n, added in s["NetworksAdded"].items():
            if not added or n == 0:
                continue
            g = lambda item, d=0: s.get(item, {}).get(n, d)
            rows.append(dict(
                block=block, netuid=n, tao_in=g("SubnetTaoInEmission"), excess=g("SubnetExcessTao"),
                has_em=n in s["SubnetTaoInEmission"], mp=g("SubnetMovingPrice", 0.0), spot=decode.spot_price(s, n),
                burn=g("MinerBurned", 0.0), enabled=g("SubnetEmissionEnabled", True), mech=g("SubnetMechanism"),
                first_em=g("FirstEmissionBlockNumber", -1) if n in s.get("FirstEmissionBlockNumber", {}) else -1,
                reg_at=g("NetworkRegisteredAt", -1), tao=g("SubnetTAO"), alpha_in=g("SubnetAlphaIn"), alpha_out=g("SubnetAlphaOut"),
                vol=float(g("SubnetVolume")), flow_ema=g("SubnetEmaTaoFlow", 0.0), pflow_ema=g("SubnetEmaProtocolFlow", 0.0),
                quote_w=g("SwapBalancer", 0.5)))
    panel = pd.DataFrame(rows); panel["em"] = panel.tao_in + panel.excess
    g = pd.DataFrame(glob)
    panel.to_parquet(f"{DATA}/panel.parquet"); g.to_parquet(f"{DATA}/global.parquet")
    return panel, g

def load():
    return pd.read_parquet(f"{DATA}/panel.parquet"), pd.read_parquet(f"{DATA}/global.parquet")

if __name__ == "__main__":
    p, g = build()
    print("panel rows", len(p), "blocks", p.block.nunique(), p.block.min(), "..", p.block.max(), "subnets", p.netuid.nunique())
    print(g.groupby("spec").agg(first=("block", "min"), last=("block", "max"), n=("block", "size"), rank=("rank", "max")))

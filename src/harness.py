"""Mock forecast rounds scored with the validator's own code (NOAH repo functions).

A round at snapshot block S: origin = 20-sample emission share ending at S, truth = the same
ending at S + 50,400. History handed to a model is cut at S, so a model cannot see the future.
"""
import sys
sys.path.insert(0, "/home/user/Documents/NOAH")
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
from noah.reports.forecast_truth import truth_ppm, sample_block_numbers
from noah.reports.forecast_score import day_error, day_void_reason, group_of, SCORED_GROUPS
from noah.reports.forecast_baselines import roll_forward
from noah.reports.forecast_int_math import score_error, rhu
import decode

HORIZON = 50_400
DAY = 7_200
ANCHOR = 9_652_101            # real round 2026-12-05 snapshot block (00:10 UTC)
EXCLUDED = {0, 82}

class Chain:
    """All 360-grid snapshots in memory. `view(S)` returns a read-only accessor cut at S."""
    def __init__(self, offset=0, align=None, tol=40):
        """align=S: use the 360-grid through S. A grid block that is not stored is filled from the
        nearest stored block within `tol` blocks (the signed snapshot block drifts off the old grid);
        such blocks are listed in `aliased` and are never accepted as a round's origin or truth."""
        con = decode.connect()
        r = (align if align is not None else ANCHOR + offset) % 360
        src = {}
        for b, ts, spec in decode.blocks(con):
            d = (b - r) % 360
            if d == 0: g = b
            elif align is not None and d <= tol: g = b - d
            elif align is not None and d >= 360 - tol: g = b + 360 - d
            else: continue
            if g not in src or abs(b - g) < abs(src[g][0] - g): src[g] = (b, ts, spec)
        self.meta, self.snaps, self.aliased = {}, {}, set()
        for g, (b, ts, spec) in src.items():
            s = decode.snapshot(con, b)
            if "SubnetTaoInEmission" in s and "NetworksAdded" in s:
                self.snaps[g] = s; self.meta[g] = (ts, spec)
                if b != g: self.aliased.add(g)
        self.blocks = sorted(self.snaps)
    def exact(self, blocks):
        return all(b in self.snaps and b not in self.aliased for b in blocks)
    def has(self, blocks):
        return all(b in self.snaps for b in blocks)
    def view(self, cutoff):
        return View(self, cutoff)

class View:
    def __init__(self, chain, cutoff):
        self._c, self.cutoff = chain, cutoff
    def snap(self, block):
        if block > self.cutoff:
            raise RuntimeError(f"look-ahead: block {block} > cutoff {self.cutoff}")
        return self._c.snaps.get(block)
    def blocks(self, lo=None):
        return [b for b in self._c.blocks if b <= self.cutoff and (lo is None or b >= lo)]

def emission_sample(s):
    return {n: (v, s["SubnetExcessTao"].get(n, 0)) for n, v in s["SubnetTaoInEmission"].items()}

def eligible_at(s):
    return sorted(n for n, added in s["NetworksAdded"].items() if added and n not in EXCLUDED)

def share_ppm(chain_or_view, end_block, eligible):
    snap = chain_or_view.snap if isinstance(chain_or_view, View) else chain_or_view.snaps.get
    samples = []
    for b in sample_block_numbers(end_block):
        s = snap(b)
        if s is None:
            return None
        e = emission_sample(s)
        samples.append({n: e[n] for n in eligible if n in e})
    r = truth_ppm(samples)
    if r.status != "ok":
        return None
    return {n: r.ppm.get(n, 0) for n in eligible}

def roll_ppm(s, eligible):
    rank = s.get("EmissionBarRank", 0)
    if not rank:
        return None
    el = set(eligible)
    rows = {n: {"spot": int(decode.spot_price(s, n) * 1e9), "burn": int(round(s["MinerBurned"].get(n, 0.0) * 2**32)),
                "enabled": bool(s["SubnetEmissionEnabled"].get(n, True)), "eligible": n in el}
            for n, added in s["NetworksAdded"].items() if added and n != 0}
    r = roll_forward(rows, int(rank), 3)
    if not r.available or set(r.ppm) != el:
        return None
    return r.ppm

def make_round(chain, S):
    """Everything known at S plus the truth at S + HORIZON (None if not yet resolvable)."""
    if not chain.exact(sample_block_numbers(S)):
        return None
    s = chain.snaps[S]
    eligible = eligible_at(s)
    origin = share_ppm(chain, S, eligible)
    if origin is None or day_void_reason(origin):
        return None
    T = S + HORIZON
    truth = share_ppm(chain, T, eligible) if chain.exact(sample_block_numbers(T)) else None
    return {"S": S, "T": T, "eligible": eligible, "origin": origin, "truth": truth, "roll": roll_ppm(s, eligible),
            "groups": {n: group_of(p) for n, p in origin.items()}, "ts_ms": chain.meta[S][0], "spec": chain.meta[S][1]}

def daily_snapshots(chain):
    lo, hi = chain.blocks[0], chain.blocks[-1]
    k0 = -((ANCHOR - lo) // DAY)
    return [ANCHOR + k * DAY for k in range(k0, (hi - ANCHOR) // DAY + 1)]

def score(rnd, prediction):
    """Validator day score in micronats, plus the per-group means."""
    pred = {n: int(min(max(prediction.get(n, 0), 0), 1_000_000)) for n in rnd["eligible"]}
    total = day_error(rnd["origin"], pred, rnd["truth"])
    return total, group_means(rnd, pred)

def group_means(rnd, pred):
    sums = {g: 0 for g in SCORED_GROUPS}; counts = {g: 0 for g in SCORED_GROUPS}
    for n, g in rnd["groups"].items():
        if g in sums:
            sums[g] += score_error(pred[n], rnd["truth"][n]); counts[g] += 1
    return {g: sums[g] / counts[g] for g in SCORED_GROUPS}

def baselines(rnd):
    carry, cg = score(rnd, rnd["origin"])
    if rnd["roll"] is not None:
        roll, rg = score(rnd, rnd["roll"])
    else:
        roll, rg = None, None
    hurdle = carry if roll is None else min(carry, roll)
    return {"carry": carry, "roll": roll, "hurdle": hurdle, "carry_groups": cg, "roll_groups": rg}

if __name__ == "__main__":
    import datetime
    chain = Chain()
    print("snapshots on scoring grid:", len(chain.blocks), chain.blocks[0], "..", chain.blocks[-1])
    for S in daily_snapshots(chain):
        r = make_round(chain, S)
        if r is None:
            continue
        day = datetime.datetime.fromtimestamp(r["ts_ms"] / 1000, datetime.UTC).strftime("%m-%d %H:%M")
        sizes = {g: sum(1 for v in r["groups"].values() if v == g) for g in ("large", "mid", "near", "tail")}
        line = f"S={S} {day} spec {r['spec']} eligible {len(r['eligible'])} groups {sizes}"
        if r["truth"] is not None:
            b = baselines(r); line += f" carry {b['carry']} roll {b['roll']} hurdle {b['hurdle']}"
        print(line)

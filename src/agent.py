"""SN82 emission-forecast agent.

  agent.py forecast [--date YYYY-MM-DD]   build today's forecast -> out/predictions/<date>.json
  agent.py forecast --late                rebuild it from chain state 72 min before the commit window closes (overwrites the file)
  agent.py score                          score every logged forecast whose round has resolved
  agent.py topup [--days 9]               bring the local chain data up to the finalized head

The predictions file is what `noah-miner report forecast-input --predictions` takes:
a JSON object {netuid: ppm}. This program never signs or sends anything.
"""
import argparse, asyncio, datetime, json, os, sys, urllib.request
ROOT = "/home/user/Documents/sn82-forecast"
sys.path.insert(0, f"{ROOT}/src"); sys.path.insert(0, "/home/user/Documents/NOAH")
import numpy as np
import collect, harness, production, models2, models3
MIN_LATE_STEPS = 7  # below this the intraday start is not reliably better than the early forecast
LATE_STEPS = 19     # forecast from the state at snapshot + 19*360 blocks: 360 blocks (72 min) before the commit window closes
from noah.reports.forecast_round import validate_round, round_id
from noah.reports.forecast_truth import sample_block_numbers

ROUND_URL = "https://subnet82.com/miner-assignment/forecast/{date}.json"
PRED_DIR, SHADOW_DIR, STATE = f"{ROOT}/out/predictions", f"{ROOT}/out/shadow", f"{ROOT}/out/regime.json"

def log(*a):
    print(datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)

def fetch_round(date):
    with urllib.request.urlopen(urllib.request.Request(ROUND_URL.format(date=date), headers={"User-Agent": "forecast-agent"}), timeout=30) as r:
        signed = json.loads(r.read(200_000))
    doc = signed["round"]
    validate_round(doc)
    if signed.get("round_id") != round_id(doc).hex() or doc["round_date"] != date or doc["mining_netuid"] != 82:
        raise RuntimeError("round document does not match its id, date or subnet")
    return signed

def regime(s):
    return {"spec": None, "rank": s.get("EmissionBarRank", 0), "exponent": s.get("EmissionGateExponent", 3.0),
            "moving_alpha": round(s.get("SubnetMovingAlpha", 0.0), 9), "quantile": s.get("EmissionBarQuantile", 0.75)}

def rule_holds(snap, tol=5e-3):
    """True when the emission rule the simulator uses reproduces the on-chain shares of this snapshot.
    A runtime upgrade alone is not a rule change (specs 499, 501 and 502 kept the rule: errors stayed ~2e-4)."""
    import verify_rule
    try:
        m = verify_rule.model_shares(snap); r = verify_rule.real_shares(snap)
        return max((abs(m.get(k, 0) / r[k] - 1) for k in r if r[k] > 1e-4), default=1.0) < tol
    except Exception:
        return False

def check_regime(chain, S):
    now = regime(chain.snaps[S]); now["spec"] = chain.meta[S][1]
    changed = []
    if os.path.exists(STATE):
        old = json.load(open(STATE))
        changed = [f"{k}: {old.get(k)} -> {v}" for k, v in now.items() if old.get(k) != v]
        if changed and all(c.startswith("spec:") for c in changed) and rule_holds(chain.snaps[S]):
            log("runtime upgrade", changed[0], "- emission rule verified unchanged on the snapshot, model kept")
            changed = []
    json.dump(now, open(STATE, "w"))
    return changed

def check_same(chain, a, b):
    if regime(chain.snaps[a]) != regime(chain.snaps[b]): return False
    return chain.meta[a][1] == chain.meta[b][1] or (rule_holds(chain.snaps[a]) and rule_holds(chain.snaps[b]))

def forecast(date, late=False):
    os.makedirs(PRED_DIR, exist_ok=True); os.makedirs(SHADOW_DIR, exist_ok=True)
    signed = fetch_round(date); doc = signed["round"]; S = doc["block_number"]
    S2 = S + LATE_STEPS * 360
    if late:
        head = asyncio.run(collect.finalized_head())
        if head >= S + harness.DAY - 60:
            raise RuntimeError("commit window is closed or about to close; keeping the earlier forecast")
        asyncio.run(collect.ensure_blocks([b for b in range(S2, S, -360) if b <= head]))
    import sqlite3
    have = sorted(b for (b,) in sqlite3.connect(f"file:{collect.DB}?mode=ro", uri=True).execute("select block from snap"))
    import bisect
    def near(b, tol=40):
        i = bisect.bisect_left(have, b - tol); return i < len(have) and have[i] <= b + tol
    # exact origin window; look-backs (drift 13d, burn lows 7d more) only where no stored block is within 40 blocks
    need = list(sample_block_numbers(S)) + [b for k in range(1, 21) for b in sample_block_numbers(S - k * harness.DAY) if not near(b)]
    stats, missing = asyncio.run(collect.ensure_blocks(sorted(set(need), reverse=True)))
    log(f"round {date}: snapshot block {S}, fetched {stats['done']}/{missing} missing snapshots, failed {stats['failed']}")
    chain = harness.Chain(align=S)
    h = sqlite3.connect(f"file:{collect.DB}?mode=ro", uri=True).execute("select hash from snap where block=?", (S,)).fetchone()
    if h is None or h[0][2:] != doc["block_hash"]:
        raise RuntimeError("snapshot block hash differs from the signed round (or the block is missing)")
    rnd = harness.make_round(chain, S)
    if rnd is None:
        raise RuntimeError("origin shares could not be computed (missing samples or void day)")
    if rnd["eligible"] != doc["eligible_netuids"]:
        raise RuntimeError("eligible subnet list differs from the signed round")
    changed = check_regime(chain, S)
    if changed:
        log("REGIME CHANGE detected:", "; ".join(changed), "-> learned corrections are disabled for this round")
    view = chain.view(S)
    shadow, chosen, used = {}, None, None
    cands = production.candidates(regime_changed=bool(changed))
    # Late forecast: start from the newest stored state of today's grid, S + k*360 (k = 19 is the last one before
    # the window closes). Untuned rounds: k=19 +0.073, 16 +0.069, 13 +0.066, 10 +0.062, 7 +0.058, early +0.048.
    k_used = None
    if late and not changed:
        ks = [k for k in range(LATE_STEPS, MIN_LATE_STEPS - 1, -1) if (S + k * 360) in chain.snaps and (S + k * 360) not in chain.aliased]
        k = ks[0] if ks else None
        if k is None:
            log(f"no intraday state stored yet for steps {MIN_LATE_STEPS}..{LATE_STEPS} -> late model not used")
        elif not check_same(chain, S, S + k * 360):
            log("chain rules changed inside the commit window -> late model not used")
        else:
            guard = production.best()
            try:
                guard(view, rnd); trusted = guard.last.get("primary_kept", True)
            except Exception:
                trusted = True
            if trusted:
                k_used = k
                # 2026-12-14: median over 300 price paths for subnets younger than 30 days (393 rounds: +0.0036, 70% of rounds better)
                cands = [(f"late{k}_tail_mc", models3.make_late_tail(chain, k, roll_w=0.1, age_drift=0.0, full_burn=1.0, young_sd=0.5, young_age=30.0, paths=300)),
                         (f"late{k}_tail", models3.make_late_tail(chain, k, roll_w=0.1, age_drift=0.0, full_burn=1.0)),
                         (f"late{k}_low7_roll", models2.make_late(chain, k, roll_w=0.1))] + cands
            else:
                log("guard does not trust the low-burn setting -> late model not used")
    for name, model in cands:
        try:
            p = model(view, rnd)
            if p is None or set(p) != set(rnd["eligible"]) or not all(type(v) is int and 0 <= v <= 1_000_000 for v in p.values()):
                raise RuntimeError("invalid prediction")
            shadow[name] = p
            if chosen is None:
                chosen, used = p, name
        except Exception as error:
            log(f"model {name} failed: {error!r}")
    if chosen is None:
        chosen, used = dict(rnd["origin"]), "carry-emergency"
    out = f"{PRED_DIR}/{date}.json"
    with open(out + ".tmp", "w") as fh:
        json.dump({str(n): chosen[n] for n in rnd["eligible"]}, fh, indent=1)
    os.replace(out + ".tmp", out)
    json.dump({"date": date, "S": S, "round_id": signed["round_id"], "used": used, "regime_changed": changed,
               "origin": {str(k): v for k, v in rnd["origin"].items()},
               "roll": None if rnd["roll"] is None else {str(k): v for k, v in rnd["roll"].items()},
               "models": {m: {str(k): v for k, v in p.items()} for m, p in shadow.items()}},
              open(f"{SHADOW_DIR}/{date}{'.late' if late else ''}.json", "w"))
    if late and k_used == LATE_STEPS and used.startswith(f"late{LATE_STEPS}_"):
        open(f"{PRED_DIR}/{date}.late", "w").write(str(S2))      # final: the loop stops refining and commits
    log(f"wrote {out} using model '{used}' ({len(chosen)} subnets); shadow log has {len(shadow)} models")
    return out

def score():
    chains = {}; head = asyncio.run(collect.finalized_head())
    for f in sorted(os.listdir(SHADOW_DIR)) if os.path.isdir(SHADOW_DIR) else []:
        j = json.load(open(f"{SHADOW_DIR}/{f}")); S = j["S"]; T = S + harness.HORIZON
        if head < T:
            print(f"{j['date']}: not resolved yet (target block {T})"); continue
        if S % 360 not in chains:
            asyncio.run(collect.ensure_blocks(list(sample_block_numbers(T)))); chains[S % 360] = harness.Chain(align=S)
        chain = chains[S % 360]
        if not chain.exact(sample_block_numbers(T)):
            asyncio.run(collect.ensure_blocks(list(sample_block_numbers(T)))); chain = chains[S % 360] = harness.Chain(align=S)
        rnd = harness.make_round(chain, S)
        if rnd is None or rnd["truth"] is None:
            print(f"{j['date']}: not resolved yet (target block {T})"); continue
        b = harness.baselines(rnd)
        line = f"{j['date']}: hurdle {b['hurdle']} (carry {b['carry']}, roll {b['roll']})"
        for m, p in j["models"].items():
            e, _ = harness.score(rnd, {int(k): v for k, v in p.items()})
            line += f" | {m}{'*' if m == j['used'] else ''} {e} (edge {b['hurdle'] - e:+d})"
        print(line)

def live():
    """Run every loop pass: capture today's round grid (S + k*360) from the live endpoint as blocks appear,
    so the late forecast does not depend on the archive node being up to date."""
    date = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    try: S = fetch_round(date)["round"]["block_number"]
    except Exception: return
    arch, head = asyncio.run(collect.heads())
    if head is None: return
    want = [b for b in range(S, min(head, S + harness.DAY) + 1, 360) if head - b <= collect.LIVE_WINDOW or (arch is not None and b <= arch)]
    stats, missing = asyncio.run(collect.ensure_blocks(want))
    if missing or (arch is not None and head - arch > 300):
        log(f"live: head {head}, archive {'down' if arch is None else 'behind by ' + str(head - arch)}, fetched {stats['done']}/{missing}, failed {stats['failed']}")

def topup(days):
    head = asyncio.run(collect.finalized_head())
    last = head - (head - harness.ANCHOR) % 360
    blocks = list(range(last, last - days * harness.DAY, -360))
    stats, missing = asyncio.run(collect.ensure_blocks(blocks))
    log(f"topup: head {head}, fetched {stats['done']}/{missing}, failed {stats['failed']}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast"); f.add_argument("--date", default=datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")); f.add_argument("--late", action="store_true")
    sub.add_parser("score"); sub.add_parser("live"); t = sub.add_parser("topup"); t.add_argument("--days", type=int, default=9)
    a = ap.parse_args()
    if a.cmd == "forecast": forecast(a.date, a.late)
    elif a.cmd == "score": score()
    elif a.cmd == "live": live()
    else: topup(a.days)

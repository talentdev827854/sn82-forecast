"""Forecast leaderboard for every SN82 miner, from public chain data (read-only).
1) scan new blocks for commitments (src/scan_commits.py), 2) match each forecast reveal to its commit,
3) score it with the validator's functions against the truth in the local chain data.
Forecasts are hidden until their reveal (7 days after the round), so the first scores appear from 2026-12-12."""
import sys, os, json, hashlib, struct, subprocess, asyncio, datetime, collections
sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import harness, agent, collect
ROOT = "/home/user/Documents/sn82-forecast"; SCAN = ROOT + "/out/scan"; FIRST = 9652101; MINE = "bac861f5c2aab55b1be260bd636b2ca07a5a742496ecfb324bc1f14b094b0a2c"
HDR = struct.Struct("<11sHH32s")
def main(scan=True):
    if scan:
        head = asyncio.run(collect.finalized_head())
        subprocess.run([sys.executable, ROOT + "/src/scan_commits.py", str(FIRST), str(head - 5)], check=False, stdout=subprocess.DEVNULL)
    R = [json.loads(l) for l in open(SCAN + "/commits.jsonl")]
    commits = collections.defaultdict(dict)                       # round -> signer -> earliest commit
    for r in sorted((r for r in R if r["kind"] == "fct_commit"), key=lambda r: r["block"]):
        commits[r["round"]].setdefault(r["signer"], r)
    reveals = [r for r in R if r["kind"] == "fct_reveal"]
    chains = {}; head = asyncio.run(collect.finalized_head()); today = datetime.datetime.now(datetime.UTC).date(); d = datetime.date(2026, 12, 5); table = collections.defaultdict(dict); info = {}
    os.makedirs(SCAN + "/rounds", exist_ok=True)
    while d <= today:
        date = d.isoformat(); path = f"{SCAN}/rounds/{date}.json"; d += datetime.timedelta(days=1)
        try:
            if not os.path.exists(path): json.dump(agent.fetch_round(date), open(path, "w"))
            signed = json.load(open(path))
        except Exception as e:
            print(f"{date}: round document unavailable ({type(e).__name__})"); continue
        rid = signed["round_id"]; doc = signed.get("round", signed); S = doc["block_number"]; el = doc["eligible_netuids"]
        cs = commits.get(rid, {}); info[date] = dict(commits=len(cs), mine=MINE in cs)
        if head < S + 50400:
            info[date]["state"] = "not resolved yet"; continue
        asyncio.run(collect.ensure_blocks(list(harness.sample_block_numbers(S)) + list(harness.sample_block_numbers(S + 50400))))
        if S % 360 not in chains or not chains[S % 360].exact(harness.sample_block_numbers(S + 50400)): chains[S % 360] = harness.Chain(align=S)
        chain = chains[S % 360]; rnd = harness.make_round(chain, S)
        if rnd is None or rnd["truth"] is None or rnd["eligible"] != el:
            info[date]["state"] = "not resolved yet" if rnd is None or rnd["truth"] is None else "eligible list differs from local data"; continue
        b = harness.baselines(rnd); info[date].update(state="resolved", hurdle=b["hurdle"])
        # what my own models would have scored on this round, committed or not (same data cut-offs as live)
        import production, models3
        for label, make in (("early", lambda: production.best()), ("late19", lambda: models3.make_late_tail(chain, 19, roll_w=0.1, age_drift=0.0, full_burn=1.0))):
            try: info[date][label] = (b["hurdle"] - harness.score(rnd, make()(chain.view(S), rnd))[0]) / 1e6
            except Exception as e: info[date][label] = None
        header = HDR.pack(b"noah-fct-c1", 82, 0, bytes.fromhex(rid))
        for signer, c in cs.items():
            hit = None
            for r in reveals:
                if r["signer"] != signer or not (S + 50400 <= r["block"] < S + 57600): continue
                raw = bytes.fromhex(r["payload"]); n = int.from_bytes(raw[12:14], "little") if len(raw) >= 30 else -1; raw = raw[:30 + 3 * n]
                if n == len(el) and hashlib.sha256(header + raw).hexdigest() == c["hash"]:
                    hit = {el[i]: int.from_bytes(raw[30 + 3 * i:33 + 3 * i], "little") for i in range(n)}; break
            table[signer][date] = (b["hurdle"] - harness.score(rnd, hit)[0]) / 1e6 if hit else None
    print(f"== forecast leaderboard {datetime.datetime.now(datetime.UTC):%Y-%m-%d %H:%M} UTC  (edge = hurdle error - own error, nats; None = committed, no valid reveal)")
    for date, i in info.items(): print(f"  round {date}: {i['commits']} miners committed, mine {'yes' if i['mine'] else 'NO'}, {i['state']}" + (f", hurdle {i['hurdle'] / 1e6:.4f}" if "hurdle" in i else "") + "".join(f", my {m} model {i[m]:+.4f}" for m in ("early", "late19") if i.get(m) is not None))
    rows = []
    for signer, ds in table.items():
        v = [x for x in ds.values() if x is not None]
        rows.append((sum(v) / len(v) if v else float("-inf"), signer, ds))
    for mean, signer, ds in sorted(rows, reverse=True):
        print(f"  {signer[:10]}{' (mine)' if signer == MINE else '':7s} rounds {len(ds)} mean edge {mean:+.4f}  " + " ".join(f"{k[5:]}:{'none' if x is None else format(x, '+.3f')}" for k, x in sorted(ds.items())))
    if not rows: print("  no resolved rounds with reveals yet")
if __name__ == "__main__":
    main(scan="--no-scan" not in sys.argv)

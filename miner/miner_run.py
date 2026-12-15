"""Commit / reveal SN82 forecasts with the subnet's own forecast lane (run with NOAH/.venv-reports python).

  miner_run.py commit --date YYYY-MM-DD [--force-early]   build the day's signed-round input from out/predictions and commit it
  miner_run.py reveal                                      reveal any round whose window is open (never commits)
  miner_run.py status

The round document is downloaded from the assignment host and its signature verified against the configured
signer key. Origin shares come from the local agent (same integer truth function, snapshot hash checked).
Journals live under miner/state/forecast-journals: never delete them (the salt is needed for the reveal).
"""
import argparse, dataclasses, datetime, json, os, re, sys, time, traceback
from pathlib import Path
ROOT = Path("/home/user/Documents/sn82-forecast"); M = ROOT / "miner"
from noah.deposits.assistant.config import load_config
from noah.reports import forecast_miner as FM
from noah.reports.common import immutable_json, read_json
from noah.reports.forecast_example import example_input
from noah.reports.forecast_round_doc import verify_publication
from noah.reports.forecast_state import MAX_DOCUMENT_BYTES, canonical
from noah.reports.adjudication_contract import _strict_json

INPUTS = M / "state" / "forecast-inputs"; DONE = M / "state" / "done"
LATE_BLOCKS, FALLBACK_BLOCKS = 6840, 7020
ALT_ENDPOINT = "wss://entrypoint-finney.opentensor.ai:443"     # used on every second attempt when the configured endpoint fails
ALERTS = ROOT / "out" / "ALERT.log"

def alert(*a):
    line = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S") + " " + " ".join(str(x) for x in a)
    print("ALERT", line, flush=True)
    with open(ALERTS, "a") as f: f.write(line + "\n")

def with_endpoints(config, fn, tries=8, wait=45):
    """fn(config) on ALT_ENDPOINT first (its head is current; the archive node can lag by hours, which would
    misjudge the commit window), alternating with the configured endpoint after a failure."""
    alt = dataclasses.replace(config, endpoint=ALT_ENDPOINT)
    for i in range(tries):
        c = alt if i % 2 == 0 else config
        try: return fn(c)
        except Exception as e:
            log(f"attempt {i + 1} on {c.endpoint.split('//')[-1]} failed: {type(e).__name__}: {str(e)[:200]}")
            if i + 1 == tries: raise
            time.sleep(wait)

def log(*a):
    print(datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)

def head_number(config):
    from noah.reports.backing.chain_session import SubstrateChain
    chain = SubstrateChain(config.endpoint)
    try: return FM._finalized_number(chain)
    finally: chain.substrate.close()

def retry(fn, tries=8, wait=45):
    for i in range(tries):
        try: return fn()
        except Exception as e:
            log(f"attempt {i + 1} failed: {type(e).__name__}: {str(e)[:200]}")
            if i + 1 == tries: raise
            time.sleep(wait)

def build_input(config, date, force_early):
    out = INPUTS / f"{date}.json"
    if out.exists(): return out, "existing"
    raw = FM._download_forecast(FM.forecast_document_url(config.assignments_url, date), MAX_DOCUMENT_BYTES)
    signed = _strict_json(raw, MAX_DOCUMENT_BYTES, "forecast publication")
    if raw != canonical(signed): raise RuntimeError("forecast document is not canonical")
    doc = verify_publication(signed, trusted_public_key=config.assignment_signer_public_key)
    FM._bind(config, doc)
    if doc["round_date"] != date: raise RuntimeError("signed forecast is for a different date")
    S = doc["block_number"]
    late = (ROOT / "out" / "predictions" / f"{date}.late").exists()
    head = with_endpoints(config, head_number)
    if not late and not force_early and head < S + FALLBACK_BLOCKS:
        return None, f"waiting for the late forecast (head {head}, late state at {S + LATE_BLOCKS}, fallback at {S + FALLBACK_BLOCKS})"
    note = "late forecast" if late else "best available forecast (final late state not reached)"
    try:
        shadow = json.load(open(ROOT / "out" / "shadow" / f"{date}.json"))
        if shadow["S"] != S or shadow["round_id"] != signed["round_id"]:
            raise RuntimeError("local forecast was built for a different round")
        pred = {int(k): int(v) for k, v in json.load(open(ROOT / "out" / "predictions" / f"{date}.json")).items()}
        origin = {int(k): int(v) for k, v in shadow["origin"].items()}
        if set(pred) != set(doc["eligible_netuids"]) or set(origin) != set(doc["eligible_netuids"]):
            raise RuntimeError("prediction does not cover the eligible list")
        result = example_input(doc, origin)
        result["prediction_ppm"] = {str(n): pred[n] for n in doc["eligible_netuids"]}
        FM.load_forecast_input(result)
    except Exception as e:
        # Last resort, only once the late slot has passed: a missed round costs seven days of forecast bonus,
        # a stale forecast costs nothing. Reuse the most recent earlier prediction for the eligible list.
        if head < S + FALLBACK_BLOCKS and not force_early:
            raise
        prev = sorted(f for f in (ROOT / "out" / "predictions").glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", f.name) and f.stem < date)
        if not prev: raise
        old = {int(k): int(v) for k, v in json.load(open(prev[-1])).items()}
        pred = {n: min(max(old.get(n, 0), 0), 1_000_000) for n in doc["eligible_netuids"]}
        result = example_input(doc, pred)
        note = f"EMERGENCY forecast copied from {prev[-1].stem}"
        alert(f"round {date}: no usable forecast ({type(e).__name__}: {str(e)[:150]}); committing {note}")
    FM.load_forecast_input(result)
    INPUTS.mkdir(parents=True, exist_ok=True, mode=0o700)
    immutable_json(out, result)
    return out, note

def advance(config, path):
    return FM.advance_forecast(config, str(path), authorized=True, allow_mainnet=True)

def commit(date, force_early):
    config = load_config(str(M / "noah-deposit.ini"))
    path, note = build_input(config, date, force_early)
    if path is None:
        log(note); return 2
    log(f"input {path.name}: {note}")
    result = with_endpoints(config, lambda c: advance(c, path))
    log(json.dumps({k: result.get(k) for k in ("action", "sent", "phase", "commit", "reveal", "reason", "round_id", "steps", "missed_reveals", "locator")}, default=str))
    if result.get("commit") == "finalized":
        DONE.mkdir(parents=True, exist_ok=True); (DONE / f"{date}.commit").write_text(note)
        return 0
    return 1

def due_reveals(config, today):
    """Committed rounds whose reveal day is today (round date + 7) or that still lack a reveal from yesterday's window."""
    out = []
    for d in FM._round_dirs(FM.forecast_journal_root(config)):
        doc = read_json(d / "round.json"); age = (today - datetime.date.fromisoformat(doc["round_date"])).days
        if age in (7, 8) and FM._phase_state(d, "commit") == "finalized" and FM._phase_state(d, "reveal") != "finalized":
            out.append((d, doc))
    return out

def reveal():
    """Exit 0: nothing (more) to reveal today. Exit 3: a reveal is still owed, call again."""
    config = load_config(str(M / "noah-deposit.ini")); today = datetime.datetime.now(datetime.UTC).date()
    files = sorted(INPUTS.glob("*.json")) if INPUTS.exists() else []
    committed = [f for f in files if (DONE / f"{f.stem}.commit").exists()]
    if not committed:
        log("nothing committed yet"); return 0
    if not due_reveals(config, today):
        log("no reveal due today"); return 0
    result = with_endpoints(config, lambda c: advance(c, committed[-1]))      # its commit is final, so this can only reconcile or reveal
    log(json.dumps({k: result.get(k) for k in ("action", "sent", "phase", "commit", "reveal", "reason", "steps", "missed_reveals")}, default=str))
    left = due_reveals(config, today)
    if not left: return 0
    head = with_endpoints(config, head_number)
    still = [doc["round_date"] for d, doc in left if head < doc["reveal_close_block"]]
    for d, doc in left:
        if head >= doc["reveal_close_block"] and not (DONE / f"{doc['round_date']}.missed").exists():
            alert(f"round {doc['round_date']}: reveal window closed without a finalized reveal"); (DONE / f"{doc['round_date']}.missed").write_text("")
    if still: log(f"reveal still owed for {still}; will retry")
    return 3 if still else 0

def status():
    config = load_config(str(M / "noah-deposit.ini")); root = FM.forecast_journal_root(config)
    for d in sorted(root.glob("*/*/*/*")):
        if (d / "round.json").is_file():
            doc = read_json(d / "round.json"); print(doc["round_date"], {p: (read_json(d / f"{p}.journal").get("state") if (d / f"{p}.journal").is_file() else "not_submitted") for p in ("commit", "reveal")})

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("commit"); c.add_argument("--date", required=True); c.add_argument("--force-early", action="store_true")
    sub.add_parser("reveal"); sub.add_parser("status")
    a = ap.parse_args()
    try:
        sys.exit(commit(a.date, a.force_early) if a.cmd == "commit" else reveal() if a.cmd == "reveal" else status() or 0)
    except Exception:
        log("ERROR", traceback.format_exc(limit=4)); sys.exit(1)

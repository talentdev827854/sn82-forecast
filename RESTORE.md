# SN82 (NOAH) miner: restore, strategy and operation guide

This repository holds a complete SN82 forecast miner as it ran on the old GPU machine up to 2026-12-15:
the forecast agent, the commit/reveal and backing-report automation, all research scripts and results,
the cached chain data, and the miner state (commit journals and salts).

**This repository is public. No seed phrases, keyfiles or passwords are in it, and none may ever be added:**
anyone who reads a seed phrase here can empty the wallet. Step 4.3 explains how to move the hotkey to the
new machine directly.

| | |
|---|---|
| Subnet | 82 (NOAH), Finney mainnet |
| NOAH software | `https://github.com/Vora-Inc/NOAH`, pinned at commit `2857483` |
| Live forecast model | `late19_tail_mc` (deployed 2026-12-14, first live commit round 2026-12-14) |

## 0. Keys used in SN82 (addresses only)

Checked on chain 2026-12-15. Both keys live in the local wallet `sn22` (`~/.bittensor/wallets/sn22`).

| Role | Wallet / name | Address (public) | SN82 | Secret (never in this repo) | Needed on the miner machine? |
|---|---|---|---|---|---|
| **Coldkey** (owner: funds, stake, registration) | `sn22` | `5CAXJT4tK7rWBknt4QEddsduYqEABQZZxu2uDPJhEQsefzKx` | owns UID 69 | its 24-word phrase, kept by you offline | **No.** Only `coldkeypub.txt` (the public address file) |
| **Hotkey** (miner: signs commits, reveals, reports) | `sn22` / `sn82` | `5GHcHm8j9vrffx3EM1e1GzgDuiGVSNZUsZYjyS9oorBVtrVj` | **UID 69** | keyfile `~/.bittensor/wallets/sn22/hotkeys/sn82` (holds its phrase) | **Yes** |

Other keys, **not used in SN82**:
- Hotkeys `sn22/miner1` (`5FKpQxhHLRNN7QKiFggoTqsYnCWMwAuVLDN24tkUc5mMPExV`) and `sn22/miner2`
  (`5FviVWqJPtCEkaWtvMqUkVdu8G9LhiptZesWMhHUuSv4Zsw7`) are owned by the same coldkey but are not registered on SN82 (or SN22).
- Addresses in `miner/noah-deposit.ini` that are **not yours**: `ark_coldkey` `5EL1nNebm9e3iKBz3G8vELKYqYVWN4iyda8a79esydKBsba3`
  (subnet deposit destination) and `designated_validator_hotkey` `5DLQGc9DoabXWGp4s4vktHyGEA3itg8twResPfDZ4qw8RZJV`.
  `5Hn6PHyjx2rLY3EXCP1xK7XHUquRo17fyuyM1HuZrAWb8y3G` (SN82 UID 0, owned by `5GGrRdUa…`) is where a delegation sat until it was
  unstaked on 2026-12-14. No SN82 alpha is staked from your coldkey now.

---

## 1. How the subnet pays, and what the miner does

The miner does two jobs every day, using only the **hotkey**:

1. **Daily forecast round.** The subnet publishes a signed round at
   `https://subnet82.com/miner-assignment/forecast/YYYY-MM-DD.json`. Snapshot block S is at about 00:10 UTC.
   Each miner forecasts every subnet's emission share (ppm) at T = S + 50,400 blocks (7 days later).
   - Commit window: [S, S+7200) blocks, about 00:10 to 00:10 UTC the next day. Only a hash goes on chain.
   - Reveal window: [T, T+7200), 7 days later. The forecast and salt are revealed; the salt sits in
     `miner/state/forecast-journals`. **If that folder is lost, the reveal is impossible.**
   - Error per subnet: `|ln((p+100)/(t+100))|`, p = forecast ppm, t = true ppm.
     Day score = mean of three group means: large (≥10,000 ppm), mid (1,000-10,000), near (100-1,000); the tail is unscored.
   - Edge = hurdle - own error; hurdle = min(error of the "carry" and "roll" baselines).
   - Points = `floor(100000 * edge_7d / max(best_edge_7d, 50000))`. These need valid reveals on the **7 most recent resolved rounds**.
     Miss one reveal and the forecast bonus is halved. Miss a second one and it is zero ("debt rule").
     UID 69's first complete window is rounds Dec 11-17, which resolve by Dec 24, so forecast points can start about Dec 25.
   - Reward mode `bonus-110-split-v1`: report bonus 10 × maturity plus forecast up to 100 points (not scaled by maturity),
     if the operator selects that mode. Whether it is live is not visible on chain.
2. **Weekly backing reports.** A signed weekly file assigns three report targets. Snapshot 00:10 UTC, commit 00:16-02:16,
   reveal 02:16-04:16, six transactions a day, run by `noah-miner report assignments`. State in `miner/state/reports`
   (salts, never delete).

Ordinary score (V2.2): (20 base + contribution 0-40 + consistency 0-40) × maturity, where
maturity = 0.01 + 0.99 × (min(days-1, 89)/89)². Contribution and consistency only rise with deposits from the coldkey.
Commits, reveals and reports cost no fee.

## 2. Forecast strategy (the research, in short)

The full research log is in `README.md` (Rounds 1-8). Key results:

**Simulator, not statistics.** `src/sim.py` reproduces the chain's emission rule (checked against real blocks):
a subnet's share ∝ moving price × (1 - burn), passed through the gate `w / (1 + (θ/w)^3)` with θ = the rank-48 weight,
plus the moving-price recursion. The forecast runs this simulator forward 7 days from the current chain state.

**Burn = min(latest, own 7-day low).** Future burn is the largest unknown (knowing it exactly would be worth about +0.13 edge;
knowing future prices about +0.03). Owners who raise burn tend to cut it again, so each subnet's burn is set to the lower of its
current value and its 7-day low. The result is blended 90/10 in log space with the roll baseline.

**Late commit (largest single gain).** The hurdle is fixed at the snapshot, but the commit is allowed until S+7200.
`agent.py forecast --late` rebuilds the forecast from chain state at S+6840 (about 22:48 UTC) and the miner commits it at about 23:00.
On 200 backtest rounds this went from +0.066 to +0.087 and won every round.

**100%-burn subnets** (always unscored) get their expected weight from the walk-forward switch-off rate (about 12%/week),
which dilutes the scored subnets correctly (+0.0016, better in 85% of rounds).

**Young-subnet path median (`_mc`, live since 2026-12-14).** Subnets younger than 30 days get random 7-day log price
moves (sd 0.5) on 300 simulated paths; forecast = median per subnet; the seed is fixed per round, so reruns give the same result.
Reason: on Dec 7, three young subnets dipped 20% exactly at the late snapshot and recovered. Small subnets' shares depend on
which young subnets cross the gate, so a forecast from a single price point is fragile. 393 rounds: +0.0036
(0.0961 → 0.0995 and 0.0883 → 0.0930 on the two block grids), better in 70% of rounds, day-bootstrap P(no gain) = 0.03.

**Fallbacks.** `src/agent.py` tries candidates in order: `late19_tail_mc` → `late19_tail` → `late19_low7_roll` →
the early (00:20 UTC) forecast → yesterday's forecast (logged as EMERGENCY). A guard drops the low-burn model when it is >5%
worse than the plain-burn setting on recent outcomes. `agent.rule_holds()` verifies the emission rule on every snapshot,
so a runtime upgrade that changes the rule makes the agent fall back to a rule-independent model.

**Live results.** First scored round (Dec 7, early model): **+0.149, best of 15 committers** (next +0.043; most competitors
are below the hurdle). Backtest of the live model: +0.0996 / +0.0926 mean edge on 393 rounds.

**Tested and rejected** (all on resolved real rounds): price momentum and pool-size tilts, young-subnet price decay,
early/late blends, hedging young subnets toward carry, price averaging, empirical move distributions, noise on old
subnets, quantile shifts, burn-scenario Monte Carlo, LightGBM residual model, validator weights as burn lead signal,
constant group haircuts, committing even later. The 2026-12-14 staged search found nothing better than the live model.

Remaining error (row analysis): burn changes 29%, price moves >15% 23%, young subnets 8%, quiet rows 41%.

### 2.1 Exact specification of the live model

The code is the specification: `src/agent.py` `forecast()` (around lines 66-145) and `src/models3.py` `make_late_tail()`.
Running the same code on the same chain data gives exactly the same forecast (see 2.2).

1. **Round.** Download and verify the signed round for the date; S = its `block_number`; T = S + 50,400; `eligible` = the scored set.
2. **Late state.** k = the largest step in 19..7 (`LATE_STEPS`..`MIN_LATE_STEPS`) with stored chain state at S + 360·k (19 → S+6840, ~72 min before
   the window closes). The late model is used only if the chain rules did not change between S and S+360k (`check_same`)
   and the guard (`production.best()`) still trusts the low-burn setting.
3. **Candidates, in order** (the first valid one is committed; all are logged in `out/shadow/<date>.late.json`):
   `late{k}_tail_mc` = `make_late_tail(chain, k, roll_w=0.1, age_drift=0.0, full_burn=1.0, young_sd=0.5, young_age=30.0, paths=300)`,
   then `late{k}_tail` (same without the price paths), then `late{k}_low7_roll` (`models2.make_late`), then the early models.
4. **Inside `make_late_tail`, at block S2 = S + 360k:**
   - emitting subnets from the snapshot; spot price per subnet; age = days since `FirstEmissionBlockNumber`.
   - burn per subnet = `burn_feats(...)["low"]` = min(latest burn, its own 7-day low).
   - subnets at ≥ 99% burn now and at their low, with origin share < 100 ppm: burn = 1 − p_off, where p_off is the walk-forward
     rate at which such subnets switched off over the last 45 days (`learn_tail`), separately for age < 14 days and older.
   - price drift is off (`age_drift = 0`).
   - steps = (T − S2) / 360. If any subnet is younger than 30 days: 300 paths, RNG seed = S mod 1,000,003,
     z ~ N(0, 1) × 0.5 × √(steps / HORIZON_STEPS) for young subnets (0 for the rest); price = spot × e^z;
     `sim.project(...)` runs the chain's emission rule (moving-price recursion, rank-48 gate) to T on every path;
     forecast ppm = per-subnet median over the paths. With no young subnets: one path at spot price.
   - convert to integer ppm on the eligible set (`sim.to_prediction`).
   - blend with the roll baseline in log space: p = exp(0.9·ln(p+100) + 0.1·ln(roll+100)) − 100, rounded, ≥ 0.
5. **Validity.** The prediction must cover exactly the eligible subnets with integers in 0..1,000,000, or the next candidate is used.
6. **Commit.** `miner/miner_run.py commit` builds the forecast input and commits through NOAH's own forecast lane
   (`noah.reports.forecast_miner.advance_forecast`) after the late file exists (or from S+7020 with the early file).

Early forecast (00:20 UTC, fallback): `production.best()`: simulator with burn = min(latest, 7-day low), 90/10 roll blend,
guarded by the plain-burn setting (dropped if > 5% worse on 3-day outcomes over the last 6 days), with the
simulator × per-group drift ensemble as its fallback.

### 2.2 Reproducibility check (done 2026-12-15 on a fresh install from this repository)

- `./setup.sh` in an empty folder (different paths) → `./check.sh` passed.
- Early forecast for 2026-12-15 (`agent.py forecast --date 2026-12-15`): **byte-identical** to the live machine's file.
- Late forecast for 2026-12-14, rebuilt as at the live head 9,723,736: model `late19_tail_mc`, 137 subnets,
  **identical to the forecast committed on chain that night** (maximum difference 0 ppm).

To repeat the late check yourself (writes only to /tmp, sends nothing):
```bash
.venv/bin/python - <<'PY'
import sys, os, json, asyncio
sys.path.insert(0, "src"); import agent
agent.PRED_DIR = "/tmp/dry"; agent.SHADOW_DIR = "/tmp/dry/shadow"
async def head(): return 9723736
agent.collect.finalized_head = head
agent.forecast("2026-12-14", late=True)
print(json.load(open("/tmp/dry/2026-12-14.json")) == json.load(open("out/predictions/2026-12-14.json")))
PY
```

## 3. New machine requirements

- Linux (uses `flock`, `timeout`, `ionice`, `setsid`, cron). No GPU. 2 CPU cores, 4 GB RAM, 5 GB disk.
- Python 3.12, `git`, `xz-utils`, `cron`, `rsync`. Debian/Ubuntu: `sudo apt install python3.12 python3.12-venv git xz-utils cron rsync`.
- Always on, with a stable internet connection. The miner must run every night: the commit at about 23:00 UTC and the
  reveal after 00:15 UTC. Clock synced (NTP, default on most systems).
- The paths do not need to match the old machine. `setup.sh` rewrites them. The folder must be named `sn82-forecast`,
  and `NOAH` is cloned next to it.

## 4. Restore, step by step

### 4.0 Handoff rule: never run two miners at once

Only one machine may run the miner for UID 69. The **old machine must be stopped first**, and the new machine needs the
**latest** `miner/state` (every nightly commit adds a journal with the salt needed for its reveal 7 days later).

Best moment to switch: **between 05:00 and 22:00 UTC** (after the reveal and backing reports, before the next commit).

On the old machine:
```bash
crontab -l | grep -v sn82-forecast | crontab -      # stop the keeper from restarting the loop
pkill -f '^/bin/bash [.]/daily[.]sh'                # stop the loop
```
Then move the latest state to the new machine, either by pushing it to this repository
(`miner/state`, `out/predictions`, `out/shadow`, `out/*.log`) or by copying it directly:
```bash
rsync -a /home/user/Documents/sn82-forecast/miner/state/ NEW:~/sn82/sn82-forecast/miner/state/
rsync -a /home/user/Documents/sn82-forecast/out/ NEW:~/sn82/sn82-forecast/out/
```
Check on the new machine that `miner/state/forecast-journals` contains every committed round of the last 8 days
(`./check.sh` lists them).

### 4.1 Clone

```bash
mkdir -p ~/sn82 && cd ~/sn82
git clone https://github.com/talentdev827854/sn82-forecast.git
cd sn82-forecast
```

### 4.2 Install everything

```bash
./setup.sh
```
This clones NOAH at `2857483` into `../NOAH`, creates `../NOAH/.venv-reports` (chain, wallet, `noah-miner`) and `./.venv`
(numpy/pandas/scipy for the agent), unpacks `data/chain.sqlite`, rewrites paths, and installs the runtime-approval file into
`~/.local/share/noah/runtime-approvals/`. It installs no keys and starts nothing. To use a specific interpreter, run
`PYTHON=/usr/bin/python3.12 ./setup.sh`.

### 4.3 Install the hotkey (never through GitHub)

The miner needs only the hotkey, as an unencrypted keyfile at `~/.bittensor/wallets/sn22/hotkeys/sn82`.
Pick **one** method:

**A. Copy the files from the old machine** (simplest, nothing is typed):
```bash
# run on the new machine
mkdir -p ~/.bittensor/wallets/sn22/hotkeys && chmod 700 ~/.bittensor ~/.bittensor/wallets ~/.bittensor/wallets/sn22
scp OLD:~/.bittensor/wallets/sn22/coldkeypub.txt ~/.bittensor/wallets/sn22/
scp OLD:~/.bittensor/wallets/sn22/hotkeys/sn82 OLD:~/.bittensor/wallets/sn22/hotkeys/sn82pub.txt ~/.bittensor/wallets/sn22/hotkeys/
chmod 600 ~/.bittensor/wallets/sn22/hotkeys/sn82
```

**B. Regenerate from the hotkey's recovery phrase** (typed at a hidden prompt, nothing saved in shell history):
```bash
../NOAH/.venv-reports/bin/python - <<'PY'
import getpass
from bittensor_wallet import Wallet
w = Wallet(name="sn22", hotkey="sn82")
w.regenerate_hotkey(mnemonic=getpass.getpass("hotkey phrase: ").strip(), use_password=False, overwrite=False)
w.regenerate_coldkeypub(ss58_address="5CAXJT4tK7rWBknt4QEddsduYqEABQZZxu2uDPJhEQsefzKx", overwrite=False)
print("hotkey:", w.hotkey.ss58_address)   # must print 5GHcHm8j9vrffx3EM1e1GzgDuiGVSNZUsZYjyS9oorBVtrVj
PY
```
Do not put the coldkey on the miner machine. It is only needed to move funds or stake.

### 4.4 Check (sends nothing)

```bash
./check.sh
```
Must end with `ALL CHECKS PASSED`, show the expected hotkey address, and list the rounds with their commit/reveal states.

Optional dry runs (read-only):
```bash
.venv/bin/python src/agent.py topup --days 3      # catch up chain data since the snapshot
.venv/bin/python src/agent.py live                 # read the newest blocks from the live endpoint
.venv/bin/python src/agent.py score                # score past forecasts whose rounds resolved
```
If the old machine stopped more than 2 days earlier, use `--days` = days since then + 1.

### 4.5 Start: the keeper cron

```bash
( crontab -l 2>/dev/null; echo "*/5 * * * * $PWD/keeper.sh"; echo "@reboot sleep 60; $PWD/keeper.sh" ) | crontab -
./keeper.sh            # starts the loop now instead of within 5 minutes
```
`keeper.sh` starts `daily.sh` if it is not running and restarts it if it made no progress for 3 hours.
`daily.sh` holds a lock, so only one copy runs.

### 4.6 Verify the first night

| UTC | Check | Where |
|---|---|---|
| any time | `out/heartbeat` updates every ~4 min | `ls -l out/heartbeat` |
| 00:11-04:30 | backing reports `action=complete` | `tail out/backing.log` |
| 00:15+ | reveal of the round from 7 days earlier, or `no reveal due today` | `tail out/miner.log` |
| 00:20+ | early forecast written | `ls out/predictions/`, `grep wrote out/daily.log \| tail -2` |
| ~22:48-23:00 | late forecast `using model 'late19_tail_mc'` | `grep wrote out/daily.log \| tail -2` |
| ~23:00 | `"commit": "finalized"`, `input ...: late forecast` | `tail out/miner.log` |
| always | empty, or nothing new | `cat out/ALERT.log` |

`../NOAH/.venv-reports/bin/python miner/miner_run.py status` prints every round with its commit/reveal state.

## 5. Daily timeline (what `daily.sh` does, every ~4 minutes)

1. Touch heartbeat; load `miner/runtime.env`; hourly refresh of the signed runtime approvals
   (`noah.chain.runtime_upgrade sync`, `out/runtime-sync.log`).
2. `agent.py live`: store the newest blocks (the archive node can lag by hours).
3. 00:11-04:30: weekly backing reports (`backing()`, up to 4 steps per pass, alternate endpoint on error).
4. From 00:20: early forecast (`topup`, `forecast`, `score`, out-of-sample check `oos_daily.py`).
5. From 22:30: late forecast (`forecast --late`), never after the round was committed; a failed run restores the early file.
6. From 00:15: reveal until nothing is owed today.
7. From 22:30: commit (late forecast; else the early one from S+7020; else yesterday's as an emergency).
   Just after midnight, a still-open previous round is committed with `--force-early` if it was missed.
8. 04:35: leaderboard of all miners from public chain data (`out/leaderboard.log`).
9. Self-checks write to `out/ALERT.log` (missing forecast, unfinished backing, no commit by 23:45, missed round).

All steps run at `nice 19` with time limits, CPU only.

## 6. Operations

- **Stop the miner:** remove the two crontab lines first, then `pkill -f '^/bin/bash [.]/daily[.]sh'`.
- **Roll back the model:** delete the `late{k}_tail_mc` line in `src/agent.py` (around line 117). The next candidate is `late19_tail`.
  Both are recorded daily in `out/shadow/<date>.late.json`.
- **NOAH updates:** stay on `2857483` until you have reviewed a new release. To update: `git -C ../NOAH pull`, then
  `../NOAH/.venv-reports/bin/pip install -e ../NOAH`, then `./check.sh`. Do not bypass the runtime-approval check:
  if the chain runtime changes, the signed approvals feed (refreshed hourly) must list it before the software signs anything.
- **Endpoints:** `miner/noah-deposit.ini` uses `wss://archive.chain.opentensor.ai:443`; `noah-deposit-alt.ini` and the commit path
  use `wss://entrypoint-finney.opentensor.ai:443` first. The public archive node rate-limits: **keep `backfill.sh` off**.
- **Never delete** `miner/state/forecast-journals` or `miner/state/reports` (salts for reveals).
- **Competition:** `out/leaderboard.log` (daily), `src/leaderboard.py`, `src/scan_commits.py`.
- **Research:** `research/lab2.py` sets up walk-forward experiments on `research/panel19.parquet`; `README.md` lists every test.
  Adopt a change only if it beats the live model on both block grids, on most origin days, without a worse worst round.
- **Reference source** (optional, for reading the emission rule):
  `git clone --filter=blob:none https://github.com/RaoFoundation/subtensor ref/subtensor && git -C ref/subtensor checkout 3efc1d78cd9f`.

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ALERT: forecast ... not committed yet` | Check `out/miner.log` and `out/daily.log`; network or endpoint down. The loop retries both endpoints every pass until 00:10. |
| `runtime ... not approved` | Chain runtime upgraded and the approvals feed has not listed it yet. Wait; check `out/runtime-sync.log`. Do not bypass. |
| `hotkey file gives ...` in check.sh | Wrong keyfile; reinstall per 4.3. |
| Forecast missing / `not ready` | Chain data gap: `.venv/bin/python src/agent.py topup --days 3`. |
| Reveal fails with missing journal | State not copied from the old machine; copy `miner/state` from there (4.0) immediately; the reveal window lasts ~24 h. |
| Two machines committing | Stop one at once (crontab + pkill). The newest state must be on the machine that keeps running. |

## 8. Files

| Path | What |
|---|---|
| `daily.sh`, `keeper.sh` | miner loop and its cron keeper |
| `setup.sh`, `check.sh` | install on a new machine; read-only check |
| `miner/miner_run.py` | commit / reveal / status via NOAH's forecast lane (verifies the signed round) |
| `miner/noah-deposit*.ini` | miner config (addresses and names only) |
| `miner/runtime*.env`, `miner/runtime-approvals/` | signed runtime-approval settings (public operator key) |
| `miner/state/` | journals, salts, weekly assignments, done-markers. Must move with the miner. |
| `src/agent.py` | forecast CLI: `live`, `topup`, `forecast [--late]`, `score` |
| `src/sim.py`, `src/models*.py`, `src/production.py` | emission simulator and models |
| `src/collect.py`, `decode.py`, `dataset.py` | chain collector and decoders → `data/chain.sqlite` |
| `src/harness.py`, `backtest.py`, `run_*.py`, `validate.py` | scoring harness and backtests |
| `research/` | experiments (Rounds 5-8) and their results |
| `out/` | predictions, shadow logs, backtest parquet files, logs |
| `data/chain.sqlite.xz` | cached chain data (setup.sh unpacks it) |
| `requirements.txt`, `requirements-noah.txt` | exact package versions of both environments |

## 9. Security

- This repository is public. Keys never go into git, chat, notes or cloud storage. `.gitignore` blocks `key.txt` and `*.mnemonic`, but do not rely on it.
- The miner machine holds only the hotkey (unencrypted keyfile, mode 600). Anyone with that file can sign as UID 69 but cannot move funds.
- The coldkey (funds, stake) stays offline. Use it only from a trusted machine when you need to move funds.
- If a token or key was ever pasted somewhere public, rotate it.

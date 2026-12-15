# SN82 emission-forecast agent

Forecasts each subnet's emission share 7 days ahead for Subnet 82's daily forecast rounds.
Read-only against the chain; never signs or sends. CPU only, lowest priority.

## Run
    .venv/bin/python src/agent.py forecast --date YYYY-MM-DD   # -> out/predictions/<date>.json
    .venv/bin/python src/agent.py score                        # score logged forecasts whose rounds resolved
    .venv/bin/python src/agent.py topup                        # bring chain data up to date
    ./daily.sh        # loop: daily top-up + forecast + score (log: out/daily.log)
    ./backfill.sh     # remaining 60-day history (throttled by the public archive node)

Hand the predictions file to the miner CLI (needs your miner config and hotkey):
    noah-miner report --config noah-deposit.ini forecast-input --day YYYY-MM-DD \
      --predictions out/predictions/YYYY-MM-DD.json --out forecast-input.json

## Files
- src/collect.py   archive collector -> data/chain.sqlite (raw hex kept)
- src/decode.py    decoders; src/dataset.py tidy tables
- src/harness.py   mock rounds scored with the NOAH repo's own functions
- src/sim.py       chain emission rule + moving-price recursion (checked against real blocks)
- src/models.py    simulator, drift correction, feature model, ensembles
- src/production.py  model line-up and fallbacks
- src/validate.py, run_bt*.py  backtests

## Model in production (see src/production.py)
While trusted: simulator with each subnet's burn at min(latest, its own 7-day low), blended 90/10 (log space) with the roll baseline.
  Future burn is the dominant unknown (knowing it would be worth ~0.13 of edge; future prices ~0.03).
- guard: that model is dropped when it is >5% worse than the plain burn setting on 3-day outcomes over the last 6 days,
  counting only origins under the current chain rules; the fallback is the simulator x per-group drift ensemble.

## Late commit (biggest single gain)
The commit window is [snapshot, snapshot+7200 blocks) and the hurdle is fixed at the snapshot. `agent.py forecast --late`
rebuilds the forecast from chain state at snapshot+6840 blocks (72 min before the window closes, ~22:48 UTC) and overwrites
out/predictions/<date>.json; daily.sh does this automatically and leaves a <date>.late marker. THE COMMIT MUST BE SENT AFTER
THAT FILE IS WRITTEN AND BEFORE THE WINDOW CLOSES, otherwise the early (00:20 UTC) forecast is what gets committed.
200 rounds (two block grids, since 2026-11-23): at snapshot +0.066 (worst +0.009, max +0.145); late commit +0.087
(worst +0.015, max +0.201), 200/200 won; day-bootstrap 90% +0.058 .. +0.105 (8 days only).

## Backtest (validator scoring, walk-forward, rule live since 2026-11-23)
64 rounds / 8 days (10 per day): mean edge over hurdle +0.066, 64/64 rounds won, worst round +0.011, worst 7-round average +0.032.
34 rounds with >=3 days of history: +0.050. Day-bootstrap 90% interval (all): +0.042 .. +0.075.
Second tuning pass (2026-12-07) found no further gain: low-percentile burn, conditional/fitted burn rules, price momentum,
calibration on top of the low-burn model, 5/10/14-day lows all scored equal or worse.
Validator weights (src/wcollect.py, wfeat.py, wdiag.py; table wsnap, 94 snapshots) were tested as a lead signal for burn
changes: none found - validators agree within 0.05 in 93% of cases, the stake-weighted weight on owner keys equals current burn,
and adding weight features to a 7-day burn regression did not lower its error (0.0999 vs 0.0995).
Caveat: the 7-day-low setting hurt in the period before the rule change; it tracks owners' current
behaviour, which is why the guard and the hedge exist. Tried and rejected: Monte Carlo over prices,
burn-transition Monte Carlo, burn-event model, LightGBM residual model, position-band drift.

## Miner (commit / reveal) - running since 2026-12-07
Hotkey 5GHcHm8j... (UID 69) is stored as wallet sn22 / hotkey sn82 (unencrypted, 600). Config: miner/noah-deposit.ini.
miner/miner_run.py (run with NOAH/.venv-reports python) verifies the signed round, builds the forecast input from
out/predictions/<date>.json and calls the subnet's own forecast lane (noah.reports.forecast_miner.advance_forecast).
daily.sh: 00:20 UTC early forecast -> ~22:58 late forecast -> commit (falls back to the early forecast 36 min before
the window closes) -> reveal once a day after 00:40 for rounds whose 7-day target passed. Log: out/miner.log.
`miner_run.py status` lists rounds. NEVER delete miner/state/forecast-journals: the salt there is needed for each reveal.
Commitments cost no fee (payment_queryInfo = 0). The public archive node rate-limits; keep the history backfill off.
The assignment signer key in the config was taken from the signed files on subnet82.com (not confirmed out of band).

## Weekly backing reports - set up 2026-12-07 (first live run 2026-12-08)
daily.sh calls `noah-miner report assignments --yes --allow-mainnet-report` every 5 minutes between 00:11 and 04:30 UTC
(snapshot 00:10, commit 00:16-02:16, reveal 02:16-04:16; three targets from the signed weekly file, 6 transactions a day).
Log: out/backing.log; marker miner/state/done/<day>.backing. State: miner/state/reports (never delete: salts for reveals).
Dry run on 2026-12-07 computed all three reports from the public archive node in about 3 minutes.

## Round 3 analysis (2026-12-07) - nothing new deployed
Error left in the late model (0.180 day score vs hurdle 0.272; floor with perfect burn and price 0.033): about 55% sits in
subnets whose burn did not change (driven by 7-day price moves, amplified by the emission gate), about 45% in burn surprises.
Perfect burn alone -> 0.121, perfect price alone -> 0.110.
Tested and rejected: price predictors (rank IC <= 0.13: pool size, 1-day momentum), pool-size price drift inside the
simulator (src/models3.py, +0.085 vs +0.087), committing later than 72 min before close (worth ~0.001).
Edge by origin day fell from 0.17 (Nov 25) to 0.03 (Nov 30) as owners finished adjusting burn after the rule change.
src/oos_daily.py (in daily.sh) scores the production models each day on rounds never used for tuning -> out/daily.log lines "oos".

## Round 4 (2026-12-07 evening): competitors, out-of-sample check, small upgrade
- First out-of-sample rounds (12, origin Nov 30, never used for tuning): late model +0.027, snapshot model +0.010.
- Live late model is now `late19_tail` (src/models3.py make_late_tail, age_drift=0, full_burn=1): same as before, plus
  100%-burn subnets (always unscored) get their expected weight (walk-forward switch-off rate, ~12%/week), which dilutes the
  scored subnets. 267 rounds: +0.0855 vs +0.0839, better in 85% of rounds, never worse on any origin day. Old late model is the fallback.
- Rejected again: young-subnet price decay (strong in price data, -10..-35%/week for subnets < 60 days old, but worse in scoring: 0.076),
  late carry blends, burn=latest/3-day-low, burn-rise timing rules.
- Competition (src/scan_commits.py + src/leaderboard.py, daily at 04:35 UTC -> out/leaderboard.log): 3 / 13 / 5+ miners committed
  forecasts for Dec 5 / 6 / 7; several commit 21-22.5 h into the window. Forecasts are hashes until revealed, so nobody's accuracy is
  visible before 2026-12-12. Incentive snapshot 2026-12-07: UID 69 = 5 (rank 70 of 80 miners; median 18, best 47).

## Reliability (2026-12-08)

- The signed snapshot block is set by clock time and drifts off a fixed 7,200-block spacing (2026-12-08: 9,673,699,
  two blocks early). `harness.Chain(align=S)` follows each round's own grid; look-back blocks that are not stored are
  taken from the nearest stored block within 40 blocks, never for a round's origin or truth samples.
- `keeper.sh` runs from the user crontab every 5 minutes and at boot and starts `daily.sh` if it is not running
  (`daily.sh` holds `miner/state/loop.lock`, so only one copy runs). To stop the miner, remove the crontab lines first.
- Every step in `daily.sh` has a time limit. Problems are written to `out/ALERT.log`.
- `miner_run.py commit` always commits before the window closes: late forecast, else the early one from S+7020,
  else a copy of the most recent earlier forecast (logged as EMERGENCY). Chain calls alternate between the archive
  endpoint and `entrypoint-finney` after a failure.
- `miner_run.py reveal` is retried every pass on the reveal day until the reveal is finalized.

## 2026-12-11

- Runtime approvals: see `miner/runtime.env` / `miner/runtime-sync.env` (signed registry, operator key from the NOAH repo).
- Archive node lag: `collect.ensure_blocks` reads blocks the archive has not reached from the live endpoint
  (last ~200 blocks only); `agent.py live` runs every loop pass. Forecast commits use the live endpoint first.
- Runtime upgrades: `agent.rule_holds()` verifies the emission rule on the snapshot; a spec bump alone keeps the
  full model. On 77 untuned rounds (out/bt20.parquet): fallback sim -0.017, early +0.048, late +0.073.

## Round 5 (2026-12-11/12): search on all resolved rounds - nothing better found, live model unchanged
332 rounds (origins Nov 23 - Dec 4, two grids), late model `late19_tail` = +0.0847 (worst +0.009). Scripts: research/.
- Oracle split (research/exp1.py, 205 rounds): perfect burn of scored subnets +0.050, perfect price of scored subnets +0.055,
  perfect everything about unscored subnets (burn, price, enabled) +0.003. 6.9% of scored rows have a burn change > 0.1 and
  carry 37% of the error; the rest is 7-day price moves (median 3-4%, amplified ~4x below the emission gate).
- Tested, all within +-0.002 of the live model and not consistent across days or grids: partial-burn reversion to mean/today/latest,
  7d/3d momentum, pool-size tilt, roll weight 0-0.3, shrink to late carry, spot smoothing over 2-6 steps, price Monte Carlo
  with median or log-mean, walk-forward group bias correction (lagged residuals), blends and per-subnet medians of burn variants.
- Rank ICs of 7-day relative price moves exist (pool size 0.2, 7d momentum 0.1-0.2) but applying them lowers the score.

## Round 6 (2026-12-13): two more resolved origin days, first competitor reveals - live model unchanged
373 rounds (origins Nov 23 - Dec 6). `late19_tail` = +0.0932 on grid 0 (246 rounds, worst +0.009, worst 7-day mean +0.064), +0.0883 on grid 180.
- Competitors (src/leaderboard.py): rounds Dec 5/6, every valid reveal is below the hurdle (-0.005 .. -0.091); my late model
  would have scored +0.186 / +0.103 on those rounds (not committed then).
- Preview of live commits against shares so far (research/interim.py): Dec 7 +0.162 at day 6.2, Dec 11 +0.032 at day 2.2, Dec 12 -0.019 at day 1.2.
- Young subnets (research/an1.py, young.py): prices fall in the first week (median -0.57 for age <= 3d, -0.26 for 3-7d, 9 subnets each),
  but applying it lowers the score (research/exp4.py: +0.093 -> +0.091 at half strength, +0.081 at full). Hedging subnets
  younger than 7 days toward late carry: +0.0003..0.0006, 3/14 days - noise. Early/late blends 0.1-0.5: equal to worse (research/exp5.py).
- Open risk: rounds Dec 11+ have young subnets in scored groups (135 large; 131-133 mid), rare in the backtest (2% of scored rows).

## Round 7 (2026-12-14): path median for young subnets - DEPLOYED as `late19_tail_mc`
- First scored live round (Dec 7, early model): mine +0.149, best of 15 committers (next +0.043; most revealed forecasts are below the hurdle).
- The late model would have scored only +0.049 on that round: prices of 3 young subnets (131-133) dipped ~20% at S+19 steps and recovered.
  Small subnets' shares depend on which young subnets cross the rank-48 gate, so a point forecast from one spot price is fragile.
- Fix (models3.make_late_tail young_sd=0.5, young_age=30, paths=300): subnets younger than 30 days get random 7-day log price
  moves (sd 0.5) on 300 simulated paths; forecast = per-subnet median. Seed fixed per round, so reruns are identical.
- 393 rounds, two grids (research/exp7.py, exp8.py, verify_mc.py): +0.0036 mean (0.0961 -> 0.0995 on grid 0, 0.0883 -> 0.0930 on grid 180),
  better on 70% of rounds and 11/15 origin days, all three groups improve, worst round +0.011 (was +0.009), worst 7-day mean unchanged (0.063).
  Same sign for sd 0.3-0.8, age limit 14/30/60, age-graded sd, 3 seeds. Day-bootstrap P(gain <= 0) = 0.03; without the Dec 7 day
  the gain is +0.0029 (t 1.35), so the evidence is moderate, not conclusive. Loses on one day (Dec 2 origins, -0.02).
- Rejected again: price averaging over 10-40 steps for all subnets (worse); for young subnets only +0.002..0.004 but worst round turns negative.
- `late19_tail` stays as the next candidate (fallback and shadow log), so both are recorded every day in out/shadow/*.late.json.
  Roll back: remove the `late{k}_tail_mc` line in src/agent.py (backups: src/*.bak-1214).

## Round 8 (2026-12-14, staged search around `late19_tail_mc`) - nothing verified better, live model unchanged
Scripts research/lab2.py, exp9.py, exp10.py, rows.py; 393 rounds on two grids. Live model: +0.0996 (grid 0) / +0.0926 (grid 180).
- Stage 1 (price/burn uncertainty): empirical walk-forward distribution of young-subnet moves, centred or with its drift (-0.003..-0.005);
  sd for old subnets 0.05/0.10 (+-0.001); quantile 0.45/0.55 (+0.0001/+0.0015, -0.0014/-0.0024); Bernoulli on/off for 100%-burn subnets (-0.002);
  random low/latest/mean burn for subnets whose burn moved (-0.03); roll weight 0/0.2 (+0.0004/-0.004); sd 0.7 (+0.001/-0.0003); age limit 45 (-0.002).
- Row analysis of the live model (20k scored rows): burn changed > 0.1 = 6% of rows, 29% of error; price moved > 15% = 8% / 23%; young = 6% / 8%;
  quiet rows = 80% / 41%. Large-group bias is not stable (-0.06 for origins Nov 28 - Dec 3, ~0 for Dec 5-7): caused by events such as net 110
  switching on from zero (+2.2% share) and net 35 cutting burn 0.41 -> 0; a constant haircut helps old days and hurts recent ones.
- Stage 2: young subnets at 100% burn with a lower 7-day low kept at 100% (prob. 0.55-1.0): -0.011..-0.027, the existing rule (use the low) is right.
  Combinations sd 0.6-0.7 with quantile 0.45-0.47 and old sd 0.05: +0.0005..+0.0013 / +0.0009..+0.0025 - inside the noise, not adopted.
- Conclusion: the model sits on a flat plateau; neighbours differ by <= 0.0015 (1.5% of the edge) with 15 origin days of data.

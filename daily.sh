#!/bin/bash
# SN82 miner loop (forecast + weekly backing reports). Lowest CPU/disk priority; CPU only.
# Started and kept alive by keeper.sh from the user crontab; a lock allows only one copy.
# Every step has a time limit so a hung connection cannot stall the loop; problems go to out/ALERT.log.
cd /home/user/Documents/sn82-forecast || exit 1
exec 9> miner/state/loop.lock
flock -n 9 || exit 0
T="timeout -k 30"
PY="nice -n 19 ionice -c3 $T 1500 .venv/bin/python"
MPY="nice -n 19 $T 900 /home/user/Documents/NOAH/.venv-reports/bin/python"
NM="nice -n 19 $T 900 /home/user/Documents/NOAH/.venv-reports/bin/noah-miner"
mkdir -p miner/state/done out/predictions
run() { "$@" 9>&-; }   # children must not inherit the single-instance lock
alert() {   # one line per distinct message per day
  local key="miner/state/done/$(date -u +%F).alert.$(printf '%s' "$1" | md5sum | cut -c1-8)"
  [ -f "$key" ] && return
  touch "$key"; echo "$(date -u '+%F %T') $1" >> out/ALERT.log
}
# Weekly backing reports: snapshot 00:10 UTC, commit 00:16-02:16, reveal 02:16-04:16.
# Each tick sends at most one transaction; repeat while a tick sent something.
backing() {
  local i out act ini=miner/noah-deposit.ini
  for i in 1 2 3 4; do
    out=$(run $NM --config $ini report assignments --yes --allow-mainnet-report </dev/null 2>&1)
    act=$(printf '%s' "$out" | grep -m1 -o '"action": "[a-z_]*"' | cut -d'"' -f4)
    echo "$(date -u +%FT%T) action=${act:-error} $(printf '%s' "$out" | tr -s ' \n' ' ' | cut -c1-1500)" >> out/backing.log
    case "$act" in
      complete|partial|expired|not_assigned)
        touch "miner/state/done/$day.backing"
        [ "$act" = complete ] || [ "$act" = not_assigned ] || alert "backing reports for $day ended as '$act'"
        return;;
      commit|reveal|reconciled) ;;
      waiting) return;;
      *) # error: try the second endpoint once on the next pass of this loop
        if [ "$ini" = miner/noah-deposit.ini ]; then ini=miner/noah-deposit-alt.ini; else return; fi;;
    esac
  done
}
while true; do
  touch out/heartbeat
  # optional runtime-approval settings (NOAH_RUNTIME_APPROVALS, NOAH_RUNTIME_APPROVAL_KEY); read every pass
  if [ -f miner/runtime.env ]; then set -a; . miner/runtime.env; set +a; fi
  # refresh the signed runtime approvals from the official feed once an hour (a feed that drops entries is refused)
  if [ -f miner/runtime-sync.env ] && [ ! -f "miner/state/done/$(date -u +%F.%H).sync" ]; then
    touch "miner/state/done/$(date -u +%F.%H).sync"
    run $MPY -B -m noah.chain.runtime_upgrade sync --env miner/runtime-sync.env >> out/runtime-sync.log 2>&1
    find miner/state/done -name '*.sync' -mmin +180 -delete
  fi
  # capture today's block grid from the live endpoint (the archive node can lag by hours)
  run $PY src/agent.py live >> out/daily.log 2>&1
  day=$(date -u +%F)
  hm=$(date -u +%H%M)
  yday=$(date -u -d "yesterday" +%F)
  if [ ! -f "miner/state/done/$day.backing" ] && [ "$hm" -ge 0011 ] && [ "$hm" -lt 0430 ]; then
    backing
  fi
  # --- early forecast (kept as the fallback for the late one) ---
  if [ ! -f "out/predictions/$day.json" ] && [ "$(date -u +%H%M)" -ge 0020 ]; then
    run $PY src/agent.py topup --days 2 >> out/daily.log 2>&1
    run $PY src/agent.py forecast --date "$day" >> out/daily.log 2>&1 || echo "$(date -u +%FT%T) forecast for $day not ready, will retry" >> out/daily.log
    run $PY src/agent.py score >> out/daily.log 2>&1
    run $PY src/oos_daily.py 2>&1 | grep "^oos" >> out/daily.log
  fi
  # --- late forecast, never after the round is committed ---
  if [ -f "out/predictions/$day.json" ] && [ ! -f "out/predictions/$day.late" ] && [ ! -f "miner/state/done/$day.commit" ] && [ "$(date -u +%H%M)" -ge 2230 ]; then
    cp -f "out/predictions/$day.json" "out/predictions/$day.early.bak"
    run $PY src/agent.py forecast --date "$day" --late >> out/daily.log 2>&1 || echo "$(date -u +%FT%T) late forecast for $day not written yet" >> out/daily.log
    # a failed late run must not leave a damaged file behind
    [ -s "out/predictions/$day.json" ] || cp -f "out/predictions/$day.early.bak" "out/predictions/$day.json"
  fi
  # --- reveal: every tick after 00:15 until nothing is owed today (exit 0) ---
  if [ ! -f "miner/state/done/$day.reveal" ] && [ "$(date -u +%H%M)" -ge 0015 ]; then
    run $MPY miner/miner_run.py reveal >> out/miner.log 2>&1 && touch "miner/state/done/$day.reveal"
  fi
  # --- commit after 22:30: late forecast, else the early one from 23:34, else yesterday's as a last resort ---
  if [ ! -f "miner/state/done/$day.commit" ] && [ "$(date -u +%H%M)" -ge 2230 ]; then
    run $MPY miner/miner_run.py commit --date "$day" >> out/miner.log 2>&1
  fi
  # just after midnight the previous round is still open for a few minutes
  if [ "$(date -u +%H%M)" -lt 0008 ] && [ ! -f "miner/state/done/$yday.commit" ] && [ -d miner/state/forecast-inputs ]; then
    run $MPY miner/miner_run.py commit --date "$yday" --force-early >> out/miner.log 2>&1
  fi
  # --- all-miner forecast leaderboard from public chain data, once a day after the backing window ---
  if [ ! -f "miner/state/done/$day.board" ] && [ "$(date -u +%H%M)" -ge 0435 ]; then
    touch "miner/state/done/$day.board"
    run $PY src/leaderboard.py 2>&1 | grep -v "Warn\|lows =" >> out/leaderboard.log
  fi
  # --- self-checks ---
  hm=$(date -u +%H%M)
  [ "$hm" -ge 0200 ] && [ ! -f "out/predictions/$day.json" ] && alert "no forecast for $day yet (see out/daily.log); the commit will fall back to yesterday's forecast if this lasts"
  [ "$hm" -ge 0430 ] && [ ! -f "miner/state/done/$day.backing" ] && alert "backing reports for $day did not finish inside the window (see out/backing.log)"
  [ "$hm" -ge 2345 ] && [ ! -f "miner/state/done/$day.commit" ] && alert "forecast for $day is not committed yet, window closes 00:10 (see out/miner.log)"
  [ "$hm" -ge 0010 ] && [ "$hm" -lt 0030 ] && [ ! -f "miner/state/done/$yday.commit" ] && alert "round $yday was never committed"
  touch out/heartbeat
  sleep 240 9>&-
done

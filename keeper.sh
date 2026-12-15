#!/bin/bash
# Run from the user crontab every 5 minutes and at boot: keeps the SN82 miner loop alive.
export HOME=/home/user PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 PYTHONUNBUFFERED=1
cd /home/user/Documents/sn82-forecast || exit 1
say() { echo "$(date -u '+%F %T') $1" >> out/ALERT.log; }
if pgrep -f '^/bin/bash [.]/daily[.]sh' >/dev/null; then
  # running: restart only if it has not completed a pass for 3 hours (every step has its own time limit)
  if [ -f out/heartbeat ] && [ $(( $(date +%s) - $(stat -c %Y out/heartbeat) )) -gt 10800 ]; then
    say "keeper: loop made no progress for 3 hours, restarting it"
    pkill -f '^/bin/bash [.]/daily[.]sh'; sleep 5
  else
    exit 0
  fi
else
  [ -f out/heartbeat ] && say "keeper: loop was not running (crash or reboot), starting it"
fi
setsid nohup ./daily.sh >/dev/null 2>&1 9>&- &

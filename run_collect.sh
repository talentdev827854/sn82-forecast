#!/bin/bash
# usage: run_collect.sh <tier> <step> <days>   (low priority, detached, resumable)
cd /home/user/Documents/sn82-forecast
nice -n 19 ionice -c3 .venv/bin/python src/collect.py --tier "$1" --step "$2" --days "$3" --workers ${4:-6} >> "out/collect-$1.log" 2>&1

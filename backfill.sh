#!/bin/bash
# Remaining history, in order: 60-day scoring grid (full), secondary fields, then the finer 120-block grid.
cd /home/user/Documents/sn82-forecast
for i in 1 2 3; do ./run_collect.sh A 360 60 2; done
for i in 1 2; do ./run_collect.sh B 360 60 2; done
for i in 1 2; do ./run_collect.sh A 120 60 2; done

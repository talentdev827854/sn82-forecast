#!/bin/bash
# Read-only checks before starting the miner. Sends nothing.
cd "$(dirname "$0")"
BASE="$(dirname "$PWD")"; ok=1
fail() { echo "FAIL: $1"; ok=0; }
W=$(sed -n 's/^wallet_name *= *//p' miner/noah-deposit.ini); H=$(sed -n 's/^hotkey_name *= *//p' miner/noah-deposit.ini)
WANT=$(sed -n 's/^miner_hotkey *= *//p' miner/noah-deposit.ini)
[ -f "$HOME/.bittensor/wallets/$W/hotkeys/$H" ] || fail "hotkey file ~/.bittensor/wallets/$W/hotkeys/$H missing"
GOT=$("$BASE/NOAH/.venv-reports/bin/python" -c "
from bittensor_wallet import Wallet
print(Wallet(name='$W', hotkey='$H').hotkey.ss58_address)" 2>/dev/null)
[ "$GOT" = "$WANT" ] && echo "ok: hotkey file is $WANT" || fail "hotkey file gives '$GOT', config expects $WANT"
.venv/bin/python -c "import numpy, pandas, scipy, pyarrow" && echo "ok: agent environment" || fail "agent environment"
[ -f data/chain.sqlite ] && echo "ok: chain data" || fail "data/chain.sqlite missing (run ./setup.sh)"
[ -x "$BASE/NOAH/.venv-reports/bin/noah-miner" ] && echo "ok: noah-miner" || fail "noah-miner missing (run ./setup.sh)"
echo "NOAH at $(git -C "$BASE/NOAH" rev-parse --short HEAD)"
"$BASE/NOAH/.venv-reports/bin/python" miner/miner_run.py status 2>&1 | tail -15 || fail "miner_run.py status"
[ $ok = 1 ] && echo "ALL CHECKS PASSED" || { echo "fix the failures above before starting"; exit 1; }

#!/bin/bash
# One-time setup on a new Linux machine (CPU only). Run from inside the cloned sn82-forecast folder:
#   ./setup.sh
# Creates: ../NOAH (subnet software, pinned commit) with .venv-reports, ./.venv (forecast agent),
# unpacks data/chain.sqlite, rewrites hard-coded paths to this machine, installs the runtime-approval file.
# It does NOT install keys and does NOT start the miner (see RESTORE.md steps 4-6).
set -euo pipefail
NOAH_COMMIT=2857483
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="$(dirname "$HERE")"
[ "$(basename "$HERE")" = sn82-forecast ] || { echo "the folder must be named sn82-forecast"; exit 1; }
PY="${PYTHON:-python3.12}"
command -v "$PY" >/dev/null || { echo "need Python 3.12 ($PY not found); set PYTHON=/path/to/python3.12"; exit 1; }

echo "== 1. paths: /home/user/Documents -> $BASE, HOME -> $HOME"
if [ "$BASE" != /home/user/Documents ] || [ "$HOME" != /home/user ]; then
  grep -rlI --exclude-dir=.git --exclude-dir=.venv --exclude="*.md" --exclude="*.parquet" -e /home/user "$HERE" | while read -r f; do
    sed -i -e "s#/home/user/Documents#$BASE#g" -e "s#/home/user/.local#$HOME/.local#g" -e "s#HOME=/home/user #HOME=$HOME #g" "$f"
  done
fi

echo "== 2. NOAH at $NOAH_COMMIT"
if [ ! -d "$BASE/NOAH/.git" ]; then git clone https://github.com/Vora-Inc/NOAH "$BASE/NOAH"; fi
git -C "$BASE/NOAH" fetch -q origin
git -C "$BASE/NOAH" checkout -q "$NOAH_COMMIT"
[ -d "$BASE/NOAH/.venv-reports" ] || "$PY" -m venv "$BASE/NOAH/.venv-reports"
"$BASE/NOAH/.venv-reports/bin/pip" install -q -r "$HERE/requirements-noah.txt"
"$BASE/NOAH/.venv-reports/bin/pip" install -q -e "$BASE/NOAH"
grep -qx '.venv-reports/' "$BASE/NOAH/.git/info/exclude" 2>/dev/null || echo '.venv-reports/' >> "$BASE/NOAH/.git/info/exclude"

echo "== 3. forecast agent environment"
[ -d "$HERE/.venv" ] || "$PY" -m venv "$HERE/.venv"
"$HERE/.venv/bin/pip" install -q -r "$HERE/requirements.txt"

echo "== 4. chain data"
[ -f "$HERE/data/chain.sqlite" ] || xz -dk "$HERE/data/chain.sqlite.xz"

echo "== 5. runtime approvals"
mkdir -p "$HOME/.local/share/noah/runtime-approvals"
cp --update=none "$HERE/miner/runtime-approvals/finney.approvals" "$HOME/.local/share/noah/runtime-approvals/" || true

chmod 700 "$HERE/miner"; chmod 600 "$HERE"/miner/*.ini "$HERE"/miner/*.env
chmod +x "$HERE"/*.sh
echo "== done. Next: install the hotkey (RESTORE.md step 4), then run ./check.sh"

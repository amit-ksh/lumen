#!/bin/bash
# Lab-only helper (run inside WSL): build bedside-sim via cmd.exe interop, copy the
# x86_64 binary to the QNX 8.0 guest, start it in the background, show thread
# priorities and the resource-manager status line.
#
# Usage: qnx/scripts/deploy-and-run.sh [--duration N] [bedside-sim options...]
# Env:   QNX_SSH_PORT (2222)  QNX_USER (qnxdev)  QNX_PASS (qnxdev, lab image default)
#        QNX_RUN_AS_ROOT=1  run via `su` (needs QNX_ROOT_PASS)
#        SKIP_BUILD=1       reuse an existing build
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM_DIR="$HERE/../bedside-sim"
BIN="$SIM_DIR/build/bedside-sim-x86_64"
PORT="${QNX_SSH_PORT:-2222}"
USER_="${QNX_USER:-qnxdev}"
PASS="${QNX_PASS:-qnxdev}"
SSH_OPTS=(-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR)

gssh() { sshpass -p "$PASS" ssh "${SSH_OPTS[@]}" -p "$PORT" "$USER_@127.0.0.1" "$@"; }

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  WINPATH="$(wslpath -w "$SIM_DIR/build.bat")"
  echo "== build (cmd.exe interop)"
  cmd.exe /c "$WINPATH" 2>&1 | tr -d '\r' | grep -v '^$' | grep -iE 'warning|error|build ok|\[' || true
fi
[ -x "$BIN" ] || { echo "missing $BIN" >&2; exit 1; }

echo "== guest"
gssh 'uname -a; id'

echo "== copy"
# QNX 8 sshd has no sftp-server by default for legacy scp; -O forces the scp protocol.
sshpass -p "$PASS" scp -O "${SSH_OPTS[@]}" -P "$PORT" "$BIN" "$USER_@127.0.0.1:/tmp/bedside-sim"
gssh 'chmod +x /tmp/bedside-sim; pidin -p bedside-sim >/dev/null 2>&1 && slay bedside-sim; true'

echo "== start (background)"
ARGS="$*"
gssh "nohup /tmp/bedside-sim $ARGS >/tmp/bedside-sim.log 2>&1 </dev/null & echo started pid \$!"
sleep 3

echo "== log"
gssh 'cat /tmp/bedside-sim.log'
echo "== pidin threads"
gssh 'pidin -p bedside-sim'
echo "== status line"
gssh 'cat /dev/lumen-sim 2>/dev/null || cat /tmp/lumen-sim.status'
echo
echo "toggle mode:  ssh -p $PORT $USER_@127.0.0.1 'echo burst > /dev/lumen-sim   (or, fallback: > /tmp/lumen-sim.ctl)'"

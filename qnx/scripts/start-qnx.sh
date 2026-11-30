#!/bin/bash
# Start / stop / status for the QNX 8.0 x86_64 QEMU VM (agentless lab image).
# Usage: ~/qnx-vm/start-qnx.sh [start|stop|status|ssh|tap-rotate|tap-loop SECONDS]
#   start  - boot headless in background, serial console -> ~/qnx-vm/console.log
#            TAP=1 start also attaches the ADR-0065 lab tap (QEMU filter-dump on the
#            guest netdev, lab VM only, never a real interface). Raw dumps go to
#            ~/qnx-vm/tap/raw (outside the repo), are truncated by maxlen as a first
#            step, then made payload-free by scripts/qnx_tap_sanitize.py, which
#            deletes the raw file.
#   tap-rotate - close the current dump and open a new timestamped one (QEMU monitor
#            object_del / object_add); prints both paths
#   tap-loop N - tap-rotate every N seconds until interrupted (near-live use)
#   stop   - power off via QEMU monitor (falls back to kill of the pid)
#   status - show whether qemu is running
#   ssh    - ssh into the guest (qnxdev/qnxdev on localhost:2222)
set -u
VM_DIR="$HOME/qnx-vm"
OUT="$VM_DIR/output"
PIDFILE="$VM_DIR/qemu.pid"
MONSOCK="$VM_DIR/qemu-monitor.sock"
CONSOLE="$VM_DIR/console.log"
SSH_PORT="${SSH_PORT:-2222}"
TAP="${TAP:-0}"
TAP_RAW="$VM_DIR/tap/raw"
TAP_MAXLEN="${TAP_MAXLEN:-128}"
NETDEV_ID=net0
RAM="${RAM:-1G}"
CPUS="${CPUS:-2}"

tap_object() {
  # tap_object <file>: create the filter-dump object on the guest netdev
  printf 'object_add filter-dump,id=lumentap,netdev=%s,file=%s,maxlen=%s
'     "$NETDEV_ID" "$1" "$TAP_MAXLEN" | timeout 5 socat - UNIX-CONNECT:"$MONSOCK" >/dev/null 2>&1
}

tap_file() { echo "$TAP_RAW/$(date -u +%Y%m%dT%H%M%S).pcap"; }

is_running() {
  [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null
}

case "${1:-start}" in
  start)
    if is_running; then echo "already running pid $(cat "$PIDFILE")"; exit 0; fi
    [ -r /dev/kvm ] && [ -w /dev/kvm ] && ACCEL="-enable-kvm -cpu host" || ACCEL="-cpu max"
    rm -f "$MONSOCK"
    : > "$CONSOLE"
    TAPARG=""
    if [ "$TAP" = 1 ]; then
      mkdir -p "$TAP_RAW"; chmod 700 "$VM_DIR/tap" "$TAP_RAW"
      CUR="$(tap_file)"; echo "$CUR" > "$VM_DIR/tap/current"
      TAPARG="-object filter-dump,id=lumentap,netdev=$NETDEV_ID,file=$CUR,maxlen=$TAP_MAXLEN"
      echo "lab tap ON (lab VM netdev only): $CUR"
    fi
    nohup qemu-system-x86_64 $ACCEL -smp "$CPUS" -m "$RAM" \
      -drive file="$OUT/disk-qemu",format=raw,if=ide,id=drv0 \
      -netdev user,id=$NETDEV_ID,hostfwd=tcp:127.0.0.1:${SSH_PORT}-:22 \
      -device virtio-net-pci,netdev=$NETDEV_ID $TAPARG \
      -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0 \
      -kernel "$OUT/ifs.bin" \
      -display none -monitor unix:"$MONSOCK",server,nowait \
      -serial file:"$CONSOLE" \
      -pidfile "$PIDFILE" -daemonize
    rc=$?
    echo "qemu launch rc=$rc  ssh: ssh -p ${SSH_PORT} qnxdev@localhost  console: $CONSOLE"
    ;;
  tap-rotate)
    is_running && [ -S "$MONSOCK" ] || { echo "vm not running" >&2; exit 1; }
    [ -f "$VM_DIR/tap/current" ] || { echo "tap not enabled (start with TAP=1)" >&2; exit 1; }
    OLD="$(cat "$VM_DIR/tap/current")"
    printf 'object_del lumentap
' | timeout 5 socat - UNIX-CONNECT:"$MONSOCK" >/dev/null 2>&1
    NEW="$(tap_file)"; [ "$NEW" = "$OLD" ] && { sleep 1; NEW="$(tap_file)"; }
    tap_object "$NEW" && echo "$NEW" > "$VM_DIR/tap/current"
    echo "closed: $OLD"; echo "open:   $NEW"
    ;;
  tap-loop)
    N="${2:?seconds}"
    while true; do sleep "$N"; "$0" tap-rotate || break; done
    ;;
  stop)
    if [ -S "$MONSOCK" ]; then
      printf 'system_powerdown\n' | timeout 5 socat - UNIX-CONNECT:"$MONSOCK" >/dev/null 2>&1 || true
      sleep 3
    fi
    if is_running; then
      kill "$(cat "$PIDFILE")" 2>/dev/null
      sleep 2
      is_running && kill -9 "$(cat "$PIDFILE")" 2>/dev/null
    fi
    rm -f "$PIDFILE" "$MONSOCK" "$VM_DIR/tap/current"
    echo "stopped"
    ;;
  status)
    if is_running; then echo "running pid $(cat "$PIDFILE")"; else echo "not running"; fi
    ;;
  ssh)
    exec ssh -p "$SSH_PORT" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null qnxdev@localhost
    ;;
  *)
    echo "usage: [TAP=1] $0 [start|stop|status|ssh|tap-rotate|tap-loop N]"; exit 2
    ;;
esac

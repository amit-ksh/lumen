#!/bin/sh
# MediGuard appliance installer (F12; ADR-0058). Local lab; HA/fleet gated.
# Installs unit files and the env/secret-ref layout. It does not enable live capture, does not
# generate or print secrets, and does not start services. DESTDIR stages into a directory for tests.
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
destdir=${DESTDIR:-}
etc="$destdir/etc/mediguard"
unitdir="$destdir/etc/systemd/system"
state="$destdir/var/lib/mediguard"

fail() {
    printf 'install refused: %s\n' "$1" >&2
    exit 1
}

if [ -z "$destdir" ] && [ "$(id -u)" -ne 0 ]; then
    fail "run as root (or set DESTDIR to stage)"
fi

# Capture must be declared fixture or pcap_replay; live capture is out of scope for this lab.
env_file=${MEDIGUARD_ENV_FILE:-$etc/mediguard.env}
[ -f "$env_file" ] || env_file="$here/mediguard.env.example"
mode=$(sed -n 's/^MEDIGUARD_CAPTURE_MODE=//p' "$env_file" | tail -n 1)
case "$mode" in
fixture | pcap_replay) ;;
*) fail "MEDIGUARD_CAPTURE_MODE must be fixture or pcap_replay" ;;
esac

# Secrets are references, never values.
if grep -E '^[A-Z0-9_]*(PASSWORD|SECRET|TOKEN|KEY)[A-Z0-9_]*=' "$env_file" | grep -Evq '_(REF|FILE)='; then
    fail "env file holds a secret value; use a *_REF reference (env: or file:)"
fi

# Images must be pinned by digest.
images_file=${MEDIGUARD_IMAGES_FILE:-$etc/images.env}
[ -f "$images_file" ] || images_file="$here/images.env.example"
if ! grep -Eq '^MEDIGUARD_APP_IMAGE=[a-z0-9./_-]+@sha256:[0-9a-f]{64}$' "$images_file" ||
    ! grep -Eq '^MEDIGUARD_ZEEK_IMAGE=[a-z0-9./_-]+@sha256:[0-9a-f]{64}$' "$images_file"; then
    fail "images must be pinned by digest (name@sha256:<64 hex>)"
fi
if grep -Eq 'sha256:0{64}' "$images_file" && [ -z "$destdir" ]; then
    fail "images.env still holds placeholder digests"
fi

umask 027
install -d -m 0755 "$unitdir"
install -d -m 0750 "$etc"
install -d -m 0700 "$etc/secrets"
install -d -m 0750 "$state" "$state/appliance" "$state/replay" "$state/zeek-out" "$state/forwarder"

for unit in mediguard.target mediguard-api.service mediguard-worker.service \
    mediguard-forwarder.service mediguard-zeek-replay.service; do
    install -m 0644 "$here/systemd/$unit" "$unitdir/$unit"
done

[ -f "$etc/mediguard.env" ] || install -m 0640 "$here/mediguard.env.example" "$etc/mediguard.env"
[ -f "$etc/images.env" ] || install -m 0640 "$here/images.env.example" "$etc/images.env"

if [ -z "$destdir" ]; then
    id mediguard >/dev/null 2>&1 || useradd --system --home-dir /var/lib/mediguard \
        --shell /usr/sbin/nologin mediguard
    chown -R mediguard:mediguard "$state" "$etc/secrets"
    chgrp mediguard "$etc/mediguard.env" "$etc/images.env"
    systemctl daemon-reload
fi

printf 'installed (local lab; HA/fleet gated); capture mode: %s; nothing started, no interface enabled\n' "$mode"
printf 'next: create secret files under %s/secrets, then run appliance init and enable mediguard.target\n' "$etc"

#!/bin/sh
# Runs INSIDE a throwaway Debian container (local lab; HA/fleet gated):
#   docker run --rm -v <repo>/infra/appliance:/src:ro debian:trixie-slim sh /src/container-lint.sh
# Lints the unit files with systemd-analyze, the installer with shellcheck, and exercises the
# installer's refusals. It installs nothing on the host and starts no service.
set -e
apt-get update -qq >/dev/null
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends systemd shellcheck >/dev/null 2>&1
systemd-analyze --version | head -n 1
shellcheck --version | sed -n 2p
useradd --system mediguard
printf '#!/bin/sh\nexit 0\n' >/usr/bin/podman
chmod +x /usr/bin/podman
mkdir -p /etc/mediguard /var/lib/mediguard/replay
cp /src/mediguard.env.example /etc/mediguard/mediguard.env
cp /src/images.env.example /etc/mediguard/images.env
for f in /src/systemd/*; do install -m 0644 "$f" /etc/systemd/system/; done
echo "--- shellcheck"
shellcheck -s sh /src/install.sh /src/container-lint.sh && echo shellcheck-ok
echo "--- systemd-analyze verify"
cd /etc/systemd/system
systemd-analyze verify mediguard-api.service mediguard-worker.service \
    mediguard-forwarder.service mediguard-zeek-replay.service mediguard.target && echo verify-ok
echo "--- install.sh staged"
DESTDIR=/tmp/stage sh /src/install.sh
find /tmp/stage -type f | sort
echo "--- negative: live capture refused"
sed 's/^MEDIGUARD_CAPTURE_MODE=.*/MEDIGUARD_CAPTURE_MODE=live/' /src/mediguard.env.example >/tmp/live.env
if MEDIGUARD_ENV_FILE=/tmp/live.env DESTDIR=/tmp/stage2 sh /src/install.sh; then echo UNEXPECTED; else echo refused-ok; fi
echo "--- negative: tag image refused"
printf 'MEDIGUARD_APP_IMAGE=x/y:latest\nMEDIGUARD_ZEEK_IMAGE=x/z:1\n' >/tmp/img.env
if MEDIGUARD_IMAGES_FILE=/tmp/img.env DESTDIR=/tmp/stage3 sh /src/install.sh; then echo UNEXPECTED; else echo refused-ok; fi
echo "--- negative: secret value refused"
{
    cat /src/mediguard.env.example
    echo 'DB_PASSWORD=not-a-real-secret'
} >/tmp/sec.env
if MEDIGUARD_ENV_FILE=/tmp/sec.env DESTDIR=/tmp/stage4 sh /src/install.sh; then echo UNEXPECTED; else echo refused-ok; fi

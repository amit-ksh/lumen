FROM zeek/zeek:9.0.1@sha256:524cb0ce29f26a6a954fb9c357a8f92b95812476d8240f0ece26617ace249dd0
USER 0:0
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends --only-upgrade \
        apt=3.0.4 \
        libapt-pkg7.0=3.0.4 \
        python3-git=3.1.44-1+deb13u1 \
        tzdata=2026f-0+deb13u1 \
        zlib1g=1:1.3.dfsg+really1.3.1-1+deb13u1 \
    && dpkg --audit \
    && /usr/local/zeek/bin/zeek --version \
    && rm -rf /var/lib/apt/lists/*
USER 65532:65532
WORKDIR /tmp

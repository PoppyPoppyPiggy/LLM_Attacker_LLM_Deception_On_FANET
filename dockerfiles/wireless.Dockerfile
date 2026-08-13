# OLSR sidecar + namespace tooling for the virtual 802.11 plane (A-23). `make wireless-image`
#
# WHY MULTI-STAGE, AND WHY THE BUILDER AND RUNTIME ARE THE SAME DISTRIBUTION
# Earlier revisions bind-mounted an olsrd built on the Kali host into a container, and the
# image had to be chosen to match that host's glibc:
#
#   alpine        musl                -> could not run the binary at all
#   ubuntu:22.04  glibc 2.35          -> ran olsrd (needs 2.34), not wmediumd (needs 2.38)
#   ubuntu:24.04  glibc 2.39          -> ran both, but ships no libconfig11
#   kali-rolling  the build host       -> worked, by matching a moving target
#
# All four are the same mistake: the binary's ABI requirement was an accident of whichever
# machine compiled it, and "it runs" was a coincidence a base-image bump could undo. Here the
# builder and the runtime are the SAME Debian release, so the ABI question is answered by
# construction rather than by luck, and nothing is mounted in from the host.
#
# THE SOURCE IS PINNED BY FULL COMMIT HASH, not a tag or a branch: a tag can move and a branch
# certainly will, and a routing daemon that silently changes version between runs makes every
# route measurement incomparable to the previous one.
#
# `-std=gnu11` is not a workaround for an olsrd defect. olsrd is C99-era code whose own
# safeguard reads `#if !defined bool`; under a C23 default (gcc 15 on the Kali host) bool is a
# KEYWORD rather than a stdbool.h macro, so the safeguard fires and the build stops with
# "You have no C99-like boolean types". Debian bookworm's gcc 12 defaults to gnu17 and does not
# hit it, but the flag is kept so the build does not depend on which default the base image
# happens to carry. olsrd supports it directly (Makefile.inc: CFLAGS += $(EXTRA_CFLAGS)), so no
# upstream source is patched.
#
# The runtime is NOT privileged. Sidecars share a target container's network namespace and get
# NET_ADMIN + NET_RAW only — enough to configure a radio and capture on it, and nothing else.

FROM debian:bookworm-slim AS builder
ARG OLSRD_COMMIT=3653c47b88653be6c5dcf9e8ce3a5efbb69684a4
ARG OLSRD_REPO=https://github.com/OLSR/olsrd
ARG WMEDIUMD_COMMIT=717e5d7fcc23eecbc8e32bd897a8fd4b1e3ba640
ARG WMEDIUMD_REPO=https://github.com/bcopeland/wmediumd
RUN apt-get -q update \
 && DEBIAN_FRONTEND=noninteractive apt-get -q install -y --no-install-recommends \
      git ca-certificates build-essential bison flex pkg-config \
      libnl-3-dev libnl-genl-3-dev libconfig-dev \
 && rm -rf /var/lib/apt/lists/*
RUN git clone "$OLSRD_REPO" /src/olsrd \
 && cd /src/olsrd \
 && git checkout "$OLSRD_COMMIT" \
 && git rev-parse HEAD > /src/olsrd-commit.txt \
 && make EXTRA_CFLAGS="-std=gnu11" \
 && test -x /src/olsrd/olsrd
# wmediumd is built here for the same reason olsrd is. Bind-mounting the Kali-built binary
# into this image failed at run time with `libconfig.so.11: cannot open shared object file`:
# Kali ships libconfig11, bookworm ships libconfig9. Compiling against the runtime's own
# libraries makes the ABI question disappear instead of being rediscovered per base image.
RUN git clone "$WMEDIUMD_REPO" /src/wmediumd \
 && cd /src/wmediumd \
 && git checkout "$WMEDIUMD_COMMIT" \
 && git rev-parse HEAD > /src/wmediumd-commit.txt \
 && make \
 && test -x /src/wmediumd/wmediumd/wmediumd

FROM debian:bookworm-slim
RUN apt-get -q update \
 && DEBIAN_FRONTEND=noninteractive apt-get -q install -y --no-install-recommends \
      iw iproute2 tcpdump iputils-ping libnl-3-200 libnl-genl-3-200 libconfig9 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /src/olsrd/olsrd /usr/local/bin/olsrd
COPY --from=builder /src/olsrd-commit.txt /etc/olsrd-commit.txt
COPY --from=builder /src/wmediumd/wmediumd/wmediumd /usr/local/bin/wmediumd
COPY --from=builder /src/wmediumd-commit.txt /etc/wmediumd-commit.txt
# Recorded in the image so a result can name the routing daemon it was produced with.
LABEL org.honeydrone.olsrd_commit="3653c47b88653be6c5dcf9e8ce3a5efbb69684a4"
LABEL org.honeydrone.olsrd_build="make EXTRA_CFLAGS=-std=gnu11"
LABEL org.honeydrone.wmediumd_commit="717e5d7fcc23eecbc8e32bd897a8fd4b1e3ba640"
LABEL org.honeydrone.base="debian:bookworm-slim"

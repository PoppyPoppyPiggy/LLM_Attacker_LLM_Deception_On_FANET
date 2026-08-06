# Reproducible packet-capture image for M1 A-03 pcap taps.  Build: make capture-image
# tcpdump is used ONLY to read/write pcap inside a target container's netns
# (docker run --net=container:<pod> --privileged honeydrone/capture:tcpdump tcpdump ...).
# Pinned alpine tag for reproducibility (VALIDITY §2-3). apk needs build-time egress.
FROM alpine:3.20
RUN apk add --no-cache tcpdump

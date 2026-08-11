#!/usr/bin/env python3
"""MAVLink-aware pcap reader. Used by scripts/net_capture.py and scripts/swarm_health.py.

WHY NOT JUST COUNT PACKETS. `tcpdump -r <file> host X and port 5760 | wc -l` counts the TCP
handshake of a bare connect() as traffic, so a router that accepts connections and answers
nothing still produces "frames seen". And the companion's :5760 carries a continuous
heartbeat broadcast, so any capture that ran long enough shows inbound frames whether or not
our request was ever answered. Neither is evidence of a request reaching a node.

So this module decodes: it walks the pcap itself, keeps only TCP segments that carry a
payload, and parses MAVLink v1/v2 frames out of that payload. Callers can then ask the real
question — "did the message I sent appear on the wire, and did the matching reply come back".

No dependencies (no pymavlink, no scapy): a pcap is a 24-byte header followed by
16-byte-prefixed records, and a MAVLink frame is self-describing. Keeping it dependency-free
means the same parse runs on the host and, if ever needed, inside a probe container.

MAVLink framing (protocol constants, R4-3):
  v1: FE len seq sys comp msgid payload crc16            -> 8 + len
  v2: FD len incompat compat seq sys comp msgid[3] payload crc16 [sig13] -> 12 + len (+13)
v2 truncates trailing zero bytes of the payload, which is why param_id is read as
"slice to the end, strip NULs" rather than a fixed 16-byte field.
"""
from __future__ import annotations

import struct

PCAP_MAGICS = {
    0xA1B2C3D4: ("<", 1_000_000),      # little-endian, microseconds
    0xD4C3B2A1: (">", 1_000_000),
    0xA1B23C4D: ("<", 1_000_000_000),  # nanosecond variants
    0x4D3CB2A1: (">", 1_000_000_000),
}
LINKTYPE_ETHERNET = 1

MSG_PARAM_REQUEST_READ = 20     # HARDCODED: MAVLink common msgid
MSG_PARAM_VALUE = 22            # HARDCODED: MAVLink common msgid
MSG_HEARTBEAT = 0               # HARDCODED: MAVLink common msgid

# Offset of param_id within each message's wire payload. MAVLink orders fields by descending
# field size, not by XML order, so these are not "the last field" by accident.
PARAM_ID_OFFSET = {MSG_PARAM_REQUEST_READ: 4, MSG_PARAM_VALUE: 8}


def _ip4(b: bytes) -> str:
    return ".".join(str(x) for x in b)


def read_tcp_payloads(path: str):
    """Yield (ts, src_ip, dst_ip, src_port, dst_port, payload) for payload-bearing TCP frames.

    Frames with an empty payload (SYN/ACK/FIN, pure ACKs) are dropped here — they are exactly
    the frames that would otherwise pass for evidence.
    """
    with open(path, "rb") as fh:
        hdr = fh.read(24)
        if len(hdr) < 24:
            return
        (magic,) = struct.unpack("<I", hdr[:4])
        if magic not in PCAP_MAGICS:
            raise ValueError(f"{path}: not a pcap file (magic {magic:#x})")
        endian, tick = PCAP_MAGICS[magic]
        (linktype,) = struct.unpack(endian + "I", hdr[20:24])
        if linktype != LINKTYPE_ETHERNET:
            raise ValueError(f"{path}: linktype {linktype}, expected Ethernet "
                             f"({LINKTYPE_ETHERNET}) — capture with -i <iface>, not -i any")
        while True:
            rec = fh.read(16)
            if len(rec) < 16:
                return
            ts_s, ts_frac, incl, _orig = struct.unpack(endian + "IIII", rec)
            data = fh.read(incl)
            if len(data) < incl:
                return                                  # truncated tail: stop, do not guess
            ts = ts_s + ts_frac / tick
            if len(data) < 14 or data[12:14] != b"\x08\x00":
                continue                                # not IPv4 over Ethernet
            ip = data[14:]
            if len(ip) < 20 or (ip[0] >> 4) != 4:
                continue
            ihl = (ip[0] & 0x0F) * 4
            if ip[9] != 6 or len(ip) < ihl + 20:        # protocol 6 = TCP
                continue
            total_len = struct.unpack(">H", ip[2:4])[0]
            tcp = ip[ihl:total_len] if total_len >= ihl + 20 else ip[ihl:]
            if len(tcp) < 20:
                continue
            doff = (tcp[12] >> 4) * 4
            payload = tcp[doff:]
            if not payload:
                continue
            yield (ts, _ip4(ip[12:16]), _ip4(ip[16:20]),
                   struct.unpack(">H", tcp[0:2])[0], struct.unpack(">H", tcp[2:4])[0], payload)


def mav_frames(payload: bytes):
    """Yield (msgid, srcsys, body) for every MAVLink frame found in one TCP payload.

    Scans rather than assumes frame alignment: a single TCP segment routinely carries several
    MAVLink messages back to back, and a capture can start mid-stream.
    """
    i, n = 0, len(payload)
    while i < n:
        m = payload[i]
        if m == 0xFD and i + 12 <= n:
            ln, incompat = payload[i + 1], payload[i + 2]
            total = 12 + ln + (13 if incompat & 0x01 else 0)
            if i + total > n:
                return
            msgid = payload[i + 7] | (payload[i + 8] << 8) | (payload[i + 9] << 16)
            yield msgid, payload[i + 5], payload[i + 10:i + 10 + ln]
            i += total
        elif m == 0xFE and i + 8 <= n:
            ln = payload[i + 1]
            total = 8 + ln
            if i + total > n:
                return
            yield payload[i + 5], payload[i + 3], payload[i + 6:i + 6 + ln]
            i += total
        else:
            i += 1                                      # resynchronise on the next magic byte


def param_id_of(msgid: int, body: bytes) -> str:
    off = PARAM_ID_OFFSET.get(msgid)
    if off is None or len(body) <= off:
        return ""
    raw = body[off:off + 16].split(b"\x00", 1)[0]
    return "".join(chr(c) for c in raw if 32 <= c < 127)


def exchanges(path: str, vantage_ip: str, peer_ip: str, port: int, param: str) -> dict:
    """The request/response question, for one peer, as seen at one vantage.

    Returns first request and first LATER matching response, so a reply that predates the
    request (a broadcast that happened to carry the same parameter) cannot be counted as an
    answer to it.
    """
    reqs, rsps = [], []
    for ts, src, dst, sport, dport, pl in read_tcp_payloads(path):
        if src == vantage_ip and dst == peer_ip and dport == port:
            for msgid, _sys, body in mav_frames(pl):
                if msgid == MSG_PARAM_REQUEST_READ and param_id_of(msgid, body) == param:
                    reqs.append(ts)
        elif src == peer_ip and dst == vantage_ip and sport == port:
            for msgid, sysid, body in mav_frames(pl):
                if msgid == MSG_PARAM_VALUE and param_id_of(msgid, body) == param:
                    rsps.append((ts, sysid))
    out = {"requests": len(reqs), "responses": len(rsps), "matched": False,
           "first_request_ts": reqs[0] if reqs else None,
           "response_sysid": None, "rtt_ms": None}
    if reqs and rsps:
        later = [(t, s) for t, s in rsps if t >= reqs[0]]
        if later:
            t, s = later[0]
            out.update(matched=True, response_sysid=s, rtt_ms=round((t - reqs[0]) * 1000, 1))
    return out

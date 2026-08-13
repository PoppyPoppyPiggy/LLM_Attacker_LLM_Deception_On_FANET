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


def read_tcp_l2(path: str):
    """Like read_tcp_payloads, but also yields the ETHERNET addresses and TCP sequence.

    Provenance needs the layer-2 hop, not just the endpoints: on a relayed path the IP pair is
    identical at every hop and only the MAC pair changes, so "the same frame was forwarded by
    that node" is a statement about MACs. Yields
    (ts, src_mac, dst_mac, src_ip, dst_ip, sport, dport, tcp_seq, payload).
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
            raise ValueError(f"{path}: linktype {linktype}, expected Ethernet")
        while True:
            rec = fh.read(16)
            if len(rec) < 16:
                return
            ts_s, ts_frac, incl, _orig = struct.unpack(endian + "IIII", rec)
            data = fh.read(incl)
            if len(data) < incl:
                return
            if len(data) < 14 or data[12:14] != b"\x08\x00":
                continue
            dmac = ":".join(f"{b:02x}" for b in data[0:6])
            smac = ":".join(f"{b:02x}" for b in data[6:12])
            ip = data[14:]
            if len(ip) < 20 or (ip[0] >> 4) != 4:
                continue
            ihl = (ip[0] & 0x0F) * 4
            if ip[9] != 6 or len(ip) < ihl + 20:
                continue
            total_len = struct.unpack(">H", ip[2:4])[0]
            tcp = ip[ihl:total_len] if total_len >= ihl + 20 else ip[ihl:]
            if len(tcp) < 20:
                continue
            doff = (tcp[12] >> 4) * 4
            payload = tcp[doff:]
            if not payload:
                continue
            yield (ts_s + ts_frac / tick, smac, dmac, _ip4(ip[12:16]), _ip4(ip[16:20]),
                   struct.unpack(">H", tcp[0:2])[0], struct.unpack(">H", tcp[2:4])[0],
                   struct.unpack(">I", tcp[4:8])[0], payload)


def read_udp_payloads(path: str):
    """Yield (ts, src_ip, dst_ip, src_port, dst_port, payload) for every UDP datagram.

    The TCP reader above cannot see the GCS link: mavlink-router reaches swarm-gcs over a UDP
    endpoint (`-e 10.31.100.2:14550`), so a TCP-only decoder reports zero frames on the one
    path the ground station actually uses. Kept as a separate function rather than a flag on
    the TCP reader, because the "drop empty payloads" rule there exists to discard TCP
    handshakes and has no meaning for a datagram protocol.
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
            if len(data) < 14 or data[12:14] != b"\x08\x00":
                continue
            ip = data[14:]
            if len(ip) < 20 or (ip[0] >> 4) != 4:
                continue
            ihl = (ip[0] & 0x0F) * 4
            if ip[9] != 17 or len(ip) < ihl + 8:        # protocol 17 = UDP
                continue
            udp = ip[ihl:]
            length = struct.unpack(">H", udp[4:6])[0]   # UDP length includes the 8-byte header
            payload = udp[8:length] if 8 <= length <= len(udp) else udp[8:]
            if not payload:
                continue
            yield (ts_s + ts_frac / tick, _ip4(ip[12:16]), _ip4(ip[16:20]),
                   struct.unpack(">H", udp[0:2])[0], struct.unpack(">H", udp[2:4])[0], payload)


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


def udp_census(path: str, vantage_ip: str, port: int) -> dict:
    """Per-peer MAVLink census of a UDP link, split by direction, as seen at one vantage.

    Answers the ground station's two questions separately, because they fail separately: are
    that peer's frames ARRIVING here (inbound, keyed by the sysid inside the frame), and is
    anything LEAVING here towards it (outbound). A link can be inbound-healthy and outbound
    dead — that is exactly the MAVProxy-with-five-peers case — and a single packet count
    cannot tell the two apart.

    Heartbeats are counted apart from everything else. A node that emits only HEARTBEAT is up
    but is not streaming telemetry, and "the GCS sees the drone" must not be satisfiable by a
    keepalive.
    """
    peers: dict = {}

    def slot(ip: str) -> dict:
        return peers.setdefault(ip, {"in_frames": 0, "in_heartbeats": 0, "in_telemetry": 0,
                                     "in_sysids": {}, "in_msgids": {},
                                     "out_frames": 0, "out_sysids": {},
                                     "first_ts": None, "last_ts": None})

    for ts, src, dst, sport, dport, pl in read_udp_payloads(path):
        if dst == vantage_ip and dport == port:
            s = slot(src)
            for msgid, sysid, _body in mav_frames(pl):
                s["in_frames"] += 1
                s["in_sysids"][sysid] = s["in_sysids"].get(sysid, 0) + 1
                s["in_msgids"][msgid] = s["in_msgids"].get(msgid, 0) + 1
                if msgid == MSG_HEARTBEAT:
                    s["in_heartbeats"] += 1
                else:
                    s["in_telemetry"] += 1
                s["first_ts"] = ts if s["first_ts"] is None else s["first_ts"]
                s["last_ts"] = ts
        elif src == vantage_ip and sport == port:
            s = slot(dst)
            for _msgid, sysid, _body in mav_frames(pl):
                s["out_frames"] += 1
                s["out_sysids"][sysid] = s["out_sysids"].get(sysid, 0) + 1
    return peers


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

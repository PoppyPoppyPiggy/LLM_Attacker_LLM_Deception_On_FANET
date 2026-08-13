#!/usr/bin/env python3
"""MAVProxy telemetry-log sampling by OFFSET, never by copying the file. `make tlog-sample`

/mav.tlog inside swarm-gcs is 1.7 GB and is the study's primary telemetry artifact. Three
rules follow from that, and they are the whole design of this module:

  * NEVER modify, delete or truncate it. Nothing here opens it for writing.
  * NEVER copy or parse the whole thing. A measurement that costs 1.7 GB of I/O will be run
    less often than it should be, and one that copies the artifact creates a second copy that
    can drift from it.
  * Sample by BYTE OFFSET. Record where the window started, where it ended, and the hash OF
    THE WINDOW — so a result can be traced back into the original file, and re-extracting the
    same offsets can be shown to yield the same bytes.

WHAT A SEGMENT IS
MAVProxy's tlog is a flat sequence of (8-byte big-endian microsecond timestamp, one MAVLink
frame). There is no index and no record alignment guarantee at an arbitrary offset, so a
window that starts mid-frame is resynchronised the way any MAVLink reader does it — scan for
the next magic byte and validate the length. Frames lost to that resync are counted and
reported rather than hidden: a census that silently drops its first few frames would
understate exactly the rate it is being used to measure.

WHY RATES AND NOT TOTALS
The question this answers is "did MAVProxy keep receiving what it was receiving before" —
before and after QGroundControl joins on a different link. Totals over different window
lengths cannot answer that; per-second rates per sysid can.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import struct
import subprocess
import sys
import time

import fanet_probe as fp

from honeydrone import environment as env

TLOG = "/mav.tlog"                 # HARDCODED: MAVProxy's own path inside the GCS container
MSG_HEARTBEAT = 0                  # HARDCODED: MAVLink common msgid
MSG_GLOBAL_POSITION_INT = 33       # HARDCODED: MAVLink common msgid
GCS_SYSID = 255                    # HARDCODED: ground-station identity


def gcs() -> str:
    return env.gcs_container()


def size() -> int:
    r = fp.sh.docker(["exec", gcs(), "stat", "-c", "%s", TLOG])
    return int(r.stdout.strip())


def extract(start: int, end: int) -> bytes:
    """Read [start, end) out of the container's tlog without touching the file itself.

    `dd skip=... count=...` with a 1-byte block size would be pathologically slow over a
    gigabyte offset, so the skip is done in whole blocks and the remainder trimmed here.
    """
    if end <= start:
        return b""
    bs = 4096
    skip_blocks, lead = divmod(start, bs)
    length = end - start
    count = (lead + length + bs - 1) // bs
    r = subprocess.run(
        ["bash", str(fp.REPO / "scripts/dockerw.sh"), "exec", gcs(),
         "dd", f"if={TLOG}", f"bs={bs}", f"skip={skip_blocks}", f"count={count}",
         "status=none"],
        capture_output=True, timeout=300)
    return r.stdout[lead:lead + length]


def census(seg: bytes) -> dict:
    """Per-sysid frame counts out of one window, with the resync cost reported."""
    per = collections.defaultdict(collections.Counter)
    i, frames, resync, first_ts, last_ts = 0, 0, 0, None, None
    n = len(seg)
    while i < n - 9:
        magic = seg[i + 8:i + 9]
        if magic == b"\xfd":
            ln = seg[i + 9]
            total = 8 + 12 + ln
        elif magic == b"\xfe":
            ln = seg[i + 9]
            total = 8 + 8 + ln
        else:
            i += 1
            resync += 1
            continue
        if i + total > n:
            break
        ts = struct.unpack(">Q", seg[i:i + 8])[0]
        body = seg[i + 8:i + total]
        if magic == b"\xfd":
            sysid = body[5]
            msgid = body[7] | (body[8] << 8) | (body[9] << 16)
        else:
            sysid = body[3]
            msgid = body[5]
        per[sysid][msgid] += 1
        frames += 1
        if 1_500_000_000_000_000 < ts < 2_000_000_000_000_000:
            first_ts = first_ts if first_ts is not None else ts
            last_ts = ts
        i += total
    span = (last_ts - first_ts) / 1e6 if (first_ts and last_ts and last_ts > first_ts) else None
    return {"frames": frames, "resync_bytes": resync, "span_s": span,
            "first_ts_us": first_ts, "last_ts_us": last_ts,
            "per_sysid": {int(s): dict(c) for s, c in per.items()}}


def summarise(c: dict, wall_s: float) -> dict:
    """Aircraft-only view: the sysids that matter, their rates, and whether position flows."""
    aircraft = {s: v for s, v in c["per_sysid"].items() if 1 <= s <= 250}
    out = {}
    for s, msgs in sorted(aircraft.items()):
        total = sum(msgs.values())
        out[s] = {"frames": total,
                  "frames_per_s": round(total / wall_s, 1) if wall_s else None,
                  "heartbeat": msgs.get(MSG_HEARTBEAT, 0),
                  "global_position_int": msgs.get(MSG_GLOBAL_POSITION_INT, 0),
                  "gpi_per_s": round(msgs.get(MSG_GLOBAL_POSITION_INT, 0) / wall_s, 1)
                  if wall_s else None}
    return out


def sample(window_s: float, label: str) -> dict:
    """One measurement window. Returns offsets, hash and per-sysid rates."""
    t0, o0 = time.time(), size()
    time.sleep(window_s)
    t1, o1 = time.time(), size()
    seg = extract(o0, o1)
    c = census(seg)
    wall = t1 - t0
    return {"label": label, "ts": fp.now_iso(), "wall_s": round(wall, 2),
            "offset_start": o0, "offset_end": o1, "bytes": o1 - o0,
            "bytes_per_s": round((o1 - o0) / wall, 1) if wall else None,
            "segment_sha256": hashlib.sha256(seg).hexdigest(),
            "segment_len_read": len(seg),
            "file": TLOG, "container": gcs(),
            "census": {"frames": c["frames"], "resync_bytes": c["resync_bytes"],
                       "span_s": c["span_s"]},
            "aircraft": summarise(c, wall),
            "gcs_sysid_frames": sum(c["per_sysid"].get(GCS_SYSID, {}).values())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--label", default="sample")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    s = sample(args.seconds, args.label)
    st = fp.stamp()
    ev = fp.write_evidence(f"tlog-{args.label}-{st}", s)

    if not args.quiet:
        print(f"tlog sample '{s['label']}'  container={s['container']}  file={s['file']}")
        print(f"  window {s['wall_s']}s   offsets [{s['offset_start']}, {s['offset_end']}) "
              f"= {s['bytes']} bytes ({s['bytes_per_s']} B/s)")
        print(f"  segment sha256={s['segment_sha256'][:32]}...  "
              f"read={s['segment_len_read']} bytes  resync={s['census']['resync_bytes']}")
        print(f"  aircraft sysids: {sorted(s['aircraft'])}")
        for sid, a in s["aircraft"].items():
            print(f"    sysid {sid}: {a['frames']:>6} frames ({a['frames_per_s']}/s)  "
                  f"HEARTBEAT={a['heartbeat']}  GLOBAL_POSITION_INT={a['global_position_int']} "
                  f"({a['gpi_per_s']}/s)")
        print(f"  frames from sysid {GCS_SYSID} (the ground station itself): "
              f"{s['gcs_sysid_frames']}")
        print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
        print(f"RESULT=TLOG-SAMPLE:{'OK' if s['aircraft'] else 'NO_AIRCRAFT'}")
    else:
        print(json.dumps(s))
    return 0 if s["aircraft"] else 1


if __name__ == "__main__":
    sys.exit(main())

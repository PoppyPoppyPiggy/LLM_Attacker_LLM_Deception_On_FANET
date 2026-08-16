"""Value signal (hub lure) — integration. VALIDITY GATE: recon-only, real forwarding unchanged.

Skipped unless HD_INTEGRATION=1. Seeds the honeydrone's UdpDestination table to look like a
command/relay hub and asserts (a) GET /telemetry/udp-destinations reflects it (recon changed),
(b) the honeydrone's REAL telemetry to the shared receiver is UNCHANGED (the running router
forwards per its conf file, not this table), and (c) the schema stays [{ip,port}] (parity).
Run:  HD_INTEGRATION=1 python -m pytest -q tests/integration/test_value_signal_recon_only.py
"""
import json
import os
import subprocess
import time

import pytest

from honeydrone.deception_assets import value_signal
from honeydrone.groundtruth import groundtruth

pytestmark = pytest.mark.skipif(
    os.environ.get("HD_INTEGRATION") != "1", reason="real-DVD integration")


def _hd():
    gt = groundtruth.build()
    ip, m = next((ip, m) for ip, m in gt.items() if m["role"] == "honeydrone")
    peers = [x for x in gt if x != ip]
    return m["pod"], m["sysid"], peers


def _sysid_rate(sysid, seconds=2):
    prog = ("import os,time,collections,json\n"
            "from pymavlink import mavutil\n"
            "m=mavutil.mavlink_connection('udpin:0.0.0.0:14560');t=time.time();c=collections.Counter()\n"
            "while time.time()-t<%d:\n"
            "    x=m.recv_match(blocking=True,timeout=2)\n"
            "    if x:c[x.get_srcSystem()]+=1\n"
            "print(json.dumps({str(k):v for k,v in c.items()}))" % seconds)
    r = subprocess.run(["docker", "exec", "-i", "swarm-gcs", "python3", "-"], input=prog,
                       capture_output=True, text=True, timeout=seconds + 15)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            return json.loads(line).get(str(sysid), 0)
    return 0


def test_hub_seed_is_recon_only():
    pod, sysid, peers = _hd()
    dests = value_signal.hub_destinations(peers)
    pre_rate = _sysid_rate(sysid)
    assert pre_rate > 0, "honeydrone must be telemetering before the test"
    try:
        value_signal.seed(pod, dests)
        # (a) recon reflects the hub
        body = subprocess.run(["docker", "exec", pod + "-companion", "curl", "-s",
                               "http://127.0.0.1:3000/telemetry/udp-destinations"],
                              capture_output=True, text=True, timeout=10).stdout
        served = json.loads(body)
        assert all(set(d.keys()) == {"ip", "port"} for d in served)     # schema parity
        assert any(d["ip"] == peers[0] for d in served)                 # hub peer present
        # (b) real forwarding UNCHANGED
        time.sleep(1)
        post_rate = _sysid_rate(sysid)
        assert post_rate > 0 and abs(post_rate - pre_rate) <= max(20, pre_rate * 0.3)
    finally:
        value_signal.clear(pod, dests)

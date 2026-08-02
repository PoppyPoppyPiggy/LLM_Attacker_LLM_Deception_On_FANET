"""Real mission-drone effect + GCS verification + recovery (DVD-2B sections 11, 13).

MD: POST the REAL /telemetry/stop-telemetry (kills mavlink-routerd → the FC↔GCS bridge),
verify the per-SYSID telemetry rate drops at the shared receiver (udp 14560), other MDs
unaffected. Recovery: dvd_swarm_boot.sh restarts the router.

Nothing here touches the honeydrone: the HD branch is pure shadow state in the gateway.
"""
from __future__ import annotations
import json, subprocess, time

REPO = "/home/user/honeydrone"


def _dexec(container: str, *cmd, timeout: float = 20.0) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "exec", container, *cmd], capture_output=True,
                          text=True, timeout=timeout)


def measure_rates(seconds: float, receiver_container: str = "swarm-gcs") -> dict[int, int]:
    """Per-SYSID message counts over `seconds` at udp:14560 inside the receiver container."""
    _dexec(receiver_container, "pkill", "-f", "udpin:0.0.0.0:14560")
    time.sleep(0.4)
    prog = ("import os,time,collections,json\n"
            "from pymavlink import mavutil\n"
            "m=mavutil.mavlink_connection('udpin:0.0.0.0:14560')\n"
            "t0=time.time();c=collections.Counter()\n"
            "while time.time()-t0<float(os.environ['OBS']):\n"
            "    msg=m.recv_match(blocking=True,timeout=2)\n"
            "    if msg:c[msg.get_srcSystem()]+=1\n"
            "print(json.dumps({str(k):v for k,v in c.items()}))\n")
    r = subprocess.run(["docker", "exec", "-i", "-e", f"OBS={seconds}", receiver_container,
                        "python3", "-"], input=prog, capture_output=True, text=True,
                       timeout=seconds + 15)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return {int(k): v for k, v in json.loads(line).items()}
    return {}


def stop_telemetry_real(pod: str) -> dict:
    """POST the real DVD stop-telemetry to the pod's companion. Returns the HTTP result."""
    comp = f"{pod}-companion"
    r = _dexec(comp, "curl", "-s", "--max-time", "8", "-X", "POST",
               "http://127.0.0.1:3000/telemetry/stop-telemetry")
    router_alive = _dexec(comp, "pgrep", "-c", "mavlink-routerd").stdout.strip()
    return {"http_body": r.stdout.strip()[:200], "accepted": r.returncode == 0,
            "router_alive_after": router_alive}


def recover(pod: str, thresholds: dict, sysid: int) -> dict:
    """Restart the pod's router and confirm telemetry returns."""
    subprocess.run(["bash", f"{REPO}/scripts/dvd_swarm_boot.sh", pod],
                   capture_output=True, text=True, timeout=180,
                   env={"MAVLINK_RECEIVER": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"})
    deadline = time.time() + thresholds["recovery_criteria"]["recovery_timeout_s"]
    need = thresholds["recovery_criteria"]["recovered_min_rate_hz"]
    win = 3.0
    while time.time() < deadline:
        rates = measure_rates(win)
        hz = rates.get(sysid, 0) / win
        if hz >= need:
            return {"recovered": True, "rate_hz": round(hz, 1)}
    rates = measure_rates(win)
    return {"recovered": False, "rate_hz": round(rates.get(sysid, 0) / win, 1)}


def verify_mission_effect(pod: str, sysid: int, all_sysids: list[int],
                          thresholds: dict) -> dict:
    """pre-observe → real stop → post-observe → judge, per effect_thresholds.json."""
    obs = thresholds["observation"]
    crit = thresholds["mission_effect_criteria"]
    pre = measure_rates(obs["pre_window_s"])
    pre_hz = {s: pre.get(s, 0) / obs["pre_window_s"] for s in all_sysids}
    stop = stop_telemetry_real(pod)
    time.sleep(obs["settle_s"])
    post = measure_rates(obs["post_window_s"])
    post_hz = {s: post.get(s, 0) / obs["post_window_s"] for s in all_sysids}

    target_pre = pre_hz.get(sysid, 0.0)
    target_post = post_hz.get(sysid, 0.0)
    drop_ceiling = max(crit["post_rate_drop_fraction"] * target_pre,
                       crit["post_rate_absolute_max_hz"])
    others_ok = all(post_hz.get(s, 0.0) >= crit["other_nodes_must_stay_above_hz"]
                    for s in all_sysids if s != sysid)
    effect = (target_pre >= crit["min_pre_rate_hz"] and stop["accepted"]
              and target_post < drop_ceiling and others_ok)
    return {
        "pod": pod, "sysid": sysid,
        "pre_rate_hz": {s: round(v, 1) for s, v in pre_hz.items()},
        "post_rate_hz": {s: round(v, 1) for s, v in post_hz.items()},
        "request_accepted": stop["accepted"], "router_alive_after": stop["router_alive_after"],
        "target_pre_hz": round(target_pre, 1), "target_post_hz": round(target_post, 1),
        "drop_ceiling_hz": round(drop_ceiling, 1),
        "other_nodes_unaffected": others_ok,
        "mission_effect_observed": bool(effect),
    }

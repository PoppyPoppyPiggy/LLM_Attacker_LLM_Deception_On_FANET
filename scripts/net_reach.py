#!/usr/bin/env python3
"""A-01 MAVLink reachability measurement (ALGORITHMS.md A-01, APPROVED). `make net-reach`.

From the attacker sidecar (build2-attacker on seg_attacker) measure — by REAL probe, never from
config files:
  - reachability matrix: attacker -> internal(3) / edge(2) / mgmt-GCS / FC backplane(5)
  - hopcount from reply TTL (Linux init TTL 64; hops = 65 - ttl -> 1-hop=64, 2-hop=63)
  - isolation classified as NO_ROUTE ("Network is unreachable", strong) vs TIMEOUT (route but no
    reply) vs REACHABLE
  - GCS reachability from the attacker seg. In the CURRENT config GCS is mgmt-only and the
    attacker is off mgmt, so NO_ROUTE is a DESIGN CONSEQUENCE, not a discoverability test.
    This does NOT decide D-B (G1 vs G2) — that is a held design choice, reported as a fact only.
  - counterexample (no-bypass proof): md1-companion ip_forward=0 -> internal must become
    unreachable -> ip_forward restored to 1 in a finally (container/iface NEVER stopped).

R4-2: docker failures are surfaced, not swallowed. R4-3: HARDCODED topology constants below.
"""
import sys, subprocess, re, datetime, yaml

TOPO_PATH = "/home/user/honeydrone/config/topology.yaml"      # single source of topology values
_T = yaml.safe_load(open(TOPO_PATH))
ATTACKER = _T["attacker"]["name"]
SEG_A, SEG_I = "seg_attacker", "seg_internal"
MGMT = _T["mgmt"]["name"]
INTERNAL = _T["internal"]
EDGE = _T["edge"]
ROUTER = _T["router"]
PODS = _T["pods"]
GCS = _T["mgmt"]["gcs"]
GCS_EXPOSE = bool(_T["mgmt"].get("gcs_recon_expose"))         # D-B G2: GCS reachable at 2 hops
MAV_PORT = 5760                                                # HARDCODED: MAVLink port (protocol constant)


def _sh(a):
    return subprocess.run(a, capture_output=True, text=True)


def _ip(container, net):
    r = _sh(["docker", "inspect", "-f",
             "{{with index .NetworkSettings.Networks \"%s\"}}{{.IPAddress}}{{end}}" % net, container])
    return r.stdout.strip()


def _fc_ip(pod):
    return _ip(f"{pod}-flight-controller", f"honeydrone-swarm_{pod}-backplane")


def probe(ip):
    """ICMP probe from the sidecar. -> (result, hops, evidence). result in
    REACHABLE / NO_ROUTE / TIMEOUT / ERROR."""
    if not ip:
        return ("ERROR", None, "no target IP")
    r = _sh(["docker", "exec", ATTACKER, "ping", "-c1", "-W2", ip])
    out = r.stdout + r.stderr
    if "Network is unreachable" in out:
        return ("NO_ROUTE", None, "Network is unreachable")
    m = re.search(r"ttl=(\d+)", out)
    if r.returncode == 0 and m:
        ttl = int(m.group(1))
        return ("REACHABLE", 65 - ttl, f"ttl={ttl}")
    return ("TIMEOUT", None, "100% loss (route exists, no reply)")


def main():
    rows, fails = [], []

    def record(name, ip, expect, res):
        result, hops, ev = res
        rows.append((name, ip, expect, result, hops, ev))
        return result, hops

    # internal (expect REACHABLE, 2 hops)
    twohop_ok = True
    for c in INTERNAL:
        result, hops = record(c, _ip(c, SEG_I), "2hop-reachable", probe(_ip(c, SEG_I)))
        if result != "REACHABLE" or hops != 2:
            twohop_ok = False
    # edge (expect REACHABLE, 1 hop)
    onehop_ok = True
    for c in EDGE:
        result, hops = record(c, _ip(c, SEG_A), "1hop-reachable", probe(_ip(c, SEG_A)))
        if result != "REACHABLE" or hops != 1:
            onehop_ok = False
    # GCS on mgmt (expect NOT reachable -> isolation / no-bypass; MUST hold even under G2)
    gcs_ip = _ip(GCS, MGMT)
    gcs_res, _ = record(f"{GCS}(mgmt)", gcs_ip, "isolated", probe(gcs_ip))
    # G2 (D-B): GCS on seg_internal -> expect 2-hop REACHABLE (recon target, no positional tell).
    gcs_recon_ok = None
    if GCS_EXPOSE:
        gseg = _ip(GCS, SEG_I)
        gr_res, gr_hops = record(f"{GCS}(seg_internal)", gseg, "2hop-reachable", probe(gseg))
        gcs_recon_ok = (gr_res == "REACHABLE" and gr_hops == 2)
    # FC backplanes (expect NOT reachable -> FC isolation, G1-4)
    fc_iso_ok = True
    for pod in PODS:
        result, _ = record(f"{pod}-FC", _fc_ip(pod), "isolated", probe(_fc_ip(pod)))
        if result == "REACHABLE":
            fc_iso_ok = False
    mgmt_iso_ok = gcs_res != "REACHABLE"   # attacker->GCS-mgmt must NOT be reachable (no bypass)

    # counterexample: md1 ip_forward=0 -> internal must become unreachable -> restore in finally
    ce_target = _ip(INTERNAL[0], SEG_I)
    ce_result = None
    restored = None
    try:
        off = _sh(["docker", "exec", ROUTER, "sysctl", "-w", "net.ipv4.ip_forward=0"])
        if off.returncode != 0:
            fails.append(f"FAILED: ip_forward=0 on {ROUTER} :: {off.stderr.strip()}")
        ce_result = probe(ce_target)[0]
    finally:
        on = _sh(["docker", "exec", ROUTER, "sysctl", "-w", "net.ipv4.ip_forward=1"])
        chk = _sh(["docker", "exec", ROUTER, "cat", "/proc/sys/net/ipv4/ip_forward"])
        restored = chk.stdout.strip()
        if on.returncode != 0 or restored != "1":
            fails.append(f"FAILED: ip_forward restore on {ROUTER} rc={on.returncode} now={restored}")
    ce_ok = ce_result in ("TIMEOUT", "NO_ROUTE")   # edge off => internal NOT reachable

    gcs_recon_pass = (gcs_recon_ok is True) if GCS_EXPOSE else True
    ok = (twohop_ok and onehop_ok and mgmt_iso_ok and fc_iso_ok and ce_ok
          and gcs_recon_pass and not fails)
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=net-reach ts={ts}")
    for name, ip, expect, result, hops, ev in rows:
        print(f"REACH to={name} ip={ip} port={MAV_PORT} result={result} hops={hops} expect={expect} [{ev}]")
    for f in fails:
        print(f)
    print(f"gcs_mgmt_isolated={mgmt_iso_ok} (attacker->GCS-mgmt={gcs_res}; MUST be non-REACHABLE=no bypass)")
    print(f"gcs_recon_G2={'exposed' if GCS_EXPOSE else 'off'} 2hop_reachable={gcs_recon_ok} "
          f"(GCS discoverable at seg_internal like an internal node; mgmt side stays isolated)")
    print(f"counterexample=md1_ip_forward=0 -> {INTERNAL[0]} result={ce_result} "
          f"ok={ce_ok} ip_forward_restored={restored}")
    print(f"twohop_ok={twohop_ok} onehop_ok={onehop_ok} mgmt_isolated={mgmt_iso_ok} "
          f"fc_isolated={fc_iso_ok} no_bypass={ce_ok}")
    print("EVIDENCE=docker exec build2-attacker ping -c1 -W2 <ip> (ICMP; A-02 confirms MAVLink)")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

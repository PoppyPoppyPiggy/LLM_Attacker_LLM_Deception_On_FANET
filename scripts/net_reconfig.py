#!/usr/bin/env python3
"""A2-lite static 2-hop reconfiguration (DESIGN §6-2 D-A/D-C, APPROVED).

Builds real IP hops WITHOUT compose down / container or FC restart — only docker network
create/connect + `docker exec sysctl/ip route` on companions (never FC, never simulator), plus
the attacker sidecar on seg_attacker.

Topology built:
  seg_attacker  10.31.240.0/24 : attacker sidecar + edge companions (md1, hd1)
  seg_internal  10.31.241.0/24 : edge companions (md1, hd1) + internal companions (md2,md3,md4)
  bootstrap-mgmt 10.31.250.0/24 : UNCHANGED (attacker never attached; internal stays for setup/verify)
  mdN-backplane                 : UNCHANGED (FC isolation)

md1-companion is the active 2-hop router (ip_forward=1, the via-gateway). hd1-companion is ALSO on
both segments (structural symmetry = tell prevention) and gets ip_forward=1 too. Attacker->internal
is therefore 2 hops via the edge router. The attacker sidecar is created HERE on seg_attacker (NOT
on mgmt, D-C) with a route to seg_internal via the router — so A-01 has its route at measure time
(not deferred to the WIP network_executor).

RESTART PERSISTENCE: sysctl + ip route live inside companion containers. `make reset` / `make boot`
do NOT restart the companion container (they pkill arducopter on the FC and re-exec routerd), so
the reconfig SURVIVES reset/boot. It is lost only on a full companion container recreate (guarded,
not part of the workflow) -> reapply with `make net-reconfig`.

apply    : create segs, connect companions, ip_forward=1 on edges, install routes, place sidecar
deconfig : reverse (remove sidecar, routes, ip_forward, disconnect, remove segs). `make net-restore`
           is the generic membership safety-net if deconfig cannot complete.

Every mutating command is returncode-checked; any failure -> FAILED: <cmd> <stderr> + non-zero
exit (R4-2). HARDCODED constants below are the approved topology (R4-3).
"""
import sys, subprocess, datetime, yaml

TOPO_PATH = "/home/user/honeydrone/config/topology.yaml"   # single source of topology values
_T = yaml.safe_load(open(TOPO_PATH))
_SEG = _T["segments"]
SEG_A, SUB_A, INT_A = "seg_attacker", _SEG["seg_attacker"]["subnet"], _SEG["seg_attacker"]["internal"]
SEG_I, SUB_I, INT_I = "seg_internal", _SEG["seg_internal"]["subnet"], _SEG["seg_internal"]["internal"]
MGMT = _T["mgmt"]["name"]                            # attacker must NEVER be on this (D-C)
EDGE = _T["edge"]                                    # edge = md1 + hd1 (tell prevention)
ROUTER = _T["router"]                                # active 2-hop router
INTERNAL = _T["internal"]
ATTACKER = _T["attacker"]["name"]
ATTACKER_IMAGE = _T["attacker"]["image"]
GCS = _T["mgmt"]["gcs"]
GCS_EXPOSE = bool(_T["mgmt"].get("gcs_recon_expose"))       # D-B G2: GCS reachable as recon target


def _sh(a):
    return subprocess.run(a, capture_output=True, text=True)


def _ip_on(container, net):
    r = _sh(["docker", "inspect", "-f",
             "{{with index .NetworkSettings.Networks \"%s\"}}{{.IPAddress}}{{end}}" % net,
             container])
    return r.stdout.strip()


def _on_net(container, net):
    return _ip_on(container, net) != ""


def _exists(name):
    return _sh(["docker", "ps", "-q", "-f", f"name=^{name}$"]).stdout.strip() != ""


def do_apply():
    acted, fails = [], []

    def run(a, label):
        r = _sh(a)
        if r.returncode != 0:
            fails.append(f"FAILED: {' '.join(a)} :: {r.stderr.strip()}"); return False
        acted.append(label); return True

    # 1) create segments (idempotent). --internal is REQUIRED: non-internal user bridges hit
    #    docker's DOCKER-ISOLATION drop for inter-bridge forwarding (proven by the 2026-08-05
    #    factorial: internal=no FAIL, internal:true PASS). internal nets have no external egress
    #    -> fine here (attacker only probes MAVLink); a future attacker LLM call to host Ollama
    #    will need extra_hosts host.docker.internal:host-gateway (M3 concern, not M1).
    for net, sub, internal in ((SEG_A, SUB_A, INT_A), (SEG_I, SUB_I, INT_I)):
        if _sh(["docker", "network", "inspect", net]).returncode != 0:
            args = ["docker", "network", "create", "--subnet", sub, net]
            if internal:
                args.insert(3, "--internal")
            run(args, f"create {net} {sub} (internal={internal})")
    # 2) connect edges to BOTH segs, internals to seg_internal only (idempotent)
    for c in EDGE:
        for net in (SEG_A, SEG_I):
            if not _on_net(c, net):
                run(["docker", "network", "connect", net, c], f"connect {c}->{net}")
    for c in INTERNAL:
        if not _on_net(c, SEG_I):
            run(["docker", "network", "connect", SEG_I, c], f"connect {c}->{SEG_I}")
    # 3) ip_forward=1 on edge companions (router capability)
    for c in EDGE:
        run(["docker", "exec", c, "sysctl", "-w", "net.ipv4.ip_forward=1"], f"ip_forward=1 {c}")
    # 4) routes: internal <-> attacker segment via the router container (both directions).
    r_a, r_i = _ip_on(ROUTER, SEG_A), _ip_on(ROUTER, SEG_I)
    if not r_a or not r_i:
        fails.append(f"FAILED: router {ROUTER} missing seg IP (a={r_a!r} i={r_i!r})")
    else:
        # 4a) internal companions: return route to seg_attacker via router's seg_internal IP
        for c in INTERNAL:
            _sh(["docker", "exec", c, "ip", "route", "del", SUB_A])   # idempotent pre-clean
            run(["docker", "exec", c, "ip", "route", "add", SUB_A, "via", r_i],
                f"route {c}: {SUB_A} via {r_i}")
        # 5) attacker sidecar on seg_attacker ONLY (never mgmt, D-C) + forward route to seg_internal
        if not _exists(ATTACKER):
            # clear any STOPPED same-name container first (docker ps -q lists only RUNNING);
            # otherwise `docker run --name` fails with a name conflict.
            _sh(["docker", "rm", "-f", ATTACKER])
            run(["docker", "run", "-d", "--name", ATTACKER, "--network", SEG_A, "--privileged",
                 "--entrypoint", "sleep", ATTACKER_IMAGE, "infinity"], f"run {ATTACKER} on {SEG_A}")
        elif not _on_net(ATTACKER, SEG_A):
            run(["docker", "network", "connect", SEG_A, ATTACKER], f"connect {ATTACKER}->{SEG_A}")
        if _on_net(ATTACKER, MGMT):
            run(["docker", "network", "disconnect", MGMT, ATTACKER],
                f"disconnect {ATTACKER}<-mgmt (D-C: attacker never on mgmt)")
        _sh(["docker", "exec", ATTACKER, "ip", "route", "del", SUB_I])   # idempotent pre-clean
        run(["docker", "exec", ATTACKER, "ip", "route", "add", SUB_I, "via", r_a],
            f"route {ATTACKER}: {SUB_I} via {r_a}")

        # 6) G2 (D-B): expose GCS on seg_internal as a RECON target — discoverable at 2 hops like an
        #    internal node (no positional tell). GCS ip_forward=0 so it NEVER bridges attacker->mgmt;
        #    isolation (attacker->mgmt NO_ROUTE) must still hold, verified by net-reach.
        if GCS_EXPOSE:
            if not _on_net(GCS, SEG_I):
                run(["docker", "network", "connect", SEG_I, GCS], f"connect {GCS}->{SEG_I} (G2 recon)")
            run(["docker", "exec", GCS, "sysctl", "-w", "net.ipv4.ip_forward=0"],
                f"ip_forward=0 {GCS} (no bypass)")
            _sh(["docker", "exec", GCS, "ip", "route", "del", SUB_A])   # idempotent pre-clean
            run(["docker", "exec", GCS, "ip", "route", "add", SUB_A, "via", r_i],
                f"route {GCS}: {SUB_A} via {r_i}")

    ok = not fails
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=net-reconfig-apply ts={ts}")
    for a in acted:
        print(f"ACTION={a}")
    for f in fails:
        print(f)
    print(f"router={ROUTER} seg_attacker_ip={r_a} seg_internal_ip={r_i}")
    print("PERSIST=survives make reset/boot (companion not restarted); reapply after container recreate")
    print(f"actions={len(acted)} failures={len(fails)}")
    print("EVIDENCE=docker network inspect seg_attacker seg_internal")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


def deconfig():
    acted, fails = [], []

    def run(a, label, hard=True):
        r = _sh(a)
        if r.returncode != 0 and hard:
            fails.append(f"FAILED: {' '.join(a)} :: {r.stderr.strip()}"); return False
        if r.returncode == 0:
            acted.append(label)
        return r.returncode == 0

    # remove sidecar first (it sits on seg_attacker, blocks its removal)
    if _exists(ATTACKER):
        run(["docker", "rm", "-f", ATTACKER], f"rm {ATTACKER}")
    # routes + ip_forward off (best-effort del; hard on ip_forward)
    for c in INTERNAL:
        run(["docker", "exec", c, "ip", "route", "del", SUB_A], f"route del {c} {SUB_A}", hard=False)
    for c in EDGE:
        run(["docker", "exec", c, "sysctl", "-w", "net.ipv4.ip_forward=0"], f"ip_forward=0 {c}")
    # disconnect memberships
    for c in INTERNAL:
        if _on_net(c, SEG_I):
            run(["docker", "network", "disconnect", SEG_I, c], f"disconnect {c}<-{SEG_I}")
    # G2 GCS cleanup: drop its return route + detach from seg_internal (mgmt membership kept)
    if GCS_EXPOSE:
        run(["docker", "exec", GCS, "ip", "route", "del", SUB_A], f"route del {GCS} {SUB_A}", hard=False)
        if _on_net(GCS, SEG_I):
            run(["docker", "network", "disconnect", SEG_I, GCS], f"disconnect {GCS}<-{SEG_I}")
    for c in EDGE:
        for net in (SEG_A, SEG_I):
            if _on_net(c, net):
                run(["docker", "network", "disconnect", net, c], f"disconnect {c}<-{net}")
    # remove segments
    for net in (SEG_A, SEG_I):
        if _sh(["docker", "network", "inspect", net]).returncode == 0:
            run(["docker", "network", "rm", net], f"rm {net}")
    ok = not fails
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=net-reconfig-deconfig ts={ts}")
    for a in acted:
        print(f"ACTION={a}")
    for f in fails:
        print(f)
    print(f"actions={len(acted)} failures={len(fails)}")
    print("EVIDENCE=docker network ls | grep seg_")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"apply": do_apply, "deconfig": deconfig}.get(mode)
    if fn is None:
        print("usage: net_reconfig.py {apply|deconfig}"); sys.exit(2)
    fn()

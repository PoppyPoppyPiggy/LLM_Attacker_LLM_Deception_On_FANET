#!/usr/bin/env python3
"""Network rollback tooling for M1 (D-A/D-B/D-C reconfig safety, MILESTONES G1-11).

Docker-network reconfig is the hardest-to-reverse change in this project (a wrong FC touch
once killed SITL). This captures the CURRENT topology as a baseline and restores to it using
ONLY `docker network connect/disconnect/create/rm` on running containers — never `docker
compose down`, never a container restart, never an FC touch. FC backplane membership is part
of the baseline and is only ever RE-connected, never disconnected during restore.

Modes:
  snapshot  -> write BASELINE (container network memberships + subnets) to config/net_baseline.json
  restore   -> reconcile the live topology back to the baseline (additive/reversible ops only)
  verify    -> compare live topology to baseline; R3 VERIFY block, RESULT=PASS iff identical

Every mutating docker command is returncode-checked; any failure prints FAILED: <cmd> <stderr>
and exits non-zero (R4-2: never swallow a failure and report success).

HARDCODED: paths below are project constants (R4-3).
"""
import sys, json, subprocess, datetime

from _paths import NET_BASELINE_JSON as BASELINE   # tracked canonical baseline
IGNORE_NETS = {"bridge", "host", "none"}                      # docker defaults, not part of topology


def _sh(args):
    return subprocess.run(args, capture_output=True, text=True)


def _containers():
    r = _sh(["docker", "ps", "--format", "{{.Names}}"])
    return sorted(n for n in r.stdout.split() if n)


def _container_nets(name):
    r = _sh(["docker", "inspect", "-f", "{{json .NetworkSettings.Networks}}", name])
    try:
        nets = json.loads(r.stdout or "{}")
    except (json.JSONDecodeError, TypeError) as e:
        # This snapshot is what `net-restore` puts the environment back to. An empty dict here
        # is a VALID state ("attached to nothing"), so returning {} on a parse failure would
        # bake "detach everything" into the baseline and net-restore would act on it.
        raise RuntimeError(
            f"FAILED: cannot parse networks for {name}: {e}; raw={r.stdout!r} "
            f"stderr={r.stderr.strip()!r}"
        ) from e
    return {net: (info or {}).get("IPAddress", "") for net, info in nets.items()
            if net not in IGNORE_NETS}


def _net_subnet(net):
    r = _sh(["docker", "network", "inspect", "-f",
             "{{range .IPAM.Config}}{{.Subnet}}{{end}}", net])
    return r.stdout.strip()


def _live():
    containers, nets = {}, set()
    for c in _containers():
        cn = _container_nets(c)
        containers[c] = cn
        nets.update(cn.keys())
    subnets = {n: _net_subnet(n) for n in sorted(nets)}
    return {"containers": containers, "subnets": subnets}


def _match(live, base):
    """True iff every baseline container carries exactly its baseline networks (no missing,
    no non-baseline extras)."""
    for c, nets in base["containers"].items():
        if set(live["containers"].get(c, {})) != set(nets):
            return False
    for c, nets in live["containers"].items():
        if c in base["containers"] and set(nets) - set(base["containers"][c]):
            return False
    return True


def _diff(live, base):
    missing, extra = [], []
    for c, nets in base["containers"].items():
        cur = live["containers"].get(c, {})
        for net in nets:
            if net not in cur:
                missing.append((c, net, nets[net]))
        for net in cur:
            if net not in nets:
                extra.append((c, net))
    return missing, extra


def snapshot():
    live = _live()
    live["captured_ts"] = datetime.datetime.now().isoformat(timespec="seconds")
    with open(BASELINE, "w") as f:
        json.dump(live, f, indent=2, sort_keys=True)
    print(f"VERIFY target=net-snapshot ts={live['captured_ts']}")
    print(f"baseline={BASELINE}")
    print(f"containers={len(live['containers'])} networks={len(live['subnets'])}")
    print(f"EVIDENCE={BASELINE}")
    print("RESULT=PASS")


def restore():
    base = json.load(open(BASELINE))
    live = _live()
    missing, extra = _diff(live, base)
    acted, failures = [], []

    def run(args, label):
        r = _sh(args)
        if r.returncode != 0:
            failures.append(f"FAILED: {' '.join(args)} :: {r.stderr.strip()}")
            return False
        acted.append(label)
        return True

    # 1) disconnect memberships NOT in the baseline (reconfig's added segments).
    #    FC backplane is in the baseline, so it can never appear here -> FC is never disconnected.
    for c, net in extra:
        run(["docker", "network", "disconnect", "-f", net, c], f"disconnect {c}<-{net}")

    # 2) recreate any baseline network now missing, then reconnect the baseline membership.
    for c, net, ip in missing:
        if _sh(["docker", "network", "inspect", net]).returncode != 0:
            sub = base["subnets"].get(net, "")
            args = ["docker", "network", "create", net] + (["--subnet", sub] if sub else [])
            run(args, f"create {net} {sub}")
        if ip:
            r = _sh(["docker", "network", "connect", "--ip", ip, net, c])
            if r.returncode == 0:
                acted.append(f"connect {c}->{net} ({ip})")
            else:
                run(["docker", "network", "connect", net, c], f"connect {c}->{net} (ipam)")
        else:
            run(["docker", "network", "connect", net, c], f"connect {c}->{net}")

    # 3) remove networks entirely absent from the baseline (now container-free after step 1).
    for net in sorted(set(live["subnets"]) - set(base["subnets"])):
        run(["docker", "network", "rm", net], f"rm {net}")

    ok = (not failures) and _match(_live(), base)
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"VERIFY target=net-restore ts={ts}")
    for a in acted:
        print(f"ACTION={a}")
    for fl in failures:
        print(fl)
    print(f"actions={len(acted)} failures={len(failures)} restored_to_baseline={ok}")
    print(f"EVIDENCE={BASELINE}")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


def verify():
    base = json.load(open(BASELINE))
    live = _live()
    missing, extra = _diff(live, base)
    ok = _match(live, base)
    print(f"VERIFY target=net-verify ts={datetime.datetime.now().isoformat(timespec='seconds')}")
    for c, net, _ in missing:
        print(f"MISSING={c}:{net}")
    for c, net in extra:
        print(f"EXTRA={c}:{net}")
    print(f"missing={len(missing)} extra={len(extra)} matches_baseline={ok}")
    print(f"EVIDENCE={BASELINE}")
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"snapshot": snapshot, "restore": restore, "verify": verify}.get(mode)
    if fn is None:
        print("usage: net_snapshot.py {snapshot|restore|verify}")
        sys.exit(2)
    fn()

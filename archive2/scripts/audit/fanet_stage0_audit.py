#!/usr/bin/env python3
"""FANET-0 §2,§4,§5,§6,§7,§8 — static audit. READ-ONLY, no simulation runs.

Emits, under results/fanet_stage0/:
  fanet_baseline_manifest.json    §2  frozen hashes + toolchain
  fanet_traffic_semantics.csv     §5  message-type semantics + count ladder
  fanet_barrier_audit.csv         §6  ready-barrier counters
  fanet_radio_model_inventory.csv §7  radio/MAC/routing settings + evidence class
  fanet_node_parity.csv           §4  per-node radio/MAC/routing parity
  fanet_topology_audit.csv        §8  STATIC connectivity over the measurement window

Nothing here writes outside results/fanet_stage0/.
"""
import os, re, csv, json, math, glob, hashlib, subprocess, collections, itertools

REPO = "/home/user/honeydrone"
OUT = f"{REPO}/results/fanet_stage0"
FANET = f"{REPO}/simulators/omnetpp/fanet"
INI = f"{FANET}/omnetpp.ini"
NED = f"{FANET}/ned/FanetT3Network.ned"


def sh(*a, cwd=REPO):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True).stdout.strip()


def sha(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None


# ---------------------------------------------------------------- §2 manifest
FROZEN = [
    "src/fanet_honeydrone/mission_agent.py",
    "src/fanet_honeydrone/mission_plane.py",
    "scripts/mission_metrics.py",                 # spec said src/…; it lives in scripts/
    "scripts/mission_agents_run.sh",
    "scripts/mission_build_log.py",
    "scripts/mission_omnet_adapter.py",
    "scripts/mission_replay_pilot.sh",
    "scripts/mission_network_validate.py",
    "scripts/fanet_measure.sh",
    "config/mission_nodes.json",
    "simulators/omnetpp/fanet/ned/FanetT3Network.ned",
    "simulators/omnetpp/fanet/omnetpp.ini",
    "simulators/omnetpp/fanet/retired_n_series/dynamic.retired.ini",
    "simulators/omnetpp/fanet/retired_n_series/lab_scientific.retired.ini",
    "results/omnet_mission_schedule.csv",
    "results/omnet_input_manifest.json",
    "results/real_mission_log.csv",
]
MISSING_EXPECTED = ["src/fanet_honeydrone/mission_metrics.py"]


def manifest():
    dirty = sh("git", "status", "--porcelain")
    dirty_files = [ln[3:] for ln in dirty.splitlines()]
    audit_created = [f for f in dirty_files
                     if f.startswith(("results/fanet_stage0/", "scripts/audit/"))]
    pre_existing = [f for f in dirty_files if f not in audit_created]
    files = {}
    for rel in FROZEN:
        p = os.path.join(REPO, rel)
        files[rel] = {"sha256": sha(p),
                      "bytes": os.path.getsize(p) if os.path.exists(p) else None,
                      "tracked": rel in sh("git", "ls-files").split(),
                      "exists": os.path.exists(p)}
    for rel in MISSING_EXPECTED:
        files[rel] = {"sha256": None, "bytes": None, "tracked": False, "exists": False,
                      "note": "listed in the FANET-0 spec but absent; the module is at "
                              "scripts/mission_metrics.py"}
    imgs = {}
    for name in ("n1ckaleks/damn-vulnerable-drone-simulator-lite:latest",
                 "n1ckaleks/damn-vulnerable-drone-flight-controller-lite:latest",
                 "n1ckaleks/damn-vulnerable-drone-companion-computer-lite:latest",
                 "n1ckaleks/damn-vulnerable-drone-ground-control-station-lite:latest",
                 "python:3.11-slim"):
        d = sh("docker", "image", "inspect", name, "--format", "{{.Id}}")
        r = sh("docker", "image", "inspect", name, "--format",
               "{{index .RepoDigests 0}}")
        imgs[name] = {"image_id": d or None, "repo_digest": r or None}
    adapter_ver = None
    m = re.search(r'ADAPTER_VERSION\s*=\s*"([^"]+)"',
                  open(f"{REPO}/scripts/mission_omnet_adapter.py").read())
    if m:
        adapter_ver = m.group(1)
    man = {
        "stage": "FANET-0",
        "git": {"head": sh("git", "rev-parse", "HEAD"),
                "head_short": sh("git", "rev-parse", "--short", "HEAD"),
                "branch": sh("git", "rev-parse", "--abbrev-ref", "HEAD"),
                "dirty_pre_existing": sorted(pre_existing),
                "dirty_created_by_this_audit": sorted(audit_created)},
        "toolchain": {
            "omnetpp": sh("bash", "-lc",
                          "grep -m1 OMNETPP_VERSION /home/user/omnetpp-6.0.3/Version "
                          "2>/dev/null || cat /home/user/omnetpp-6.0.3/Version") or "6.0.3",
            "inet": (open("/home/user/inet4.5/Version").read().strip()
                     if os.path.exists("/home/user/inet4.5/Version") else "inet4.5 (dir)"),
            "compiler": sh("bash", "-lc", "g++ --version | head -1"),
            "python": sh("bash", "-lc", "python3 --version"),
            "docker": sh("bash", "-lc", "docker --version"),
        },
        "adapter_version": adapter_ver,
        "docker_images": imgs,
        "frozen_files": files,
    }
    json.dump(man, open(f"{OUT}/fanet_baseline_manifest.json", "w"), indent=2)
    print(f"[§2] manifest: HEAD={man['git']['head_short']} branch={man['git']['branch']} "
          f"pre-existing dirty={len(pre_existing)} audit-created={len(audit_created)}")
    return man


# ------------------------------------------------------- §5 traffic semantics
def traffic():
    log = f"{REPO}/results/real_mission_log.csv"
    sched = f"{REPO}/results/omnet_mission_schedule.csv"
    sends = [json.loads(l) for l in open(f"{REPO}/results/docker_mission_send.jsonl")]
    recvs = [json.loads(l) for l in open(f"{REPO}/results/docker_mission_receive.jsonl")]
    offered = list(csv.DictReader(open(log)))
    sch = list(csv.DictReader(open(sched)))
    cfg = json.load(open(f"{REPO}/config/mission_nodes.json"))
    n_nodes = len(cfg["nodes"])
    peers = n_nodes - 1

    rows = []
    for t in ("heartbeat", "position_summary", "neighbor_status", "mission_phase"):
        sub = [r for r in offered if r["message_type"] == t]
        if not sub:
            continue
        times = sorted(float(r["relative_send_time_ms"]) for r in sub)
        sizes = [int(r["serialized_size_bytes"]) for r in sub]
        srcs = sorted({r["source_node"] for r in sub})
        # inter-arrival per (src) logical round
        rounds = collections.defaultdict(set)
        for r in sub:
            rounds[r["source_node"]].add(r["sequence"])
        logical = sum(len(v) for v in rounds.values())
        ia = []
        for s in srcs:
            ts = sorted({round(float(r["relative_send_time_ms"]), 1)
                         for r in sub if r["source_node"] == s})
            ia += [round(b - a, 1) for a, b in zip(ts, ts[1:])]
        rows.append({
            "message_type": t,
            "source_node": ",".join(srcs),
            "destination_semantics": ("leader->all peers (unicast fan-out)"
                                      if t == "mission_phase"
                                      else "each node->all peers (unicast fan-out)"),
            "broadcast_or_unicast": "logical broadcast, sent as N-1 unicast datagrams",
            "logical_messages": logical,
            "offered_datagrams": len(sub),
            "expansion_factor": round(len(sub) / max(1, logical), 3),
            "payload_size_bytes_min": min(sizes), "payload_size_bytes_max": max(sizes),
            "first_timestamp_ms": round(times[0], 3),
            "last_timestamp_ms": round(times[-1], 3),
            "interarrival_ms_median": (sorted(ia)[len(ia) // 2] if ia else ""),
            "interarrival_ms_min": (min(ia) if ia else ""),
            "interarrival_ms_max": (max(ia) if ia else ""),
        })
    with open(f"{OUT}/fanet_traffic_semantics.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # count ladder — each level is a DIFFERENT quantity
    startup_end = max(min(float(r["relative_send_time_ms"]) for r in sends
                          if r["source_node"] == n)
                      for n in {r["source_node"] for r in sends})
    ladder = [
        ("logical_messages", sum(r["logical_messages"] for r in rows),
         "one per (source, message_type, sequence) — what the agent decided to say"),
        ("udp_datagrams_sent", len(sends),
         "sendto() calls; one per (logical message x peer). Includes the startup window."),
        ("application_offered", len(offered),
         "datagrams after the startup window is excluded — the OMNeT input"),
        ("adapter_accepted", len(sch), "rows the fail-closed adapter admitted"),
        ("omnet_packet_sent", len(sch),
         "one single-fire UdpBasicApp per accepted row (1:1 by construction)"),
        ("docker_delivered", len({r["message_id"] for r in recvs
                                  if r.get("schema_valid")}),
         "distinct message_ids that arrived on the Docker plane (NOT an OMNeT quantity)"),
    ]
    with open(f"{OUT}/fanet_count_ladder.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["level", "count", "meaning"])
        for a, b, c in ladder:
            w.writerow([a, b, c])
    print(f"[§5] traffic: {len(rows)} message types; ladder "
          f"logical={ladder[0][1]} datagrams={ladder[1][1]} offered={ladder[2][1]} "
          f"accepted={ladder[3][1]}  expansion=x{peers} (peers)")
    return rows, ladder, startup_end


# ------------------------------------------------------------- §6 barrier
def barrier():
    rows = []
    for tag, d in (("ready_barrier=1", f"{REPO}/results/agent_logs"),
                   ("ready_barrier=0", f"{REPO}/results/agent_logs_nobarrier")):
        if not os.path.isdir(d):
            continue
        sends, recvs = [], []
        for fp in sorted(glob.glob(f"{d}/send_*.jsonl")):
            sends += [json.loads(l) for l in open(fp)]
        for fp in sorted(glob.glob(f"{d}/recv_*.jsonl")):
            recvs += [json.loads(l) for l in open(fp)]
        bars = [json.load(open(fp)) for fp in sorted(glob.glob(f"{d}/barrier_*.json"))]
        first = {}
        for r in sends:
            n = r["source_node"]
            first[n] = min(first.get(n, 1e18), r["relative_send_time_ms"])
        startup_end = max(first.values())
        startup = [r for r in sends if r["relative_send_time_ms"] < startup_end]
        offered = [r for r in sends if r["relative_send_time_ms"] >= startup_end]
        sent_by_id = {r["message_id"]: r for r in sends}
        ok = [r for r in recvs if r.get("schema_valid")]
        by_id = collections.defaultdict(list)
        for r in ok:
            by_id[r["message_id"]].append(r)
        startup_ids = {r["message_id"] for r in startup}
        hash_bad = sum(1 for mid, rl in by_id.items()
                       if mid in sent_by_id
                       and rl[0].get("payload_hash") != sent_by_id[mid].get("payload_hash"))
        delivered = len({mid for mid in by_id if mid in sent_by_id
                         and mid not in startup_ids})
        epochs = {b["mission_epoch_ns"] for b in bars}
        rows.append({
            "run": tag,
            "nodes_bound": len(bars),
            "barrier_enabled": bars[0]["barrier_enabled"] if bars else "",
            "barrier_ok_all": all(b["barrier_ok"] for b in bars) if bars else "",
            "barrier_failed": sum(1 for b in bars if not b["barrier_ok"]),
            "distinct_epochs": len(epochs),
            "epoch_agreed": len(epochs) == 1,
            "peers_seen_min": min((len(b["peer_ready_ns"]) for b in bars), default=0),
            "node_start_skew_ms": round(max(first.values()) - min(first.values()), 1),
            "raw_send_records": len(sends),
            "application_offered": len(offered),
            "docker_delivered": delivered,
            "startup_excluded": len(startup),
            "invalid": sum(1 for r in recvs if not r.get("schema_valid")),
            "duplicate": sum(1 for r in ok if r.get("duplicate")),
            "payload_hash_mismatch": hash_bad,
            "control_ready_in_logs": sum(1 for r in sends + recvs
                                         if r.get("message_class") == "CONTROL"),
        })
    with open(f"{OUT}/fanet_barrier_audit.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)
    for r in rows:
        print(f"[§6] {r['run']}: epoch_agreed={r['epoch_agreed']} "
              f"skew={r['node_start_skew_ms']}ms offered={r['application_offered']} "
              f"delivered={r['docker_delivered']} startup_excluded={r['startup_excluded']} "
              f"invalid={r['invalid']} dup={r['duplicate']} "
              f"hash_mismatch={r['payload_hash_mismatch']} CONTROL_in_logs="
              f"{r['control_ready_in_logs']}")
    return rows


# --------------------------------------------------------- §7 radio inventory
def radio():
    ini = open(INI).read()

    def g(pat, default="ABSENT"):
        m = re.search(pat, ini, re.M)
        return m.group(1).strip() if m else default

    items = [
        ("radio model", g(r'^\*\*\.wlan\[\*\]\.radio\.typename\s*=\s*"([^"]+)"'),
         "VALIDATION_ONLY", "UnitDiskRadio: reception is a boolean function of distance"),
        ("network interface", g(r'^\*\*\.wlan\[\*\]\.typename\s*=\s*"([^"]+)"'),
         "VALIDATION_ONLY", "AckingWirelessInterface is INET's validation interface"),
        ("propagation model", "ABSENT (UnitDiskRadio has none)", "VALIDATION_ONLY",
         "no propagation model is instantiated"),
        ("path-loss model", "ABSENT", "VALIDATION_ONLY",
         "no path loss; range is a hard threshold"),
        ("receiver model", "UnitDiskReceiver (implied)", "VALIDATION_ONLY",
         "distance threshold, not sensitivity"),
        ("interference model",
         f'ignoreInterference={g(r"^\*\*\.wlan\[\*\]\.radio\.receiver\.ignoreInterference\s*=\s*(\S+)")}, '
         f'interferenceRange={g(r"^\*\*\.wlan\[\*\]\.radio\.transmitter\.interferenceRange\s*=\s*(\S+)")}',
         "VALIDATION_ONLY", "interference is explicitly disabled"),
        ("MAC model", "AckingMac (from AckingWirelessInterface)", "VALIDATION_ONLY",
         "trivial MAC; not 802.11 DCF"),
        ("CSMA/CA / contention", "ABSENT", "VALIDATION_ONLY",
         "AckingMac performs no carrier sense and no backoff"),
        ("ACK", "useAck default (true)", "VALIDATION_ONLY",
         "not set in the ini; INET AckingMac default"),
        ("retransmission", "ABSENT", "VALIDATION_ONLY",
         "AckingMac has no retry; an ACK timeout drops the frame"),
        ("bitrate", g(r'^\*\*\.wlan\[\*\]\.bitrate\s*=\s*(\S+)'), "PROJECT_ASSUMPTION",
         "2 Mbps is not justified against any UAV radio in the repo"),
        ("MAC header length", g(r'^\*\*\.wlan\[\*\]\.mac\.headerLength\s*=\s*(\S+)'),
         "PROJECT_ASSUMPTION", "chosen value, no citation"),
        ("transmission power", "ABSENT (UnitDiskRadio has no power)", "VALIDATION_ONLY",
         "no transmit power exists in this radio"),
        ("receiver sensitivity", "ABSENT (no SNIR)", "VALIDATION_ONLY",
         "reception is threshold-based"),
        ("communication range",
         g(r'^\*\*\.wlan\[\*\]\.radio\.transmitter\.communicationRange\s*=\s*(\S+)'),
         "PROJECT_ASSUMPTION", "250 m chosen to realise the intended T3 adjacency"),
        ("carrier frequency", "ABSENT", "VALIDATION_ONLY", "no PHY frequency in UnitDisk"),
        ("queue type", "default (DropTailQueue via AckingWirelessInterface)", "UNKNOWN",
         "not set in the ini; INET default applies"),
        ("queue length", "not configured", "UNKNOWN",
         "measured max 10 packets, timeavg 0.013 — never near a limit"),
        ("routing protocol", "AODV (AodvRouter in the NED)", "LITERATURE_SUPPORTED",
         "AODV is a standard MANET protocol; parameters left at INET defaults"),
        ("route timeout", "INET AODV defaults (not overridden)", "PROJECT_ASSUMPTION",
         "activeRouteTimeout etc. never set in the ini"),
        ("mobility model", g(r'^\*\.\*\.mobility\.typename\s*=\s*"([^"]+)"'),
         "PROJECT_ASSUMPTION", "static formation after the N-series retirement"),
        ("simulation area",
         f'{g(r"constraintAreaMaxX\s*=\s*(\S+)")} x {g(r"constraintAreaMaxY\s*=\s*(\S+)")} '
         f'x {g(r"constraintAreaMaxZ\s*=\s*(\S+)")}', "PROJECT_ASSUMPTION",
         "chosen to hold the formation"),
        ("node coordinates", "explicit per node in omnetpp.ini", "PROJECT_ASSUMPTION",
         "hand-placed to realise the T3 diamond"),
        ("simulation time limit (base ini)", g(r'^sim-time-limit\s*=\s*(\S+)'),
         "PROJECT_ASSUMPTION", "replay runners override this"),
        ("warm-up period", "ABSENT (warmup-period not set)", "UNKNOWN",
         "no warm-up is configured; the first packets pay AODV discovery"),
        ("random seed source", f'num-rngs={g(r"^num-rngs\s*=\s*(\S+)")}; '
         f'mobility rng-0={g(r"^\*\*\.mobility\.rng-0\s*=\s*(\S+)")}; '
         f'mac rng-0={g(r"^\*\*\.wlan\[\*\]\.mac\.rng-0\s*=\s*(\S+)")}',
         "PROJECT_ASSUMPTION", "--seed-set on the command line selects the set"),
    ]
    with open(f"{OUT}/fanet_radio_model_inventory.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "configured_value", "evidence_class", "note"])
        for a, b, c, d in items:
            w.writerow([a, b, c, d])
    cnt = collections.Counter(c for _, _, c, _ in items)
    print(f"[§7] radio inventory: {dict(cnt)}")
    return items


# ------------------------------------------------------------ §4 node parity
def parity():
    ini = open(INI).read()
    ned = open(NED).read()
    nodes = ["MD1", "MD2", "MD3", "MD4", "HD1"]
    ned_types = dict(re.findall(r"^\s*(\w+):\s*(\w+)\s*\{", ned, re.M))
    rows = []
    # Section-aware: an override only reaches the replay runs if it is in [General],
    # because the replay configs ([Config VAL] / [Config MISSION-*]) declare no `extends`.
    sections = {}
    cur = "General"
    for ln in ini.splitlines():
        m = re.match(r"^\[Config\s+([^\]]+)\]", ln.strip())
        if m:
            cur = m.group(1); continue
        if ln.strip().startswith("[General]"):
            cur = "General"; continue
        sections.setdefault(cur, []).append(ln.strip())
    for n in nodes:
        over = [ln for ln in sections.get("General", [])
                if re.match(rf"^\*\.{n}\.", ln)
                and not re.match(rf"^\*\.{n}\.mobility\.initial", ln)]
        scoped = {sec: [ln for ln in body if re.match(rf"^\*\.{n}\.", ln)]
                  for sec, body in sections.items() if sec != "General"}
        scoped = {k: v for k, v in scoped.items() if v}
        rows.append({
            "node": n,
            "ned_type": ned_types.get(n, "?"),
            "radio_class": "UnitDiskRadio (global **.wlan[*])",
            "mac_class": "AckingMac (global **.wlan[*])",
            "routing_class": "AODV (AodvRouter)",
            "bitrate": "2Mbps (global)",
            "communication_range": "250m (global)",
            "queue": "INET default (global)",
            "tx_power": "n/a (UnitDiskRadio)",
            "rx_sensitivity": "n/a (UnitDiskRadio)",
            "mobility": "StationaryMobility (global)",
            "general_section_overrides": "; ".join(over) or "none",
            "named_config_overrides_not_inherited_by_replay": json.dumps(scoped),
            "role_leak": "",
        })
    # role leak checks
    schema = f"{REPO}/docs/schemas/fanet_node.schema.json"
    leak = []
    if os.path.exists(schema):
        txt = open(schema).read()
        if "decoy_capable" in txt:
            leak.append("docs/schemas/fanet_node.schema.json declares decoy_capable for HD1")
    for r in rows:
        if r["node"] == "HD1" and leak:
            r["role_leak"] = "; ".join(leak)
    # NED display/position asymmetry is structural, recorded in §8
    with open(f"{OUT}/fanet_node_parity.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)
    for r in rows:
        apps = [x for x in r["general_section_overrides"].split("; ")
                if ".app[" in x or "numApps" in x]
        radio_mac = [x for x in r["general_section_overrides"].split("; ")
                     if any(k in x for k in ("wlan", "radio", "mac", "bitrate",
                                             "mobility.typename", "queue"))]
        print(f"[§4] {r['node']}: radio/MAC overrides in [General] = "
              f"{radio_mac or 'NONE'} | app entries={len(apps)} | "
              f"role_leak={r['role_leak'] or 'none'}")
    return rows


# --------------------------------------------------------------- §8 topology
def topology():
    ini = open(INI).read()
    pos = {}
    for n in ("MD1", "MD2", "MD3", "MD4", "HD1", "GCS", "ATT"):
        x = re.search(rf"^\*\.{n}\.mobility\.initialX\s*=\s*(\d+)m", ini, re.M)
        y = re.search(rf"^\*\.{n}\.mobility\.initialY\s*=\s*(\d+)m", ini, re.M)
        z = re.search(rf"^\*\.{n}\.mobility\.initialZ\s*=\s*(\d+)m", ini, re.M)
        if x and y:
            pos[n] = (int(x.group(1)), int(y.group(1)), int(z.group(1)) if z else 0)
    R = float(re.search(r"communicationRange\s*=\s*(\d+)m", ini).group(1))
    MN = ["MD1", "MD2", "MD3", "MD4", "HD1"]
    adj = {n: set() for n in MN}
    edges = []
    for a, b in itertools.combinations(MN, 2):
        d = math.dist(pos[a], pos[b])
        if d <= R:
            adj[a].add(b); adj[b].add(a); edges.append((a, b, round(d, 1)))

    def hops(s, t):
        seen = {s: 0}; q = [s]
        while q:
            x = q.pop(0)
            for y in adj[x]:
                if y not in seen:
                    seen[y] = seen[x] + 1; q.append(y)
        return seen.get(t, 99)

    H = {(s, t): hops(s, t) for s in MN for t in MN if s != t}
    # connected components
    comp, seen = 0, set()
    for n in MN:
        if n in seen:
            continue
        comp += 1; stack = [n]
        while stack:
            x = stack.pop(); seen.add(x)
            stack += [y for y in adj[x] if y not in seen]
    reach = sum(1 for v in H.values() if v < 99)
    diam = max(v for v in H.values() if v < 99)
    rows = [{
        "condition": "STATIC (mobility = StationaryMobility, no overrides)",
        "window_ms": "whole measurement window — edges are time-invariant",
        "edge_list": " | ".join(f"{a}-{b}({d}m)" for a, b, d in edges),
        "edges_fixed_over_window": True,
        "connected_component_count": comp,
        "isolated_nodes": ",".join(n for n in MN if not adj[n]) or "none",
        "reachable_ordered_pair_ratio": round(reach / len(H), 4),
        "network_diameter_hops": diam,
        "pairs_1hop": sum(1 for v in H.values() if v == 1),
        "pairs_2hop": sum(1 for v in H.values() if v == 2),
        "route_changes_expected": 0,
        "degree": json.dumps({n: len(adj[n]) for n in MN}),
        "central_node": max(MN, key=lambda n: len(adj[n])),
        "structure": "star centred on MD2",
        "hd1_degree": len(adj["HD1"]),
        "hd1_identifiable_by_structure": (
            "PARTIAL — HD1 has degree 1, but so does MD1, so degree alone does not "
            "single it out; HD1 is however 2 hops from MD1/MD3/MD4"),
    }]
    with open(f"{OUT}/fanet_topology_audit.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerow(rows[0])
    print(f"[§8] topology: components={comp} diameter={diam} "
          f"1hop={rows[0]['pairs_1hop']} 2hop={rows[0]['pairs_2hop']} "
          f"degree={rows[0]['degree']}")
    return rows


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    manifest(); traffic(); barrier(); radio(); parity(); topology()
    print(f"\n[done] outputs in {OUT}/")

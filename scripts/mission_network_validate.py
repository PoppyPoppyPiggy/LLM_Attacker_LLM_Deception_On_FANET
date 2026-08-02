#!/usr/bin/env python3
"""Network-condition validation for the measurement-driven mission replay.

VERIFICATION ONLY — it re-runs the EXISTING pipeline (mission_plane.gen-replay + opp_run)
without changing it, and records what the network actually did. It answers:

  * is the loss real network loss, truncation at sim-time-limit, or an extraction artifact?
  * which drop reasons does OMNeT actually report?

The N0..N3 profile comparison this script was written for is RETIRED
(docs/audit/N_SERIES_RETIRED.md); only the STATIC condition is runnable now.

Every run replays the SAME omnet_mission_schedule.csv (same message_ids, sizes, send times)
and the SAME sim-time-limit, so only the seed varies.

Out: results/mission_network_validation.csv   (scope=omnet_replay rows)
Usage: mission_network_validate.py [--limits 20] [--seeds 7,11,23,...] [--profiles STATIC]
"""
import os, sys, csv, json, math, glob, subprocess, hashlib, collections, statistics as st

REPO = "/home/user/honeydrone"
FANET = f"{REPO}/simulators/omnetpp/fanet"
MP = f"{REPO}/src/fanet_honeydrone/mission_plane.py"
SCHED = f"{REPO}/results/omnet_mission_schedule.csv"
OUT_CSV = f"{REPO}/results/mission_network_validation.csv"
W = "/tmp/mission_validate"
OPP = "/home/user/omnetpp-6.0.3"
INET = "/home/user/inet4.5"

# Node positions are the authority for hop count (omnetpp.ini, communicationRange 250 m).
POS = {"MD1": (140, 150), "MD2": (300, 300), "MD3": (210, 450),
       "MD4": (390, 450), "HD1": (460, 150)}
RANGE_M = 250.0
MISSION_NODES = list(POS)

# N-SERIES RETIRED — see docs/audit/N_SERIES_RETIRED.md. The mobility overrides that used to
# live here are gone: N1 crossed no link threshold inside the measurement window at all, N3's
# "partition" was actually a rewiring (HD1 gains MD4 before losing MD2), and the seed spread
# exceeded every between-profile difference. Only the static condition remains.
PROFILE_NET = {"FANET-STATIC-BASELINE": [], "STATIC": []}   # STATIC kept as an alias
RETIRED_PROFILES = {  # every name here is REFUSED, never substituted
    "N0", "N1", "N2", "N3",                                    # RETIRED mission-replay profiles
    "LAB-N0", "LAB-N1", "LAB-N2", "LAB-N3",                    # RETIRED lab_scientific configs
    "N1-EDGE-INSTABILITY", "N3-PARTITION-RECOVERY",            # RETIRED dynamic.ini configs
}


def hop_map():
    adj = {n: set() for n in MISSION_NODES}
    for i, a in enumerate(MISSION_NODES):
        for b in MISSION_NODES[i + 1:]:
            if math.dist(POS[a], POS[b]) <= RANGE_M:
                adj[a].add(b); adj[b].add(a)
    out = {}
    for s in MISSION_NODES:
        seen = {s: 0}; q = [s]
        while q:
            x = q.pop(0)
            for y in adj[x]:
                if y not in seen:
                    seen[y] = seen[x] + 1; q.append(y)
        for t in MISSION_NODES:
            if t != s:
                out[(s, t)] = seen.get(t, 99)
    return out


HOPS = hop_map()


def sca_drops(sca_path):
    """nonzero packetDrop<Reason>:count scalars, summed over the whole network."""
    d = collections.Counter()
    if not sca_path or not os.path.exists(sca_path):
        return d
    for ln in open(sca_path, errors="replace"):
        p = ln.split()
        if len(p) < 4 or p[0] != "scalar":
            continue
        name = p[2].strip('"')
        if not (name.startswith("packetDrop") and name.endswith(":count")):
            continue
        try:
            v = float(p[3])
        except ValueError:
            continue
        if v:
            d[name[len("packetDrop"):-len(":count")]] += v
    return d


def run_one(profile, seed, limit, env):
    tag = f"{profile}-S{seed:02d}-L{limit}"
    ini = f"{W}/run_{tag}.ini"
    with open(ini, "w") as f:
        f.write("[Config VAL]\n")
        f.write(f"sim-time-limit = {limit}s\n")
        f.write('*.scenarioManager.script = xml("<scenario/>")\n')
        for line in PROFILE_NET[profile]:
            f.write(line + "\n")
        f.write(open(f"{W}/apps.txt").read())
    for old in glob.glob(f"{W}/results/VAL-*"):
        os.remove(old)
    log = f"{W}/log_{tag}.txt"
    with open(log, "w") as lf:
        subprocess.run(
            ["opp_run", "-l", f"{INET}/src/libINET.so", "-n", f"ned:{INET}/src",
             "-u", "Cmdenv", "-c", "VAL", "-r", "0", f"--seed-set={seed}",
             f"--result-dir={W}/results", "omnetpp.ini", ini],
            cwd=FANET, stdout=lf, stderr=subprocess.STDOUT, env=env, timeout=600)
    vec = sorted(glob.glob(f"{W}/results/VAL-*.vec"), key=os.path.getmtime)
    sca = sorted(glob.glob(f"{W}/results/VAL-*.sca"), key=os.path.getmtime)
    if not vec:
        return None
    subprocess.run(["opp_scavetool", "export", "-T", "v",
                    "-f", 'name=~"endToEndDelay:vector"', "-F", "CSV-R",
                    "-o", f"{W}/vec_{tag}.csv", vec[-1]],
                   cwd=FANET, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    res = f"{W}/res_{tag}.csv"
    subprocess.run(["python3", MP, "extract-results", f"{W}/vec_{tag}.csv",
                    f"{W}/appmap.json", SCHED, f"R-{tag}", profile, str(seed), res, ""],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    return res, (sca[-1] if sca else None), log


def main():
    args = dict(limits="20", seeds="7,11,23,31,37,41,43,47,53,59",
                profiles="FANET-STATIC-BASELINE")
    for a in sys.argv[1:]:
        if a.startswith("--") and "=" in a:
            k, v = a[2:].split("=", 1); args[k] = v
    limits = [int(x) for x in args["limits"].split(",")]
    seeds = [int(x) for x in args["seeds"].split(",")]
    profiles = args["profiles"].split(",")
    bad = [p for p in profiles if p in RETIRED_PROFILES]
    if bad:
        sys.exit("RETIRED_NETWORK_PROFILE:\n"
                 "The requested N-series configuration is retired and cannot be executed.\n"
                 "Use FANET-STATIC-BASELINE or an explicitly validated future condition.\n"
                 f"  requested : {bad}\n"
                 "  evidence  : docs/audit/N_SERIES_RETIRED.md")
    unknown = [p for p in profiles if p not in PROFILE_NET]
    if unknown:
        sys.exit(f"REFUSED: unknown profile(s) {unknown}")

    os.makedirs(f"{W}/results", exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = f"{OPP}/bin:" + env.get("PATH", "")
    env["LD_LIBRARY_PATH"] = f"{OPP}/lib:{INET}/src:" + env.get("LD_LIBRARY_PATH", "")
    env["OMNETPP_ROOT"] = OPP
    env["OMNETPP_IMAGE_PATH"] = f"{OPP}/images;{INET}/images"

    sched_hash = hashlib.sha256(open(SCHED, "rb").read()).hexdigest()[:16]
    sched = list(csv.DictReader(open(SCHED)))
    offered = len(sched)
    subprocess.run(["python3", MP, "gen-replay", SCHED, f"{W}/apps.txt", f"{W}/appmap.json"],
                   check=True, stdout=subprocess.DEVNULL, env=env)
    print(f"[validate] schedule={offered} msgs hash={sched_hash} "
          f"profiles={profiles} seeds={seeds} limits={limits}")

    cols = ["scope", "run_id", "profile", "seed", "sim_time_limit_s", "schedule_hash",
            "offered", "omnet_delivered", "pdr", "pdr_1hop", "pdr_2hop",
            "delay_ms_mean", "delay_ms_p95", "app_packets_sent", "sink_packets_received",
            "drop_NotAddressedToUs", "drop_NoRouteFound", "drop_QueueOverflow",
            "drop_HopLimitReached", "drop_AddressResolutionFailed", "drop_other_reasons"]
    rows = []
    for limit in limits:
        for profile in profiles:
            for seed in seeds:
                r = run_one(profile, seed, limit, env)
                if not r:
                    print(f"  [FAIL] {profile} s{seed} L{limit}"); continue
                res_csv, sca, log = r
                recs = list(csv.DictReader(open(res_csv)))
                dv = sum(int(x["delivered"]) for x in recs)
                delays = [float(x["delay_ms"]) for x in recs if x["delivered"] == "1" and x["delay_ms"]]
                hop = collections.defaultdict(lambda: [0, 0])
                for x in recs:
                    h = HOPS[(x["source_node"], x["destination_node"])]
                    hop[h][0] += int(x["delivered"]); hop[h][1] += 1
                txt = open(log).read()
                sink_rx = sum(int(m.split()[-2]) for m in
                              __import__("re").findall(r'app\[\d+\]: received \d+ packets', txt))
                drops = sca_drops(sca)
                known = ("NotAddressedToUs", "NoRouteFound", "QueueOverflow",
                         "HopLimitReached", "AddressResolutionFailed")
                other = {k: int(v) for k, v in drops.items() if k not in known}
                d = sorted(delays)
                rows.append({
                    "scope": "omnet_replay", "run_id": f"R-{profile}-S{seed:02d}-L{limit}",
                    "profile": profile, "seed": seed, "sim_time_limit_s": limit,
                    "schedule_hash": sched_hash, "offered": offered, "omnet_delivered": dv,
                    "pdr": round(dv / offered, 4),
                    "pdr_1hop": round(hop[1][0] / max(1, hop[1][1]), 4),
                    "pdr_2hop": round(hop[2][0] / max(1, hop[2][1]), 4),
                    "delay_ms_mean": round(st.mean(delays), 3) if delays else "",
                    "delay_ms_p95": round(d[int(round(0.95 * (len(d) - 1)))], 3) if d else "",
                    "app_packets_sent": offered, "sink_packets_received": sink_rx,
                    "drop_NotAddressedToUs": int(drops.get("NotAddressedToUs", 0)),
                    "drop_NoRouteFound": int(drops.get("NoRouteFound", 0)),
                    "drop_QueueOverflow": int(drops.get("QueueOverflow", 0)),
                    "drop_HopLimitReached": int(drops.get("HopLimitReached", 0)),
                    "drop_AddressResolutionFailed": int(drops.get("AddressResolutionFailed", 0)),
                    "drop_other_reasons": json.dumps(other, sort_keys=True) if other else "",
                })
                print(f"  {profile} s{seed:<3d} L{limit:<3d} PDR={rows[-1]['pdr']:.4f} "
                      f"(1hop={rows[-1]['pdr_1hop']:.3f} 2hop={rows[-1]['pdr_2hop']:.3f}) "
                      f"sink_rx={sink_rx} delay_mean={rows[-1]['delay_ms_mean']}")

    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"[validate] wrote {len(rows)} rows -> {OUT_CSV}")


if __name__ == "__main__":
    main()

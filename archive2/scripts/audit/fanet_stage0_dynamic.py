#!/usr/bin/env python3
"""FANET-0 §9,§10,§11 — metric validity, drain sufficiency, seed reproducibility.

Runs the EXISTING replay only (no model changes, no new performance results). Every run
uses the frozen schedule; nothing outside results/fanet_stage0/ is written.

Out: fanet_metric_validity.csv, fanet_aoi_defect_repro.csv,
     fanet_simtime_sufficiency.csv, fanet_seed_reproducibility.csv
"""
import os, re, csv, json, glob, math, hashlib, subprocess, collections, statistics as st

REPO = "/home/user/honeydrone"
OUT = f"{REPO}/results/fanet_stage0"
FANET = f"{REPO}/simulators/omnetpp/fanet"
MP = f"{REPO}/src/fanet_honeydrone/mission_plane.py"
SCHED = f"{REPO}/results/omnet_mission_schedule.csv"
OPP, INET = "/home/user/omnetpp-6.0.3", "/home/user/inet4.5"
W = "/tmp/fanet_stage0"

ENV = dict(os.environ)
ENV["PATH"] = f"{OPP}/bin:" + ENV.get("PATH", "")
ENV["LD_LIBRARY_PATH"] = f"{OPP}/lib:{INET}/src:" + ENV.get("LD_LIBRARY_PATH", "")
ENV["OMNETPP_ROOT"] = OPP
ENV["OMNETPP_IMAGE_PATH"] = f"{OPP}/images;{INET}/images"


def h(b):
    return hashlib.sha256(b).hexdigest()[:16]


def run(limit, seed, tag):
    ini = f"{W}/{tag}.ini"
    body = ("[Config S0]\n"
            f"sim-time-limit = {limit}s\n"
            '*.scenarioManager.script = xml("<scenario/>")\n'
            + open(f"{W}/apps.txt").read())
    open(ini, "w").write(body)
    for o in glob.glob(f"{W}/results/S0-*"):
        os.remove(o)
    log = f"{W}/{tag}.log"
    with open(log, "w") as lf:
        subprocess.run(["opp_run", "-l", f"{INET}/src/libINET.so", "-n", f"ned:{INET}/src",
                        "-u", "Cmdenv", "-c", "S0", "-r", "0", f"--seed-set={seed}",
                        f"--result-dir={W}/results", "omnetpp.ini", ini],
                       cwd=FANET, stdout=lf, stderr=subprocess.STDOUT, env=ENV, timeout=900)
    txt = open(log).read()
    sca = sorted(glob.glob(f"{W}/results/S0-*.sca"), key=os.path.getmtime)
    vec = sorted(glob.glob(f"{W}/results/S0-*.vec"), key=os.path.getmtime)
    rx = sum(int(m.split()[-2]) for m in
             re.findall(r'app\[\d+\]: received \d+ packets', txt))
    # events still in the FES at the end, and last receive time, from the vec
    last_rx = 0.0
    vcsv = f"{W}/{tag}_vec.csv"
    subprocess.run(["opp_scavetool", "export", "-T", "v", "-f",
                    'name=~"endToEndDelay:vector"', "-F", "CSV-R", "-o", vcsv, vec[-1]],
                   cwd=FANET, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
    delays = []
    for row in csv.DictReader(open(vcsv)):
        if "endToEndDelay" not in (row.get("name") or ""):
            continue
        vt = (row.get("vectime") or "").split()
        vv = (row.get("vecvalue") or "").split()
        for i in range(min(len(vt), len(vv))):
            last_rx = max(last_rx, float(vt[i]))
            delays.append(float(vv[i]) * 1000)
    drops = collections.Counter()
    for ln in open(sca[-1], errors="replace"):
        p = ln.split()
        if len(p) >= 4 and p[0] == "scalar" and p[2].strip('"').startswith("packetDrop") \
                and p[2].strip('"').endswith(":count"):
            try:
                v = float(p[3])
            except ValueError:
                continue
            if v:
                drops[p[2].strip('"')[len("packetDrop"):-len(":count")]] += v
    m = re.search(r"Event #(\d+)\s+t=([0-9.e+-]+).*?100% completed", txt, re.S)
    return {"received": rx, "last_receive_s": round(last_rx, 4), "delays_ms": delays,
            "drops": drops, "sca": sca[-1], "vec": vec[-1], "log": log,
            "ended_at_limit": "100% completed" in txt}


# ------------------------------------------------------------------- §9 metrics
def metric_audit():
    src = open(f"{REPO}/scripts/mission_metrics.py").read().splitlines()

    def loc(pat):
        for i, l in enumerate(src, 1):
            if pat in l:
                return f"scripts/mission_metrics.py:{i}"
        return "not found"

    M = [
        dict(metric="PDR", definition="delivered fraction of the offered schedule",
             numerator="rows with delivered==1", denominator="all scheduled rows (356)",
             unit="ratio", aggregation="per run; per message_type as well",
             broadcast_handling="counted per unicast datagram, NOT per logical message",
             undelivered_handling="counted in the denominator",
             simulation_end_handling="a packet still in flight at the limit counts as lost",
             seed_aggregation="mean over seeds, computed outside this script",
             code=loc("pdr=dv/tot"), verdict="VALID",
             note="valid as a ratio; the ABSOLUTE value reflects the validation radio"),
        dict(metric="mean delay", definition="mean endToEndDelay over delivered packets",
             numerator="sum of delay_ms", denominator="count of delivered",
             unit="ms", aggregation="per run",
             broadcast_handling="per datagram",
             undelivered_handling="excluded (survivor bias toward short delays)",
             simulation_end_handling="truncated packets excluded, biasing the mean down",
             seed_aggregation="mean over seeds", code=loc("d_mean=round"),
             verdict="VALID_AFTER_FIX",
             note="survivor bias is not stated anywhere; absolute value is radio-bound"),
        dict(metric="median delay", definition="not implemented", numerator="", denominator="",
             unit="ms", aggregation="", broadcast_handling="", undelivered_handling="",
             simulation_end_handling="", seed_aggregation="", code="absent",
             verdict="UNVERIFIED", note="the spec asks for it; the code computes only mean and p95"),
        dict(metric="p95 delay", definition="95th percentile of delivered delays",
             numerator="", denominator="", unit="ms", aggregation="per run",
             broadcast_handling="per datagram", undelivered_handling="excluded",
             simulation_end_handling="excluded", seed_aggregation="mean over seeds",
             code=loc("def p95"), verdict="VALID_AFTER_FIX",
             note="nearest-rank on a sorted list; same survivor bias as the mean"),
        dict(metric="jitter", definition="not implemented", numerator="", denominator="",
             unit="ms", aggregation="", broadcast_handling="", undelivered_handling="",
             simulation_end_handling="", seed_aggregation="", code="absent",
             verdict="UNVERIFIED", note="no jitter/IPDV is computed anywhere"),
        dict(metric="hop count", definition="column exists but is never populated",
             numerator="", denominator="", unit="hops", aggregation="",
             broadcast_handling="", undelivered_handling="", simulation_end_handling="",
             seed_aggregation="", code="src/fanet_honeydrone/mission_plane.py hop_count=\"\"",
             verdict="UNVERIFIED",
             note="hop stratification in the audit was derived from GEOMETRY, not from OMNeT"),
        dict(metric="throughput", definition="not implemented", numerator="", denominator="",
             unit="bit/s", aggregation="", broadcast_handling="", undelivered_handling="",
             simulation_end_handling="", seed_aggregation="", code="absent",
             verdict="UNVERIFIED", note=""),
        dict(metric="AoI", definition="time-average age of the latest delivered update",
             numerator="trapezoidal age area", denominator="stream duration",
             unit="s", aggregation="per (dst,src,type) stream, mean by type",
             broadcast_handling="per stream",
             undelivered_handling="age keeps growing (intended)",
             simulation_end_handling="not handled",
             seed_aggregation="mean over seeds", code=loc("area +="),
             verdict="DEPRECATED",
             note="produces NEGATIVE values; see fanet_aoi_defect_repro.csv"),
        dict(metric="state consistency",
             definition="fraction of mission_phase links fresh within 6 s, time-sampled",
             numerator="fresh (src,dst) mission_phase links", denominator="all such links",
             unit="ratio", aggregation="mean over 1 s samples",
             broadcast_handling="per directed link",
             undelivered_handling="link counts as stale",
             simulation_end_handling="sampling stops at the last mission_phase send",
             seed_aggregation="mean over seeds", code=loc("FRESH_S=6.0"),
             verdict="VALID_AFTER_FIX",
             note="scoped to mission_phase ONLY, from a single leader (MD2), 8 directed "
                  "links, 2 sequences. Not swarm-wide state consistency."),
        dict(metric="recovery time",
             definition="longest consecutive-drop gap per flow that is followed by a delivery",
             numerator="", denominator="", unit="s", aggregation="max over flows",
             broadcast_handling="per stream", undelivered_handling="opens a gap",
             simulation_end_handling="an unterminated gap is discarded",
             seed_aggregation="max over seeds", code=loc("rec.append"),
             verdict="NOT_MEANINGFUL_IN_STATIC",
             note="STATIC has no outage event, so any value measures random radio loss, "
                  "not recovery from a network fault"),
    ]
    with open(f"{OUT}/fanet_metric_validity.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(M[0].keys()))
        w.writeheader()
        for r in M:
            w.writerow(r)
    print("[§9] metric verdicts: " +
          ", ".join(f"{m['metric']}={m['verdict']}" for m in M))
    return M


def aoi_repro():
    """Minimal reproduction of the negative-AoI defect. No code is modified."""
    cases = []
    # the exact recurrence from scripts/mission_metrics.py:57-66
    def aoi(msgs):
        last_update, area, prev_t = None, 0.0, msgs[0]["send"]
        for r in msgs:
            if last_update is not None:
                area += (r["send"] - prev_t) * ((prev_t - last_update)
                                                + (r["send"] - last_update)) / 2.0
            prev_t = r["send"]
            if r["deliv"]:
                last_update = r["send"] + r["delay"]

        return area / max(1e-6, msgs[-1]["send"] - msgs[0]["send"]) / 1000.0

    # A: delay < interval -> positive (control)
    a = [{"send": 0.0, "deliv": 1, "delay": 100.0},
         {"send": 1000.0, "deliv": 1, "delay": 100.0},
         {"send": 2000.0, "deliv": 1, "delay": 100.0}]
    # B: delay > interval -> the age term goes negative
    b = [{"send": 0.0, "deliv": 1, "delay": 3000.0},
         {"send": 1000.0, "deliv": 1, "delay": 3000.0},
         {"send": 2000.0, "deliv": 1, "delay": 3000.0}]
    cases.append(("A control: delay 100ms < interval 1000ms", aoi(a),
                  "positive, as expected"))
    cases.append(("B defect: delay 3000ms > interval 1000ms", aoi(b),
                  "NEGATIVE — last_update is set to the RECEIVE time, so the next send "
                  "at t < last_update makes (prev_t - last_update) negative and the "
                  "trapezoid area subtracts"))
    # C: what the real runs look like
    real = f"{REPO}/results/_retired_n_series/mission_measurement_metrics.csv"
    neg = []
    if os.path.exists(real):
        for r in csv.DictReader(open(real)):
            for k, v in r.items():
                if k.startswith("aoi_s_") and v not in ("", None):
                    try:
                        if float(v) < 0:
                            neg.append(f"{r['run_id']}:{k}={v}")
                    except ValueError:
                        pass
    rows = [{"case": c, "aoi_s": round(v, 4), "explanation": e} for c, v, e in cases]
    rows.append({"case": "C observed in the retired pilot metrics",
                 "aoi_s": len(neg),
                 "explanation": "count of NEGATIVE aoi_s_* cells; examples: "
                                + ", ".join(neg[:6])})
    with open(f"{OUT}/fanet_aoi_defect_repro.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["case", "aoi_s", "explanation"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"[§9-AoI] control={rows[0]['aoi_s']}s  defect={rows[1]['aoi_s']}s  "
          f"negative cells in the retired pilot metrics: {len(neg)}")
    return rows


# ------------------------------------------------------- §10 sim-time sufficiency
def simtime():
    sched = list(csv.DictReader(open(SCHED)))
    last_offer = max(float(r["send_time_ms"]) for r in sched)
    rows = []
    base = None
    for limit in (20, 45, 120):
        r = run(limit, 7, f"lim{limit}")
        d = r["delays_ms"]
        rows.append({
            "configured_sim_time_limit_s": limit,
            "last_offered_time_ms": round(last_offer, 3),
            "actual_final_receive_time_ms": round(r["last_receive_s"] * 1000, 3),
            "required_drain_interval_ms": round(r["last_receive_s"] * 1000 - last_offer, 3),
            "max_observed_delay_ms": round(max(d), 3) if d else "",
            "p95_delay_ms": (round(sorted(d)[int(round(0.95 * (len(d) - 1)))], 3)
                             if d else ""),
            "received": r["received"], "offered": len(sched),
            "undelivered": len(sched) - r["received"],
            "ended_at_limit": r["ended_at_limit"],
            "drops_NoRoute": int(r["drops"].get("NoRouteFound", 0)),
            "drops_QueueOverflow": int(r["drops"].get("QueueOverflow", 0)),
            "drops_HopLimit": int(r["drops"].get("HopLimitReached", 0)),
            "drops_AddressResolutionFailed": int(r["drops"].get("AddressResolutionFailed", 0)),
            "drops_NotAddressedToUs": int(r["drops"].get("NotAddressedToUs", 0)),
        })
        if base is None:
            base = r["received"]
    # classify the residual using the 20s vs 120s difference
    d20 = [x for x in rows if x["configured_sim_time_limit_s"] == 20][0]
    d120 = [x for x in rows if x["configured_sim_time_limit_s"] == 120][0]
    trunc = d120["received"] - d20["received"]
    for x in rows:
        und = x["undelivered"]
        no_route = x["drops_NoRoute"]
        qdrop = x["drops_QueueOverflow"]
        x["undelivered_SIMULATION_TRUNCATION"] = trunc if x["configured_sim_time_limit_s"] == 20 else 0
        x["undelivered_NO_ROUTE"] = no_route
        x["undelivered_QUEUE_DROP"] = qdrop
        x["undelivered_RADIO_LOSS"] = "not separately instrumented"
        x["undelivered_UNCLASSIFIED"] = und - (x["undelivered_SIMULATION_TRUNCATION"]
                                               + no_route + qdrop)
    with open(f"{OUT}/fanet_simtime_sufficiency.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"[§10] last_offer={last_offer:.0f}ms; "
          + "; ".join(f"L{r['configured_sim_time_limit_s']}: rx={r['received']} "
                      f"last_rx={r['actual_final_receive_time_ms']:.0f}ms" for r in rows)
          + f"; truncation@20s={trunc}")
    return rows


# ---------------------------------------------------- §11 seed reproducibility
def seeds():
    cfg_hash = h(open(f"{FANET}/omnetpp.ini", "rb").read())
    sch_hash = h(open(SCHED, "rb").read())
    rows = []
    for seed, rep in ((7, 1), (7, 2), (11, 1), (23, 1)):
        tag = f"seed{seed}_r{rep}"
        r = run(20, seed, tag)
        # result hash over the extracted delivery vector (order-stable)
        res = f"{W}/{tag}_res.csv"
        subprocess.run(["python3", MP, "extract-results", f"{W}/{tag}_vec.csv",
                        f"{W}/appmap.json", SCHED, f"R-{tag}", "STATIC", str(seed),
                        res, ""], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env=ENV)
        # hash ONLY the delivery outcome; run_id/profile/seed columns are run labels and
        # would make every run differ by construction.
        import csv as _csv
        payload = []
        for x in _csv.DictReader(open(res)):
            payload.append("|".join([x["message_id"], x["delivered"],
                                     x.get("receive_time_ms", ""), x.get("delay_ms", ""),
                                     x.get("payload_hash", "")]))
        rows.append({"input_schedule_hash": sch_hash, "config_hash": cfg_hash,
                     "seed": seed, "run_number": rep,
                     "result_hash": h("\n".join(payload).encode()),
                     "received": r["received"],
                     "last_receive_ms": round(r["last_receive_s"] * 1000, 3)})
    same = rows[0]["result_hash"] == rows[1]["result_hash"]
    diff = len({r["result_hash"] for r in rows}) > 1
    for r in rows:
        r["same_seed_byte_identical"] = same
        r["different_seed_changes_result"] = diff
        r["seeded_modules"] = "AODV jitter (rng-0 default), mac rng-0=2, mobility rng-0=1"
        r["deterministic_components"] = ("schedule, node positions, packet sizes, "
                                         "UnitDisk reachability, routing topology")
    with open(f"{OUT}/fanet_seed_reproducibility.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"[§11] same seed byte-identical={same}; different seeds differ={diff}; "
          f"received={[r['received'] for r in rows]}")
    return rows


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(f"{W}/results", exist_ok=True)
    subprocess.run(["python3", MP, "gen-replay", SCHED, f"{W}/apps.txt",
                    f"{W}/appmap.json"], check=True, stdout=subprocess.DEVNULL, env=ENV)
    metric_audit(); aoi_repro(); simtime(); seeds()
    print(f"\n[done] outputs in {OUT}/")

# ADR 0001 — FANET Network Backend

- Status: **Accepted (staged)**
- Date: 2026-07-21
- Deciders: Foundation (ex-Phase 0) discovery
- Related: [`REPO_AUDIT.md`](../REPO_AUDIT.md) §7, spec §4, §7, §18

## Context

The spec (§4.2) recommends a FANET backend of **Containernet + Mininet-WiFi +
`mac80211_hwsim` + `wmediumd` + OLSR** so that "multiple DVD containers on a
Docker bridge" is **not** falsely called a FANET (§4.1). Requirements the
backend must satisfy: real multi-hop routing (MD1↔GCS), per-link loss/delay/
bandwidth (§7.3), OLSR re-routing on node isolation (§20.2), and packet capture
with the fields in §19.2.

**Host reality (this machine):** WSL2 kernel `6.6.87.2-microsoft-standard-WSL2`
with **no `/lib/modules` tree and no `mac80211_hwsim`** (`modinfo` fails).
Mininet-WiFi's 802.11 emulation depends on `mac80211_hwsim`. Docker 29.5.1 +
Compose v5.1.3 + Python 3.12 are present; 32 vCPU / 30 GiB RAM. See REPO_AUDIT §7.

## Options considered

| Option | Docker/DVD integ. | Multi-hop realism | Per-link loss/delay | Routing | Reproducibility | Impl. difficulty | Packet capture | Runs on **current** host |
|---|---|---|---|---|---|---|---|---|
| **A. Docker bridge only** | Excellent | ❌ none (all 1 hop) | ⚠️ `tc netem` per-veth, no topology | ❌ none / static | Excellent | Low | Good (`tcpdump` per veth) | ✅ Yes |
| **B. Containernet + Mininet-WiFi + wmediumd + OLSR** | Good (containers as stations) | ✅ true multi-hop | ✅ `wmediumd` per-link | ✅ OLSR dynamic | Good | High | Excellent (per-station) | ❌ **No — needs `mac80211_hwsim`** |
| **C. ns-3** | Poor (emulated, DVD integ. via tap awkward) | ✅ excellent | ✅ excellent | ✅ many models | Excellent | High (C++/bindings) | Good (pcap) | ⚠️ Real-time DVD integration hard; no hwsim needed |
| **D. OMNeT++ / INET** | Poor | ✅ excellent | ✅ excellent | ✅ | Excellent | Very high | Good | ⚠️ Simulation-time; hard real-container integ. |

Notes:
- **A** cannot represent §4.1 "true FANET": every node is one L2 hop away, no
  ad-hoc topology, no OLSR path change on isolation. It can *emulate* the
  §7.3 link matrix with `tc netem` on veths and enforce §7.1 adjacency with
  firewall rules, but that is a **cyber-range**, not a FANET (spec is explicit).
- **B** is the only option that gives real 802.11 ad-hoc stations running the
  **actual DVD companion container** with OLSR multi-hop and `wmediumd` link
  control — i.e. it satisfies §4.2/§7/§18 as written.
- **C/D** are strong network simulators but integrate containers/real MAVLink
  and Flask/HTTP attack surfaces poorly (emulation bridging or full sim
  rewrite). They break the "attack the real DVD services" premise.

## Decision

**Adopt Option B (Containernet + Mininet-WiFi + `wmediumd` + OLSR) as the target
FANET backend — but stage adoption**, because it is currently blocked by the
missing `mac80211_hwsim` on WSL2:

1. **Tracks A (UAV Stack) and B (Attacker/Deception) run on Option A (a
   labeled Docker cyber-range *dev* backend), in parallel.** No FANET claims are
   made here; it is explicitly a *containerized multi-UAV cyber-range* per §4.1.
   Per-link `tc netem` and adjacency firewalling approximate §7.3/§7.1 for
   early development/integration only. **Docker dev-backend results are never
   reported as final FANET results.**
2. **Track C (FANET) is gated on C1 host remediation.** Before C2
   (Mininet-WiFi/wmediumd/OLSR), remediate the host to enable Option B via C1.
   Acceptance gate: `modprobe mac80211_hwsim` succeeds and `mn --wifi` (or
   Containernet-wifi) starts. Tracks A/B do **not** wait on C1 — they proceed on
   the Docker dev backend — but any FANET claim (Track D integration) does.
   Remediation paths, in preference order:
   - **B-1:** Rebuild the WSL2 kernel with `CONFIG_MAC80211_HWSIM=m`
     (+ `cfg80211`, `mac80211`) and boot it via `.wslconfig kernel=`.
   - **B-2:** Run the FANET layer on a **native Linux host or full VM** (not
     WSL2) that ships `mac80211_hwsim`.
   - **B-3 (fallback if neither is feasible):** Keep Option A with `tc netem` +
     static routes and **explicitly label results as a cyber-range, not a
     FANET**, and record the limitation in every experiment report. This
     forfeits §20's OLSR re-routing findings and must be a last resort.
3. **Do not install Mininet-WiFi or change kernel/system config in the
   Foundation (ex-Phase-0) run** (bootstrap prompt prohibition). The remediation
   is a documented, deliberate C1 task (pre-Track-C), executed by the user.

## Consequences

- Tracks A/B proceed **now** on WSL2 with the Docker cyber-range dev backend —
  no blockage, but results labeled dev, not FANET.
- Track C (FANET) has a hard prerequisite (`mac80211_hwsim`), tracked as a P2
  remediation in REPO_AUDIT §10 and IMPLEMENTATION_PLAN task **C1**; Track D
  integration depends on Track C for any final FANET result.
- ADR to be **revisited** if remediation B-1/B-2 both prove infeasible on the
  user's hardware; the fallback B-3 would then require a spec amendment
  (FANET → cyber-range) and reviewer sign-off.
- Packet-capture design (§19.2) is backend-independent (`tcpdump`/pcap per
  interface) and can be built during Tracks A/B.

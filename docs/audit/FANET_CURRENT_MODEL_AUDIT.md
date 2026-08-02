# FANET current model audit — FANET-0 (2026-07-31)

Read-only audit. No model parameter was changed. Baseline frozen in
`results/fanet_stage0/fanet_baseline_manifest.json` (HEAD `38fb299`).

## 1. What the radio actually is

Full inventory with evidence classes: `results/fanet_stage0/fanet_radio_model_inventory.csv`
(26 items — VALIDATION_ONLY 13, PROJECT_ASSUMPTION 9, UNKNOWN 3, LITERATURE_SUPPORTED 1).

The load-bearing facts:

| item | configured | class |
|---|---|---|
| interface | `AckingWirelessInterface` | VALIDATION_ONLY |
| radio | `UnitDiskRadio`, `communicationRange = 250m` | VALIDATION_ONLY / PROJECT_ASSUMPTION |
| propagation, path loss, carrier frequency, tx power, rx sensitivity | **absent** | VALIDATION_ONLY |
| interference | `ignoreInterference = true`, `interferenceRange = 0m` | VALIDATION_ONLY |
| MAC | `AckingMac` | VALIDATION_ONLY |
| CSMA/CA, contention, backoff | **absent** | VALIDATION_ONLY |
| retransmission | **absent** — an ACK timeout drops the frame | VALIDATION_ONLY |
| bitrate | `2Mbps` | PROJECT_ASSUMPTION |
| routing | AODV, all parameters at INET defaults | LITERATURE_SUPPORTED / PROJECT_ASSUMPTION |
| warm-up period | not configured | UNKNOWN |
| queue type / length | INET default, never configured | UNKNOWN |

Reception is a boolean function of distance. There is no SNIR, no path loss, no carrier
sense, and no retry. `omnetpp.ini` states this itself: "a CONTROLLED, deterministic
validation radio, NOT calibrated 802.11 SNIR/path-loss hardware".

**This must never be described as a calibrated 802.11 FANET model.** It is a deterministic
validation radio. That is the honest label and the one to use in the manuscript.

Consequence already measured (10 seeds, identical schedule): raising only the bitrate from
2 to 54 Mbps moves PDR 0.826 → 0.978 and mean delay 1049 → 74 ms. The reported delivery
characteristics are a property of this configuration, not of a FANET.

## 2. Node parity — no radio-level role leak

`results/fanet_stage0/fanet_node_parity.csv`. All five mission nodes are `AodvRouter` in the
NED and take the radio, MAC, routing, queue, bitrate, range and mobility settings from the
global `**.wlan[*]` / `*.*.mobility` keys. **No node has a radio, MAC, routing or queue
override in `[General]`** — the parity requirement holds for the replay path.

Two qualifications:

1. `[Config T3-M0-AODV-NO-HD1]` sets `*.HD1.wlan[*].radio.transmitter.communicationRange = 0m`
   and `[Config T3-M1-AODV-DVD]` gives MD3 BonnMotion mobility. Both are **named configs
   that the replay does not inherit** (`[Config VAL]` / `[Config MISSION-*]` declare no
   `extends`), so they do not affect the mission replay. They remain live for anyone who
   runs those configs directly.
2. `docs/schemas/fanet_node.schema.json:32` declares `decoy_capable = true` for HD1 at the
   **FANET node schema level**. This is a role leak into the network model's own vocabulary:
   HD1/MD parity is supposed to hold everywhere except the deception layer. The field is
   annotated "Future capability metadata only", but it belongs in the deception schema, not
   the FANET node schema.

## 3. Topology

`results/fanet_stage0/fanet_topology_audit.csv`. Computed from the `omnetpp.ini` coordinates
against the 250 m range.

```
edges: MD1-MD2(219.3m) | MD2-MD3(174.9m) | MD2-MD4(174.9m) | MD2-HD1(219.3m) | MD3-MD4(180.0m)
degree: MD1=1  MD2=4  MD3=2  MD4=2  HD1=1
```

* one connected component, no isolated node, diameter 2 hops
* reachable ordered-pair ratio 1.0 (20/20)
* 10 ordered pairs at 1 hop, 10 at 2 hops
* edges are time-invariant across the whole measurement window (StationaryMobility, no
  overrides), so route changes are structurally 0

**MD2 is a star centre and a single relay for every 2-hop pair.** That is a structural
confound for any per-node comparison: MD2 is privileged, MD1 and HD1 are the two leaves.

On HD1 identifiability: degree alone does not single HD1 out, because MD1 also has degree 1
and the same 219.3 m distance to MD2. HD1 is 2 hops from MD1, MD3 and MD4 — but so is MD1
from MD3, MD4 and HD1. **Structurally HD1 and MD1 are interchangeable**, which is the
desired property. No position change is proposed at this stage.

## 4. Simulation-time sufficiency

`results/fanet_stage0/fanet_simtime_sufficiency.csv`, seed 7, identical schedule.

| quantity | value |
|---|---|
| last offered send | 11 470 ms |
| actual final receive | 18 847 ms |
| required drain interval | 7 377 ms |
| max observed delay | see the CSV |
| configured limit | 20 s |
| margin | 1 153 ms |

Verified, not assumed: 20 s, 45 s and 120 s all deliver **263** packets and share the same
final receive time, so nothing is still in flight at 20 s. Truncation at 20 s = **0**.
The margin is thin (1.15 s on a 7.4 s drain) — it holds for this schedule but is not a
general guarantee. The retired 12 s setting did truncate.

Residual undelivered packets carry **no drop reason at all**: `NoRouteFound = 0`,
`QueueOverflow = 0`, `HopLimitReached` and `AddressResolutionFailed` negligible, MAC queue
max 10 packets / timeavg 0.013. The loss is therefore radio-stage and airtime-proportional,
classified `UNCLASSIFIED` in the CSV because INET records no signal for it. Naming a
mechanism beyond "airtime in this validation radio" would be speculation.

## 5. Seed behaviour

`results/fanet_stage0/fanet_seed_reproducibility.csv`.

* same seed + same schedule + same config → **byte-identical delivery outcome** (verified by
  hashing only `message_id, delivered, receive_time, delay, payload_hash`)
* different seeds → outcome changes (263 / 264 / 265 delivered for seeds 7 / 11 / 23)
* seeded: AODV jitter (rng-0 default), `**.wlan[*].mac.rng-0 = 2`, `**.mobility.rng-0 = 1`
* deterministic: the schedule, node positions, packet sizes, UnitDisk reachability, and the
  resulting routing topology

Every row records `input_schedule_hash`, `config_hash`, `seed`, `run_number`, `result_hash`.

Note that with a static topology and interference disabled, the ONLY stochastic input is
AODV timer jitter. The seed spread previously observed across profiles therefore came from
protocol timing alone.

## 6. Defects found in the running stack (not FANET model defects)

From the read-only runtime inventory, `results/fanet_stage0/fanet_runtime_inventory.csv`:

1. **An unused duplicate UDP destination generated orphan telemetry traffic and NoPort
   noise; loss on the active GCS destination was not established.** `mavlink-routerd`
   duplicated every packet to `10.31.250.2:14550` and `:14560`, and 14560 had no resident
   listener, so the duplicate stream was rejected (`swarm-gcs` counters at the time:
   `Udp InDatagrams 17 395 006 / NoPorts 17 374 312`; the GCS's tx was rate-limited ICMP
   port-unreachable). The active 14550 destination was never shown to lose anything.
   RESOLVED in FANET-0R section 8: removing the duplicate left `InDatagrams` unchanged
   (6090 -> 6122 per 10 s) while `NoPorts` fell 6139 -> 0, which confirms the orphan stream
   was the only thing being rejected. 14560 is now opt-in (`MAVLINK_RECEIVER=1`).
2. **`/tmp/swarm-mavlink-router.conf` is byte-identical in all five pods** although its own
   comment claims per-pod boot-time substitution; the "shared receiver" resolved to the GCS
   address, so `receiver` and `gcs` are not distinct destinations.
3. **Companion `eth0`/`eth1` roles are inconsistent** — md2 and md3 have them reversed
   relative to md1, md4 and hd1. Any tooling that hardcodes an interface name will break.
4. **All five simulators are completely idle** (0 packets in 10 s) and are not in the MAVLink
   path; SITL physics runs on FC loopback.
5. **md1-flight-controller has an orphaned second `sim_vehicle.py`** (pid 328). Benign —
   exactly one `arducopter` and one FC→companion socket.
6. **Six stale host processes** `dvd/runtime/n3_4_cyber_service.py` from a 27 Jul run remain
   resident, reparented to init, loopback-only, with missing log targets. Inert, but they are
   deception-layer code still running on the host.

Positive result worth recording: **blocker B1 is resolved at runtime.** SYSIDs 1–5 are
distinct and mavproxy logged `Detected vehicle 1..5:1 on link 0`. The SYSID is injected by
`scripts/dvd_swarm_boot.sh` at boot, not by the compose file, so it is lost on container
restart.

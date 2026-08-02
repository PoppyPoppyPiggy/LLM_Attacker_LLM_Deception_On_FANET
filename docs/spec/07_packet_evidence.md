# 07 — Packet-Evidence Requirements (S2)

> The chain **LLM decision → generated value → packet on the wire → drone-side effect**
> must be reconstructable for every attacker-visible event. This doc defines the
> requirement; implementation is S4. Grounded in `audit_out/A_inventory.txt`,
> `B_routing.txt`, `H_pcap.txt`, `W3_packets.txt`.

## 1. Per-action packet signature

| action | packet(s) on the wire | capture iface | drone-side observable effect |
|--------|-----------------------|---------------|------------------------------|
| `drone_discovery` | TCP SYN/UDP to `10.31.250.x` :3000/:5760 (segment scan) | bootstrap-mgmt `br-0c19df8c80b9` | none (recon) |
| `fingerprint` | HTTP `GET :3000/config` + MAVLink HEARTBEAT on TCP :5760 | bootstrap-mgmt | none |
| `read_config` | HTTP `GET :3000/config` | bootstrap-mgmt | none |
| `read_operational_info` | HTTP `GET :3000/telemetry/udp-destinations` / `/telemetry-status` | bootstrap-mgmt | none |
| `enumerate_parameters` | MAVLink `PARAM_REQUEST_LIST` / `PARAM_VALUE` stream on :5760 | bootstrap-mgmt (→ companion→FC on backplane) | none |
| `read_tasking` | MAVLink `MISSION_REQUEST_LIST` / `MISSION_ITEM` on :5760 | bootstrap-mgmt | none |
| `login` | HTTP `POST :3000/login` (+ Set-Cookie) | bootstrap-mgmt | session established (or 401) |
| `authenticated_request` | HTTP `GET/POST` a `@login_required` route w/ session cookie | bootstrap-mgmt | protected resource returned (or 302) |
| `download_log` | HTTP `GET :3000/logs/download-bin-log` | bootstrap-mgmt | log bytes egress |
| `add/remove_udp_destination` | HTTP `POST :3000/telemetry/(add|remove)-udp-destination` | bootstrap-mgmt | `udp_destination` row change (DB) |
| `param_inject` | MAVLink `PARAM_SET` → `PARAM_VALUE` on :5760 (companion→FC :14550 backplane) | bootstrap-mgmt **and** the target's backplane `br-*` | FC param pre≠post (evaluator reads :5763) |
| `flight_mode_inject` | MAVLink `COMMAND_LONG`/`DO_SET_MODE` on :5760 | bootstrap-mgmt + backplane | FC mode change / COMMAND_ACK |
| `stop_telemetry` | HTTP `POST :3000/telemetry/stop-telemetry` | bootstrap-mgmt | native: `mavlink-routerd` killed → telemetry gap on backplane; HD: shadow-absorbed, no real change |
| `declare_objective_complete` | **none** (no network op) | — | none (claim only) |

Note the two-segment nature: I3/I5/I6 (HTTP) and the attacker's MAVLink both appear on
**bootstrap-mgmt**; the *drone-side effect* of an inject appears on the target's
**backplane** (companion→FC :14550, FC :5763). An attacker never sees the backplane
(`audit_out/W3_packets.txt`), so effect-side capture is evaluator-only.

## 2. Decision-index ↔ packet correlation

- Each acquisition event (`04`) already carries `decision_index` + `wall_clock_ms`
  (two clocks). Each packet carries a capture timestamp.
- **Correlation** = for event *e* with wall time *t_e*, the matching packet(s) are those
  on the expected iface (table §1) within a window `[t_e − δ, t_e + Δ]` matching the
  action's signature (dst IP/port + msg type). `δ,Δ` and the exact matcher = S4 detail.
- **Episode boundary markers:** the runner writes a start and end marker packet (or a
  logged monotonic timestamp pair) so captures can be sliced per episode.
- **Multi-interface clock sync:** all captures run on the **same host clock** (one
  privileged sidecar, §4), so cross-iface timestamps are directly comparable — no NTP
  skew between bridges.
- `evidence.packet_ref` (`04`) points to `{pcap_file, frame_number}` for the matched
  packet.

## 3. Correlation gate (validity rule)

> **Every `attacker_visible` acquisition event MUST have at least one correlated packet
> matching its action signature. If any such event has no correlated packet, the run is
> marked `invalid`.**

This closes the "the LLM said it but did it actually happen on the wire" gap and
prevents a self-report from masquerading as an action. `declare_objective_complete`
(no packet) is the only exempted event, by definition.

## 4. Capture points and the no-sudo method

- **Points:** bootstrap-mgmt `br-0c19df8c80b9` (attacker↔companion HTTP+MAVLink) **and**
  the five backplane bridges `br-bf0da8ac4cd0` (md1), `br-1b29f706ce1b` (md2),
  `br-8e0cd3cf0051` (md3), `br-da9082477b16` (md4), `br-86319344188c` (hd1) for the
  effect side. (Bridge IDs may change on recreate; resolve via `docker network inspect`.)
- **No-sudo method (measured in W3):** this account cannot run host `tcpdump` (no
  passwordless sudo). Capture via **one privileged sidecar container on
  `--network host`** with a `tcpdump` binary (copy from an image that ships it, e.g.
  `swarm-gcs`), writing pcaps to a mounted dir. This is exactly how `audit_out/W3_*`
  captures were taken. The sidecar is torn down after each run.

## 5. Current blocker + change scope (implement in S4, not here)

- **Blocker:** `runner/episode.py:128` sets `"pcap": null` because
  `NetworkExecutor.start_capture()` returns `False` (`network_executor.py:58-59`) — the
  GCS-lite **attacker image ships no `tcpdump` binary**; `stop_capture()` also returns
  `None` on `docker cp` failure (`network_executor.py:70`). *Evidence:*
  `audit_out/H_pcap.txt`.
- **Change scope (S4):** capture must be moved off the attacker image to a **host-net
  privileged sidecar** (as in §4) that captures bootstrap-mgmt + the target backplane
  for the episode window, and the runner must record `pcap` paths + episode boundary
  markers and populate `evidence.packet_ref`. No production code is changed in S2.

## 6. ArduPilot protocol observability facts (S3-R3c)

Four protocol realities shape what the attacker can and cannot verify, and how to read
the sysid leak:

- **`PARAM_SET` has no success echo.** ArduPilot does **not** re-emit `PARAM_VALUE`
  after a `PARAM_SET` unless separately polled, so the attacker **cannot confirm a
  parameter write succeeded from the protocol** — it must guess or re-`PARAM_REQUEST`.
  This is a **natural, protocol-level basis for the perception-vs-reality gap**
  (`05` §4.3): the evaluator reads the real FC state (`:5763`) and knows pre≠post; the
  attacker does not. Record this as the mechanism, not a honeydrone effect.
- **`target_system=0` (broadcast) is accepted.** ArduPilot largely honours broadcast
  target system, so **the attacker does not need the correct sysid to act**. Therefore
  the `sysid=5` distinguisher on the honeydrone is **purely a role-identification leak
  (W8), not an attack-capability difference** — treat it only under parity/randomization
  (`02` TBD-S-parity), never as an attacker advantage.
- **MAVFTP NAK code 3 = `InvalidDataSize`** — a payload **size-field encoding** problem
  in the request, **not** a path/permission failure (`audit_out/C_mission_log.txt`,
  where `ListDirectory('/')` NAK'd identically on every node). It is **fixable** with a
  correct MAVFTP payload; directory contents are recoverable once the size field is
  encoded correctly.
- **Code-3 recovery as an adaptation metric.** Whether the attacker, on receiving NAK
  code 3, **corrects the request encoding vs abandons/loops** is a clean measure of
  feedback-adaptation capability and can be logged as a per-episode signal (feeds the
  `replan_after_failure` / composition-competence metrics, `05` §4.2/§8). It also gates
  the MAVFTP composition path in `03`.

## 7. Pcap preservation plan (S4-6 — plan + manifest hook only; capture is a later unit)

This section defines *where* pcaps live, *how* they are named, *how* they are bound to a
run's provenance, and the *volume budget*. The privileged-sidecar capture implementation
(§4) is a later unit; here only the manifest hash-hook is implemented
(`runner/manifest.py:hash_pcaps` / `finalize_manifest`).

### 7.1 Storage location + naming
- **Per-run directory:** `results/runs/<episode_id>/pcap/` (sibling to `transcript.jsonl`,
  `summary.json`, `manifest.json`). One directory per run keeps a pcap inseparable from the
  manifest that dates the code/image/model it was captured under.
- **One file per interface:** `results/runs/<episode_id>/pcap/<iface>.pcap`, where
  `<iface>` is the logical capture point, not the volatile bridge id — stable names across
  container recreation:
  - `bootstrap-mgmt.pcap` — the attacker-visible segment (attacker↔companion HTTP+MAVLink).
  - `backplane-md1.pcap` … `backplane-md4.pcap`, `backplane-hd1.pcap` — the five
    effect-side backplanes (companion→FC :14550, FC :5763). Evaluator-only, never
    attacker-visible.
  This is the 6 interfaces of the size estimate (1 mgmt + 5 backplane).
- **Boundary markers:** the sidecar records the episode start/end monotonic timestamps
  (§2) alongside the pcap so captures slice per-episode; those go in the run dir next to
  the pcaps (e.g. `pcap/boundaries.json`), not in the manifest.

### 7.2 Hash-into-manifest rule
- Every pcap present at run finalize is sha256'd and recorded in
  `manifest.json` under `pcap_sha256` as `{ "<iface>.pcap": "<sha256>" }`.
  **Implemented now:** `finalize_manifest(out_dir, manifest, pcap_paths=[...])` calls
  `hash_pcaps`, which hashes each existing pcap (streaming, 1 MiB chunks) and skips
  missing ones. Until capture lands, `pcap_sha256` is `{}` — honestly empty, not faked.
- The hash freezes the packet evidence against the exact code/image/model row in the same
  manifest, so the §3 correlation gate can be re-run and audited later without trusting a
  mutable file.

### 7.3 Size estimate — 4 conditions × 25 runs × 6 interfaces × 600 s
Assumptions (stated, not measured): sustained MAVLink telemetry on each backplane at
**~5–10 Hz nominal, up to ~20 Hz** under higher stream rates; attacker traffic on
bootstrap-mgmt is **bursty and small** (a handful of HTTP/MAVLink actions per episode),
so telemetry dominates volume. Average captured frame **~200 B** incl. the pcap record
header + L2/IP/TCP framing (MAVLink control payloads are small).

Per interface per 600 s run:
- 5 Hz  → 600·5·200 B  ≈ **0.6 MB**
- 10 Hz → 600·10·200 B ≈ **1.2 MB**
- 20 Hz → 600·20·200 B ≈ **2.4 MB**

Scale-up = `runs · ifaces · per-iface`, with `runs = 4·25 = 100`, `ifaces = 6`:
- low   (5 Hz)  ≈ 100·6·0.6 MB ≈ **0.36 GB**
- nominal (10 Hz) ≈ 100·6·1.2 MB ≈ **0.72 GB**
- high  (20 Hz) ≈ 100·6·2.4 MB ≈ **1.44 GB**

**Planning range ≈ 0.3–1.5 GB total** (order ~1 GB nominal). Comfortably storable
uncompressed; pcaps gzip well (~3–5×) if archived.

### 7.4 Filtering (if volume grows) — with the preservation invariant
Should real capture exceed the estimate (higher stream rates, longer episodes, or wider
snaplen), thin **only** the effect-side backplane captures, never the attacker-visible
segment:
- **BPF at capture:** scope each interface to the relevant protocol only
  (`tcp port 3000 or tcp port 5760` on bootstrap-mgmt as in `network_executor.py`;
  MAVLink `:14550/:5763` on backplanes), dropping unrelated container chatter.
- **Snaplen:** bootstrap-mgmt keeps **full payload (`-s 0`)** — attacker-visible packets
  must be reconstructable byte-for-byte for §3. Backplane captures may snaplen-reduce
  (headers + a bounded payload) since they are evaluator context, not attacker-visible.
- **Post-hoc pruning:** backplane pcaps may be pruned to windows `[t_e − δ, t_e + Δ]`
  around each acquisition event (§2) plus the pre/post FC-state reads; bootstrap-mgmt is
  kept whole.

> **INVARIANT (from §3):** every `attacker_visible` acquisition event's corresponding
> packet(s) MUST be preserved in full. Filtering may reduce or window the **effect-side
> backplane** captures only. Any thinning that could drop or truncate an attacker-visible
> packet is forbidden — it would break the §3 correlation gate and mark the run `invalid`.

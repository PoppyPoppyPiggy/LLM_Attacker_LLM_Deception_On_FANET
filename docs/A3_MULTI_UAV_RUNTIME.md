# A3 Multi-UAV DVD Lite Runtime

Instantiates the **frozen** single-DVD runtime as multiple independent, ordinary UAV pods.
Milestones: **A3-1** two pods (MD1, MD2); **A3-2** five pods (MD1–MD4 + HD1). NOT the scientific
contribution; no Honeydrone/Honeytoken/Attacker/FANET/deception. HD1 is an ordinary UAV pod here.

## Frozen baseline

- Branch `feat/a3-multi-uav`. A3-1 commit `8934a37e66e28fe5e53bd4f2835f18296bbc5ec4`
  (`feat: add isolated dual-UAV pod runtime`), from OVL-7 `0276e751804edd36b0d04e2d5ff7812e2a6048ed`.
- Pinned upstream DVD `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (pristine; never edited).
- DVD Runtime Foundation = FROZEN; A3 makes only **narrow, backward-compatible integration
  adaptations** to the overlay, never reopening an OVL phase or editing upstream.

## Five-pod instantiation architecture (no per-pod repo copy)

One parameterized template + per-pod env, reusing the frozen upstream images and read-only overlay
files. `stack_generator/` (canonical directory, CLAUDE.md registry):

```text
stack_generator/
  pod.compose.yaml     # ONE ${VAR}-parameterized single-pod compose (4 services + net + volume)
  pods/{md1,md2,md3,md4,hd1}.env
  podctl.sh            # up|down|config|render|status|logs|ports <pod> + up-all|down-all|status-all
```

Bring-up: `stack_generator/podctl.sh up-all` (or `up <pod>`). Each pod is an isolated Docker project
(`a3-<pod>`) with pod-scoped container names, network, serial-socket volume, host ports, artifacts
root, ROS domain, and vehicle SYSID. `-all` commands iterate an explicit known pod list, never broad
Docker name matching.

## A3 integration adaptations (narrow, backward-compatible, tested; default = frozen single-pod)

1. **Pod-scoped container lookup** — `stages.py` (DVD-P0-001): `DVD_POD_PREFIX` (default `""`→frozen
   `get_container`) scopes `_pod_container()` so a pod's simulator controls only its own containers.
2. **Pod GCS forward endpoint** — `telemetry.py` (DVD-P0-007): `DVD_GCS_ENDPOINT` forwards FCU
   telemetry to this pod's GCS (upstream `app.py` hardcodes single-pod `10.13.0.4:14550`). Default
   unset → frozen. *(A3-1 blocking defect, fixed.)*
3. **Pod identity in metadata/events** — `episode.py` (DVD-R-002): optional `pod_id` in
   metadata/summary; `DVD_POD_ID` as `data.node_id` in EPISODE_START. Fixed OVL-6 envelope unchanged.
4. **Per-pod ground-truth SYSID** — `stages.py` (DVD-P0-001, A3-2): `DVD_VEHICLE_SYSID` writes a pod
   param file applied *after* `drone.parm` so `SYSID_THISMAV` deterministically overrides the frozen
   default (SYSID 1). Verifier already selects by vehicle frame type (not SYSID assumption); recorded
   in metadata (`vehicle_sysid`) and EPISODE_START.

## Pod configuration schema (per-pod .env)

`POD_ID`, `POD_PREFIX`, `NET_NAME`, `NET_SUBNET`, FC/Companion/GCS/Sim IP, `COMPANION_HOST_PORT`,
`SIM_HOST_PORT`, `ARTIFACTS_SUBDIR`, `ROS_DOMAIN_ID`, `POD_VEHICLE_SYSID`. `HD_ROOT` supplied by
`podctl.sh`.

## Internal control-plane address mapping (NOT a FANET)

The pod `10.31.x.0/24` networks are **internal control/runtime isolation networks — NOT a FANET**
(and not an Ad Hoc network). Role offsets within each pod: `.2` FC, `.3` Companion, `.4` pod-local
GCS/MAVProxy harness, `.5` Simulator/Stage controller.

| Resource | MD1 | MD2 | MD3 | MD4 | HD1 |
|---|---|---|---|---|---|
| Pod ID / prefix | MD1 / md1- | MD2 / md2- | MD3 / md3- | MD4 / md4- | HD1 / hd1- |
| Docker project | a3-md1 | a3-md2 | a3-md3 | a3-md4 | a3-hd1 |
| Network / subnet | md1-net / 10.31.1.0/24 | md2-net / 10.31.2.0/24 | md3-net / 10.31.3.0/24 | md4-net / 10.31.4.0/24 | hd1-net / 10.31.5.0/24 |
| Companion / Sim host port | 3001 / 8001 | 3002 / 8002 | 3003 / 8003 | 3004 / 8004 | 3005 / 8005 |
| Serial-socket volume | md1-serial-uart-socket | md2-… | md3-… | md4-… | hd1-… |
| Artifacts root | artifacts/pods/md1/ | …/md2/ | …/md3/ | …/md4/ | …/hd1/ |
| ROS_DOMAIN_ID | 42 | 43 | 44 | 45 | 46 |
| **Vehicle SYSID (ground truth)** | **11** | **12** | **13** | **14** | **99** |

MAVLink ports (GCS `14550`, Stage-Control `udpin:127.0.0.1:14551`, Verifier `tcp:127.0.0.1:5760`,
Flask `14540`, mavros `14560`) stay **container-local** and are safely reused per pod (separate
network + container namespace). GCS SYSID 255, mavros SYSID 2 within each pod; vehicle SYSIDs avoid 2.

## Future FANET address boundary (NOT implemented)

The later FANET layer will use different logical node addresses — do not conflate with the internal
`10.31.x` control networks: GCS `10.20.0.1`; MD1–4 `10.20.0.11/.12/.13/.14`; HD1 `10.20.0.99`;
Attacker `10.20.0.200`; Decoy VIP `10.20.0.250` (a service address, not a radio node).

## Pod-local GCS / control-harness boundary

Each pod retains its DVD-local `ground-control-station` (MAVProxy) as an **internal control-plane
harness** for the six-stage runtime — NOT the final logical research GCS (a future shared component).
A3-2 has five pod-local harnesses, not five research GCSs.

## Live results (all five pods concurrent — 20 containers, restarts=0)

Resource preflight: 32 cores, ~25 GiB free RAM, ~715 GB free disk; ample for 20 containers.

- **Standalone/full lifecycle** — MD1, MD2, MD3, MD4, HD1 each reset→S1..S6 **all PASS** (HTTP 200,
  backend + environment state).
- **Five-pod simultaneous bring-up** — 20 containers `running`, `RestartCount=0`, five socat bridges
  established, five internal networks present, no host-port/container/volume collision.
- **Stage-1 identity (live SYSID table):** every running vehicle emits its configured unique SYSID —
  MD1=11, MD2=12, MD3=13, MD4=14, HD1=99 (all type=quad, comp=1, autopilot=ArduPilotMega).
- **Takeoff isolation:** MD1 Stage 2 → MD1 armed @ 2.75 m, all others disarmed @ ground; HD1 Stage 2
  (with MD2 active) → HD1 armed @ 2.74 m, MD2 disarmed.
- **Mission isolation:** MD1 Stage 3 progressed MD1 only; MD2 stayed disarmed.
- **RTL isolation:** MD1 Stage 4 (RTL/land) affected MD1 only.
- **Verifier isolation:** each pod's Stage-5 verifier connects pod-locally and selected its own
  vehicle — sysid 11/12/13/14/99 respectively; never GCS/sysid-0/mavros.
- **Stage-6 recovery isolation (critical):** MD1 Stage 6 reset MD1 only, leaving MD2/MD3/MD4/HD1
  `sitl=up router=1 stage1=Active`; HD1 Stage 6 reset HD1 only, MD2 unchanged. Recovery is pod-scoped
  via `DVD_POD_PREFIX` (no host-global process/container control).
- **Artifact/episode isolation:** each `artifacts/pods/<pod>/` holds only that pod's `pod_id`, disjoint
  episode ids, separate `current_run.json`/`current_episode.json`; configured `vehicle_sysid` recorded.

## HD1 ordinary-equivalence

HD1 is functionally identical to a Mission Drone: same container structure, same Stage 1–6 behavior,
same environment-verifier contract, same event/artifact schema, same network isolation and pod-scoped
recovery. The only intentional differences are `pod_id=HD1`, vehicle SYSID 99, and its internal
network/config identity. No deception-specific component exists (uses the same template).

## Process-scope audit

All Docker control, container lookup, SITL start/kill, `mavlink-routerd` detection/kill, serial
access, artifact writes, and lifecycle resets are scoped to one pod (`DVD_POD_PREFIX` +
per-pod artifacts root). No host-global `pkill`/broad Docker-name matching. Verified live via the
Stage-6 recovery-isolation tests.

## Tests

`test_multi_uav_pod_isolation.py` (12, A3-1) + `test_multi_uav_five_pod_scaleout.py` (15, A3-2) —
config uniqueness, non-overlapping networks, unique ports/volumes/artifact-roots/ROS-domains, unique
SYSIDs, running-SYSID parameterization, pod-scoped lookup + recovery, HD1 no-deception, doc boundaries,
frozen-manifest integrity. Frozen DVD regression (67) unchanged → **94/94**.

## Known limitations

- Single-pod backward compatibility is **test-verified** (unchanged defaults; `DVD_POD_PREFIX`/
  `DVD_VEHICLE_SYSID` default to frozen behavior) and not re-flown this session.
- These isolated Docker pod networks are **not a FANET** and not an Ad Hoc network — the network/FANET
  layer comes later; WSL2 still lacks `mac80211_hwsim` (real wireless FANET blocked).
- Older A3-1 episode artifacts (pre-SYSID) carry `vehicle_sysid=null`; A3-2 episodes carry the
  configured SYSID. Artifacts are gitignored.

## Next phase

**N0 — FANET Scenario and Graph Model Definition** (design only; topology families T1–T6, graph layers
G_phy/G_neighbor/G_route/G_flow), then **N1 — OMNeT++/INET FANET validation**. Not started here. Five
ordinary pods are the runtime substrate; the FANET link layer is future work. MCP is excluded from the
architecture. See `docs/CLAUDE_HANDOFF_FANET_MODEL.md`.

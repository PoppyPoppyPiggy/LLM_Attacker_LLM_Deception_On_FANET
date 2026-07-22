# A3 Multi-UAV DVD Lite Runtime

Instantiates the **frozen** single-DVD runtime as multiple independent, ordinary UAV pods.
A3-1 milestone: **two pods (MD1, MD2)** with no shared state, identity, port, MAVLink, artifact,
or lifecycle. NOT the scientific contribution; no Honeydrone/Honeytoken/Attacker/FANET/deception.

## Frozen baseline

- Branch `feat/a3-multi-uav` (from OVL-7 `0276e751804edd36b0d04e2d5ff7812e2a6048ed`)
- Pinned upstream DVD `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` (pristine; never edited)
- DVD Runtime Foundation = FROZEN; A3 makes only **narrow, backward-compatible integration
  adaptations** to the overlay (below), never reopening an OVL phase or editing upstream.

## Instantiation architecture (no per-pod repo copy)

One parameterized template + per-pod env, reusing the frozen upstream images and read-only overlay
files. `stack_generator/` (canonical directory, CLAUDE.md registry):

```text
stack_generator/
  pod.compose.yaml     # ONE ${VAR}-parameterized single-pod compose (4 services + net + volume)
  pods/md1.env         # MD1 pod config
  pods/md2.env         # MD2 pod config
  podctl.sh            # up|down|config|status|ports <pod>; exports HD_ROOT, uses -p a3-<pod>
```

Bring-up: `stack_generator/podctl.sh up md1`. Each pod is an isolated Docker project (`a3-md1`)
with pod-scoped container names, network, serial-socket volume, host ports, and artifacts root.

## A3 Multi-UAV integration adaptations (narrow, backward-compatible, tested)

Both default to the exact frozen single-pod behavior; only pod env enables multi-UAV mode.

1. **Pod-scoped container lookup** — `dvd/overlay/simulator/mgmt/routes/stages.py` (DVD-P0-001):
   `DVD_POD_PREFIX` (default `""`) scopes `_pod_container()` so a pod's simulator controls only its
   own containers (`md1-flight-controller-lite`, …). Empty prefix → frozen `get_container("<base>-lite")`.
2. **Pod GCS forward endpoint** — `dvd/overlay/companion-computer/interface/routes/telemetry.py`
   (DVD-P0-007): upstream `app.py` seeds the router's GCS forward as the hardcoded single-pod
   `10.13.0.4:14550`; when `DVD_GCS_ENDPOINT` is set the router also forwards to this pod's GCS.
   Default unset → frozen behavior. *(This was the one genuine A3-1 blocking defect — MD1 Stage 2
   timed out until fixed.)*
3. **Pod identity in metadata/events** — `dvd/runtime/episode.py` (DVD-R-002): optional `pod_id`
   in episode metadata/summary; `DVD_POD_ID` also emitted as `data.node_id` in EPISODE_START. The
   fixed 13-field OVL-6 event envelope is unchanged.

## Pod configuration schema (per-pod .env)

`POD_ID`, `POD_PREFIX`, `NET_NAME`, `NET_SUBNET`, `FC_IP`/`COMPANION_IP`/`GCS_IP`/`SIM_IP`,
`COMPANION_HOST_PORT`, `SIM_HOST_PORT`, `ARTIFACTS_SUBDIR`, `ROS_DOMAIN_ID`, `POD_VEHICLE_SYSID`
(intent only — see follow-up). `HD_ROOT` (repo root) is supplied by `podctl.sh`.

## MD1 / MD2 mapping

| Resource | MD1 | MD2 |
|---|---|---|
| Compose project | `a3-md1` | `a3-md2` |
| Container prefix | `md1-` | `md2-` |
| Network / subnet | `md1-net` / `10.31.1.0/24` | `md2-net` / `10.31.2.0/24` |
| FC / Companion / GCS / Sim IP | `.2 / .3 / .4 / .5` (10.31.1.x) | `.2 / .3 / .4 / .5` (10.31.2.x) |
| Companion UI host port | `3001` | `3002` |
| Simulator UI host port | `8001` | `8002` |
| Serial-socket volume | `md1-serial-uart-socket` | `md2-serial-uart-socket` |
| Artifacts root | `artifacts/pods/md1/` | `artifacts/pods/md2/` |
| ROS_DOMAIN_ID | `42` | `43` |
| Vehicle SYSID (ground truth) | `1` | `1` (see follow-up) |

MAVLink ports (GCS `14550`, Stage-Control `udpin:127.0.0.1:14551`, Verifier `tcp:127.0.0.1:5760`,
Flask `14540`, mavros `14560`) stay **container-local** and are reused per pod — safe because each
pod is a separate Docker network + container namespace (no cross-pod traffic).

## Pod-local GCS / control-harness boundary

Each pod retains its DVD-local `ground-control-station` (MAVProxy) as an **internal control-plane
harness** for the six-stage runtime. These are NOT the final logical research GCS (a future shared
component). A3-1 has two pod-local harnesses, not two research GCSs.

## Live results (both pods concurrent — 8 containers, restarts=0)

- **MD1 standalone (Phase B):** reset→S1..S6 all PASS; artifacts under `artifacts/pods/md1/`, `pod_id=MD1`.
- **MD2 full episode (concurrent with MD1 up):** S1..S6 all PASS; artifacts under `artifacts/pods/md2/`, `pod_id=MD2`.
- **Network isolation:** MD2 simulator → MD1 companion `10.31.1.3:3000` = unreachable (timeout).
- **Stage-1 isolation:** MD2 Stage 1 left MD1 live router = 0; MD1 Stage 1 left MD2 live router = 1 (its own).
- **Takeoff isolation:** after MD1 Stage 2 — MD1 armed @ 2.75 m, MD2 disarmed @ ~0 m.
- **Mission/RTL isolation:** MD1 S3/S4 progressed MD1 only (verified via each pod's env probe).
- **Verifier isolation:** each pod's Stage-5 verifier connects pod-locally (`tcp:127.0.0.1:5760` inside
  its own companion) and selects its own vehicle.
- **Stage-6 recovery isolation (critical):** MD1 Stage 6 reset MD1's lifecycle and stopped MD1's
  SITL/router, while MD2 stayed `sitl=up router=1 stage1=Active` — recovery is pod-scoped via
  `DVD_POD_PREFIX` (no host-global process/container control).
- **Artifact/episode isolation:** MD1 root holds only `pod_id=MD1`, MD2 root only `pod_id=MD2`;
  episode ids disjoint; separate `current_run.json`/`current_episode.json`.

## Tests

`tests/integration/test_multi_uav_pod_isolation.py` (12) — config uniqueness, non-overlapping
networks, unique host ports, per-pod serial-socket + artifact root, pod-scoped container lookup,
pod-id propagation, single-pod backward compatibility, pod-scoped recovery, frozen-manifest integrity.
Frozen DVD regression (67) still PASS → **79/79**.

## Known limitations / required follow-ups

- **Unique per-pod MAVLink SYSID is NOT yet enforced** — both vehicles are SYSID 1 (frozen
  `drone.parm SYSID_THISMAV=1`; mavros uses SYSID 2 inside each pod). Safe under A3-1 network
  isolation (no cross-pod MAVLink). **Required A3 follow-up before network integration:** override
  `SYSID_THISMAV` per pod (per-pod param file or SITL `--sysid`, avoiding the mavros SYSID 2), which
  touches the frozen SITL param handling and is therefore out of A3-1 isolation scope. `POD_VEHICLE_SYSID`
  is recorded in pod config as intent only.
- Single-pod backward compatibility is **test-verified** (A3-10) and by unchanged defaults; not
  re-flown this session (the frozen single-pod overlay compose is untouched).
- These isolated Docker pod networks are **NOT a FANET** — they are Multi-UAV pod isolation. The
  network/FANET layer comes later; WSL2 still lacks `mac80211_hwsim` (real wireless FANET blocked).

## Next step

**A3-2 — Five-Pod Scale-Out** (MD1/MD2/MD3/MD4/HD1, all ordinary equivalent UAVs; HD1 initially
identical to a Mission Drone). Add `md3.env`/`md4.env`/`hd1.env`; no template change expected. Do not
introduce deception until ordinary five-pod operation is proven. Address the unique-SYSID follow-up
before the network-integration phase.

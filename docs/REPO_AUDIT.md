# REPO_AUDIT.md — Repository & Environment Audit

- Audit date: 2026-07-21
- Auditor: Claude Code (Phase 0 discovery run)
- Scope: current repository state, DVD presence, host capability for the
  `DVD + FANET + LLM attacker + Honeydrone` testbed described in
  [`DVD_FANET_HONEYDRONE_SPEC.md`](DVD_FANET_HONEYDRONE_SPEC.md).

> Confidence markers used below:
> **[confirmed]** = observed on this host/in this repo;
> **[from-image]** = read from the locally-cached DVD image metadata;
> **[expected]** = from public DVD knowledge, **not yet verified** in-repo
> (verify after `scripts/bootstrap_upstream.sh` clones upstream).

---

## 1. Current repository tree

```text
honeydrone/
├─ CLAUDE.md                                  # was empty; populated this run
└─ docs/
   ├─ DVD_FANET_HONEYDRONE_SPEC.md            # v2.1 spec (baseline)
   ├─ CLAUDE_CODE_BOOTSTRAP_PROMPT.md         # this run's instructions
   ├─ REPO_AUDIT.md                           # (this file, new)
   ├─ DVD_COMPONENT_MAP.md                    # new
   ├─ IMPLEMENTATION_PLAN.md                  # new
   ├─ STATUS.md                               # new
   └─ adr/
      ├─ 0001-network-backend.md              # new
      └─ 0002-upstream-strategy.md            # new
```

`*.Zone.Identifier` files are Windows/WSL "downloaded-from-internet" NTFS
metadata streams and carry no content. They can be ignored (and gitignored).

**The repository contains no source code, no Dockerfiles, no Compose files,
and no DVD checkout.** It is effectively a documentation-only seed repo with a
single empty commit (`c095b9d init: empty repo`). No git remotes, single branch
`main`. **[confirmed]**

---

## 2. Is Damn Vulnerable Drone included?

**No — not as source.** There is no `upstream/`, no `dvd/`, no clone. **[confirmed]**

However, DVD artifacts **do** exist on the host Docker daemon from prior
unrelated work (not tracked by this repo):

| Image | Relevance |
|---|---|
| `n1ckaleks/damn-vulnerable-drone-flight-controller:latest` | Official DVD flight-controller image, already pulled **[confirmed]** |
| `dvdfanet-mission:latest`, `dvdfanet-honey:latest`, `dvdfanet-attacker:latest` | Prior FANET experiment images (provenance unknown, **not** reproducible from this repo) |
| `mirage-honeydrone`, `mirage-attacker`, `ddt-attacker:l3` | Unrelated prior work |
| `ballaerospace/cosmos`, `ivvitc/nos3-64` | Unrelated aerospace images |

These images are **not** a substitute for a pinned, reproducible source
checkout and must not be relied on for the experiment build.

### Upstream version / commit — recoverable

The cached FC image labels pin the upstream revision precisely **[from-image]**:

| Field | Value |
|---|---|
| `org.opencontainers.image.source` | `https://github.com/nicholasaleks/Damn-Vulnerable-Drone` |
| `org.opencontainers.image.revision` | `d757a31aa7da091c1ee1d649efcd0b3d6ba28580` |
| `org.opencontainers.image.version` | `master` |
| `org.opencontainers.image.created` | `2026-07-08T19:23:18Z` |

**This commit `d757a31…` is the pin used by `bootstrap_upstream.sh` and recorded
in [`adr/0002-upstream-strategy.md`](adr/0002-upstream-strategy.md).**

---

## 3. Execution entry points

None exist in the repo yet. **[confirmed]**

Expected DVD entry points once upstream is cloned **[expected / from-image]**:

| Entry point | Purpose |
|---|---|
| `docker-compose.yml` (repo root of DVD) | Brings up FC + companion + GCS + simulator |
| Simulator web UI on `:8000` | Start/stop simulation, select attack stage |
| FC image `Entrypoint: /bin/sh -c mgmt/init.sh` | Boots ArduCopter SITL **[from-image]** |
| Companion Flask app on `:3000` | Web UI / API |

New entry points added by this run:

| Script | Purpose |
|---|---|
| `scripts/check_prerequisites.sh` | Read-only host capability check (installs nothing) |
| `scripts/bootstrap_upstream.sh` | Clone + pin upstream DVD without clobbering local edits |
| `Makefile` | `make check`, `make bootstrap`, `make audit` conveniences |

---

## 4. Container · Image · Port · Volume · Network

Repo currently defines **none** of these. **[confirmed]** The table below is the
DVD baseline to expect after bootstrap — **verify against the cloned
`docker-compose.yml` before trusting it.** **[expected]**, FC row **[from-image]**.

### Services

| Service | Container name | Image | Key ports | Network |
|---|---|---|---|---|
| flight-controller | `flight-controller` | DVD FC (ArduCopter SITL) | `5760/tcp`, `9003/tcp` **[from-image]** | DVD bridge |
| companion-computer | `companion-computer` | DVD companion | `3000/tcp` web, MAVLink `14540/14550/14560`, RTSP `8554` | DVD bridge |
| ground-control-station | `ground-control-station` | DVD GCS | GUI / MAVProxy | DVD bridge |
| simulator | `simulator` | DVD simulator (Gazebo mgmt) | `8000`, `8080` | DVD bridge |

### FC image env (baseline, must be de-conflicted per UAV) **[from-image]**

```text
INSTANCE=0  LAT=42.3898  LON=-71.1476  ALT=14  DIR=270
MODEL=gazebo-iris  SPEEDUP=1  VEHICLE=ArduCopter  USER=ardupilot
```

### Volumes / Network **[expected]**

| Kind | Baseline value |
|---|---|
| FC↔Companion serial | Unix socket volume (`serial-uart-socket` → `/sockets/socket.sock`), presented as `/dev/ttyUSB0` |
| Docker network subnet | `10.13.0.0/24` with **fixed** per-container IPv4 |
| Bridge name | DVD-defined single bridge |

---

## 5. Fixed-dependency inventory (blocks multi-UAV scale-out)

Searched the repo: **no occurrences** (repo has no code). **[confirmed]** These are
the upstream couplings the spec (§3.1, §6) says must be broken to scale to
MD1–MD4 + HD1. Confirm each against the cloned source in Phase 1.

| Dependency | Baseline (upstream) | Why it blocks scale-out | Spec target |
|---|---|---|---|
| `container_name` | `flight-controller`, `companion-computer`, `ground-control-station`, `simulator` | Names are globally unique → cannot run N copies | `fc-md{i}` / `cc-md{i}` (§6.2) |
| Fixed IPv4 | `10.13.0.x` static | Collisions on scale; wrong subnet | `10.20.0.x` FANET (§6.1) |
| Serial socket | `serial-uart-socket` → `/sockets/socket.sock` → `/dev/ttyUSB0` | Single shared socket path across UAVs | per-UAV `uart-md{i}` volume (§5.1) |
| MAVLink ports | `14540 / 14550 / 14560`, `5760`, `9003` | Fixed host/container ports collide | per-pod internal; gateway only (§8.3) |
| `MAV_SYSID` | single SITL SYSID | All UAVs answer as same system | unique SYSID 11–14, 99 (§6.1) |
| `INSTANCE` | `0` **[from-image]** | SITL instance/port offset collision | unique per UAV (§6.3) |
| `ROS_DOMAIN_ID` / namespace | single/default | ROS 2 cross-talk between UAVs | unique domain + `/md{i}` ns (§6.3) |
| Simulator → container name lookup | simulator resolves DVD containers by fixed name | breaks when names change to `fc-md{i}` | simulator demoted to mgmt-net Episode Controller (§3.1) |

> `10.13.0.x`, `/sockets/socket.sock`, `/dev/ttyUSB0`, `serial-uart-socket`,
> `ROS_DOMAIN_ID`, and SYSID were **searched for and not found in-repo**
> (expected — no source). They are the exact strings to grep in the cloned
> upstream during Phase 1.

---

## 6. Lite vs Full/Gazebo mode

**[expected — confirm after clone]**

| Mode | Description | Cost | Use in this research |
|---|---|---|---|
| **Lite** | SITL + MAVLink + companion + GCS, **no Gazebo GUI/physics** | Low; runs headless | **Primary** for Phases 1–14 (spec §3.2: Gazebo excluded in first implementation) |
| **Full / Gazebo** | Adds Gazebo physics + rendering | High (GPU/X, heavy) | Out of scope initially; problematic on WSL2 headless |

The FC image default `MODEL=gazebo-iris` **[from-image]** implies Gazebo-oriented
defaults; the Lite path must override the model / disable Gazebo attach.

---

## 7. Host requirements & capability check

Host: **WSL2** (`6.6.87.2-microsoft-standard-WSL2`), 32 vCPU, 30 GiB RAM. **[confirmed]**

| Capability | Status | Notes |
|---|---|---|
| Docker Engine | ✅ `29.5.1`, daemon up | user in `docker` group **[confirmed]** |
| Docker Compose | ✅ plugin `v5.1.3` | legacy `docker-compose` absent — use `docker compose` |
| Python | ✅ `3.12.3` | spec wants ≥3.11 ✅ |
| pip | ✅ `24.0` | |
| git | ✅ `2.43.0` | |
| sudo / privileged containers | ✅ user in `sudo`, `docker` | privileged runs possible (not used this phase) |
| CPU / RAM | ✅ 32c / 30 GiB | comfortable for ~11 containers |
| **`mac80211_hwsim`** | ❌ **absent** | **no `/lib/modules/$(uname -r)` tree; `modinfo` fails** — WSL2 stock kernel has no wifi-sim module **[confirmed]** |
| Mininet / `mn_wifi` | ❌ not installed | `mn` missing, `import mn_wifi` fails |
| `wmediumd`, `olsrd`, `ovs-vsctl` | ❌ absent | |
| shellcheck | ❌ missing | shell lint could not run this phase |
| jq / yamllint / markdownlint / just | ❌ missing | non-blocking; `make` present |

### The decisive constraint

**Mininet-WiFi / Containernet 802.11 emulation requires `mac80211_hwsim`, which
is not available in this WSL2 kernel.** This is the single most important finding
and drives [`adr/0001-network-backend.md`](adr/0001-network-backend.md). It does
**not** block Phases 1–4 (Docker-bridge era); it blocks Phases 5–7 until the host
is remediated (custom WSL2 kernel with `CONFIG_MAC80211_HWSIM`, or a native
Linux / VM host).

---

## 8. Current runnability

| Target | Runnable now? | Reason |
|---|---|---|
| Anything in this repo | ❌ | no code exists yet |
| DVD Lite single drone (after bootstrap) | 🟡 likely | Docker + Compose OK; needs clone + Lite bring-up (Phase 1) |
| DVD Full / Gazebo | ❌ / risky | WSL2 headless; heavy; out of scope |
| Multi-pod (MD1–MD4 + HD1) on Docker bridge | 🟡 after Phase 3 | host has CPU/RAM headroom |
| FANET (Containernet + hwsim + wmediumd + OLSR) | ❌ | `mac80211_hwsim` absent (see §7) |

---

## 9. Risks

1. **FANET backend infeasible on stock WSL2** (`mac80211_hwsim` missing). Highest
   architectural risk; see ADR-0001. Mitigation: stage Docker-bridge Phases 1–4
   now; remediate kernel/host before Phase 5.
2. **No reproducible upstream pin in-repo.** Cached images are unversioned in the
   repo. Mitigation: `bootstrap_upstream.sh` clones and records commit
   `d757a31…`.
3. **Prior host images collide with future build tags** (`dvdfanet-*`,
   `mirage-*`). Mitigation: namespace this project's image tags; don't reuse
   opaque prior images.
4. **Fixed-dependency coupling** (§5) will silently break scale-out if any string
   is missed. Mitigation: Phase-1 grep checklist derived from §5.
5. **Privileged / `--net` container operations** for FANET carry host-network
   risk on WSL2. Mitigation: deferred; isolate to mgmt vs FANET nets per §4.3.
6. **Zone.Identifier noise / CRLF** from Windows origin. Mitigation: `.gitignore`
   + `.gitattributes` (deferred, low priority).
7. **Toolchain gaps** (shellcheck/jq/yamllint) reduce CI hygiene now. Mitigation:
   `check_prerequisites.sh` reports them; install later, non-blocking.

---

## 10. Modification priority

| Prio | Action | Phase |
|---|---|---|
| P0 | Pin + clone upstream DVD (`bootstrap_upstream.sh`), verify tree vs §4/§5 | 0→1 |
| P0 | Decide FANET backend given WSL2 (ADR-0001) | 0 (done) |
| P0 | Decide upstream management (ADR-0002) | 0 (done) |
| P1 | Reproduce DVD Lite single drone; confirm fixed-dependency strings | 1 |
| P1 | Native attack baseline (scripted mission change) | 2 |
| P2 | Multi-pod generator (break container_name/IP/UART/SYSID/INSTANCE/ROS) | 3–4 |
| P2 | Remediate host for `mac80211_hwsim` **or** provision native Linux host | pre-5 |
| P3 | Containernet + wmediumd + OLSR bring-up | 5–7 |
| P3 | V1 gateway, MCP, attacker, honeydrone | 8–14 |

---

## Appendix A — commands run this audit

```text
uname -a; git --version; docker --version; docker compose version; docker info
python3 --version; pip3 --version
command -v shellcheck make just curl wget jq yamllint markdownlint
lsmod | grep -E "mac80211|hwsim"; modinfo mac80211_hwsim; find /lib/modules ...
nproc; free -h; id
docker images; docker image inspect n1ckaleks/...flight-controller (Config/Labels)
find . -not -path './.git/*'; grep -rilE "ardupilot|mavlink|compose" .
```

See [`STATUS.md`](STATUS.md) for last-verified command results.

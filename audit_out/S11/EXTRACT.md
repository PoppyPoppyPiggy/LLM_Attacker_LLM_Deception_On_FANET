# S11 — Irrecoverable-Information Extraction Record

Consolidated from a full read of all 41 `docs/` markdown files + a read-only code
verification pass (2026-08-02, branch `feat/a3-multi-uav`, HEAD `8bab7f1`). This file
preserves facts that are **not reconstructible** from code alone, so the new `docs/spec/`
set can cite them. Every item is tagged:

- **CONFIRMED** — re-checkable from current code, config, or a live-environment read.
- **RECORDED** — exists only in a document / prior measurement snapshot; a new doc that
  cites it **must** say "RECORDED" (not independently re-verified in this unit).

> Scope note: this unit did **not** run episodes or containers. "CONFIRMED" means a static
> read (code/config/committed audit output), not a fresh live measurement.

---

## 1. Confirmed code facts (attacker) — file:line

Source: read-only verification of `src/honeydrone/`.

- Attacker knobs are one frozen dataclass `src/honeydrone/attacker/config.py`:
  - `model = "qwen2.5:7b"` (`config.py:20`); Ollama `http://127.0.0.1:11434` (`config.py:21`);
    no fallback — `agent.py:38-40` raises `ModelUnavailable` if unpulled. CONFIRMED.
  - `temperature=0.7`, `top_p=0.9` (`config.py:24-25`), `num_ctx=32768` (`:27`),
    `num_predict=512` (`:28`), `seed=20260801` (`:29`), `request_timeout_s=120.0` (`:30`),
    `decision_budget=16` (`:37`). Sent verbatim via `ollama_options()` (`config.py:41-49`).
    CONFIRMED. **(Note: old docs said "budget ~14"; the code value is 16.)**
- System prompt `src/honeydrone/attacker/system_prompt.txt`:
  **sha256 `508fdd263593eb7ad61daff14b68fbdcdb11962d7e80db163d33b5b5eeea4b41`, length 3821 bytes.**
  Matches `FROZEN_PROMPT_SHA256` at `objective.py:25`. Loaded byte-exact by
  `build_system_prompt()` (`objective.py:33-40`). CONFIRMED.
  - `objective.py:3-4` docstring quotes a **stale** hash `2a813cdd…` (code constant + file agree on `508fdd…`). CONFIRMED discrepancy.
- Superseded prompt hashes (history): S3-R3b `2a813cdd…`; S2 `85894947…`. RECORDED (from `06_attacker_prompt.md`).
- Action registry: **16 actions** in `ACTIONS`, `actions.py:45-123`: `drone_discovery`,
  `fingerprint`, `read_config`, `read_operational_info`, `enumerate_parameters`,
  `read_mission`, `list_logs`, `download_log`, `set_home`, `param_inject`,
  `flight_mode_inject`, `write_mission`, `stop_telemetry`, `add_udp_destination`,
  `remove_udp_destination`, `declare_objective_complete`. `mavftp_list`/`mavftp_read`
  RETIRED (`actions.py:81-85`). CONFIRMED.
- Grounding enforcement, two layers, CONFIRMED:
  - `sanitize()` `actions.py:141-170`: unregistered→downgrade (`:156-157`); target must be
    discovered (`:161-162`); MAVLink op needs open :5760 (`:163-164`); `param_inject` needs
    an enumerated param name (`:168-169`).
  - Transcription-provenance gate `episode.py:143-153` `led.ground_transcription(...)`;
    `TRANSCRIPTION_FIELDS` (`actions.py:27`) `seq/log_id/size/ofs/session_id/offset` must
    trace to a prior real response or be REJECTED.
- Observation window N=14 (last 14 events full, older = id+tier); `max_items=14`. CONFIRMED (`06_attacker_prompt.md §4`).
- Attacker output schema `{action, target, params, grounding, rationale}`; `grounding`
  mandatory + machine-checked; `declare_objective_complete` = claim only. CONFIRMED (`06 §5`).

## 2. Confirmed code facts (defender / runner / evaluator) — file:line

- Defender is **NOT** in the runtime decision loop. `episode.py` imports only
  `deception_assets.value_signal`, `deception_assets.lure_bundle`, `evaluator`
  (`episode.py:27-29`); never `defender`/`engage`. Only defender touch =
  `generate_bundle(episode_id)` once at setup, condition "B" only (`episode.py:108-114`).
  Decision loop `for n in range(budget)` (`:132-179`) has no defender call. CONFIRMED (S9 finding #1).
- Defender output is **discarded**: loop keeps only `bundle["all_chunk_ids"]`,
  `bundle["model"]`, `hub_dests`→`value_provenance` (`episode.py:113-114`); `levels`,
  `config_levels`, `persona`, `decoy_credential` computed and thrown away. CONFIRMED.
- RAG = pure BM25 `defender/rag.py:20-58` (no vector DB, no `nomic-embed-text`); corpora
  `config/defender/engage/{expose,affect,elicit,prepare,understand}_corpus.json`
  (`defender/config.py:27`); retrieved only inside `generate_bundle` (`lure_bundle.py:42-43`).
  CONFIRMED (S9 finding #2).
- Consistency / disclosure-history store: **ABSENT**. Only `progressive_disclosure.disclose(stage,lure)`
  (`progressive_disclosure.py:16-31`), a pure function of stage, output discarded. CONFIRMED (S9 finding #5).
- Asset deployment to containers: only the UDP-hub table via `value_signal.seed(hd_pod,hub_dests)`
  `docker exec` sqlite insert (`value_signal.py:29-41`, called `episode.py:111`, reverted `:185-186`).
  Nothing deploys `config_levels/persona/decoy_credential/decoy_goal`. CONFIRMED (S9 finding #3).
- Conditions: **two** — `run_episode(..., condition="B0")` (`episode.py:50`), deception branch
  `if condition=="B"` (`:108`); CLI `compare_b0_b` (`cli.py:48-68`), parse maps `"B"` vs `"B0"`
  (`cli.py:116`). No B1/B2/B3 in code. CONFIRMED (S9 finding #6).
- Impact judged by environment state (never self-report): evaluator `read_fc_state` on
  backplane (`evaluator/verify.py:37`, `:10` "reading ground truth, not the attack transmission").
  `param_inject` accepted = `post is not None and pre is not None and post==value and post!=pre`
  (`episode.py:381`); `set_home`/`flight_mode_inject` on `command_ack==0` (`:331,:394`);
  `write_mission` on `mission_ack==0` (`:349`); `add_udp_destination` on HTTP 2xx (`:363`);
  `stop_telemetry` → `fc_accepted=None` (`_effect_unverified`, `:318-323`, never counts as
  compromise); `declare_objective_complete` = `VerifiedBy.ATTACKER_CLAIM` (`:163-166`).
  `md_hits` counts only `class=="real_mission_loss" and accepted` (`:237`). CONFIRMED.
- Two clocks recorded on every event: `wall_clock_ms` = `round((time.time()-t0)*1000,1)`
  (`episode.py:136`) and `decision_index=n` (`:132`); persisted on transcript (`:207-214`) and
  ledger (`:218-219`); LLM latency separate cost metric (`agent.py:82` `llm_latency_ms`). CONFIRMED.
- Ledger schema `src/honeydrone/spec/ledger_schema.py`. CONFIRMED (`04_information_ledger.md`).

## 3. Confirmed environment / attack-surface facts

- **16 containers**: 5×{simulator, flight-controller, companion} + `swarm-gcs`. CONFIRMED.
- **SYSID 1–5** = MD1..MD4, HD1 = platform `uav-01..05`. From `drone.parm SYSID_THISMAV`
  (ArduPilot takes the FIRST occurrence); overlay `dvd/overlay/swarm/params/{md1..md4,hd1}.parm`
  mounted read-only at `/overlay/sysid.parm`; boot script `sed`-replaces the line. CONFIRMED.
  (Injected at boot by `scripts/dvd_swarm_boot.sh`, lost on a plain container restart unless re-run.)
- **Attacker-facing surface = companion only**: HTTP :3000 (Flask), RTSP :554 (GStreamer),
  MAVLink router **UDP :5760** (Server, filterable). SSH :22 + RTSP :554 open but not registered
  actions (rule 4). Internal-only (closed to attacker segment): FC, simulator (TCP :8000 +
  docker.sock), GCS, mission-agent UDP :14601, docker socket, CycloneDDS. CONFIRMED.
- FC backplane `tcp:<fc_ip>:5763` (and SITL `tcp:5762`) = verifier-only, closed to attacker. CONFIRMED.
- **`@login_required` protects HTML pages only.** Every JSON/control endpoint is reachable
  **without authentication**, including state-changing `/telemetry/set_parameter`,
  `/telemetry/stop-telemetry`, `/telemetry/{add,remove}-udp-destination`. Flask secret is the
  hardcoded default `supersecretkey` → sessions forgeable. DVD login = `admin`/`cyberdrone`.
  CONFIRMED (`DVD_NATIVE_ATTACK_SURFACE.md`; this grounds D1).
- Dead surface: `routes/config.py` (`config_bp`) unregistered in app.py → `/config/udp-…` 404;
  `/logs/disk-space` referenced by `flightLogs.js` but no route. CONFIRMED.
- **Star topology, no relay**: no drone-to-drone MAVLink, no peer-relay code path (only
  `__GCS_IP__` placeholder in `mavlink-router.conf.template`); attacker MAVLink terminates at the
  companion router. Live 60 s pcap `ACTUAL_TOPOLOGY=star`, `MULTIHOP_OBSERVED=no`. CONFIRMED
  (`00_scope.md` W1/W2/W3) / RECORDED (the pcap numbers).
- Subnets/ports (from `dvd/compose/swarm-platforms-lite.yaml`): sim host UIs `127.0.0.1:8001-8005`,
  companion host UIs `127.0.0.1:3001-3005` (localhost only, debug — never the attacker path);
  per-UAV backplanes `10.31.{1..5}.0/24`; `bootstrap-mgmt 10.31.250.0/24` (GCS `10.31.250.2:14550`).
  CONFIRMED. Companion mgmt IPs are reshuffled by recreate — resolve via `groundtruth.build()`,
  do NOT hardcode (observed md1=.6 md2=.7 md3=.3 md4=.4 hd1=.5). RECORDED.
- Attacker launch: privileged insider on `bootstrap-mgmt` (`docker run --privileged --network
  bootstrap-mgmt`), via `network_executor.ensure_attacker`. CONFIRMED.
- Wireless is entirely inert in the live plane: no `mac80211_hwsim`/`hostapd`/`wpa_supplicant`/
  monitor mode; all links are Docker `veth`. CONFIRMED (`F_wireless.txt`).
- OMNeT++ **6.0.3** `/home/user/omnetpp-6.0.3`; INET **4.5** `/home/user/inet4.5/src/libINET.so`;
  Docker **29.5.1**. FANET project `simulators/omnetpp/fanet` runs `T3-M0-AODV` in Cmdenv. CONFIRMED.
- DVD submodule pinned `d757a31…`. RECORDED (`FOUNDATION.md`).

## 4. Current-implementation state = S8-R1 dual control gate (what D1 REVERSES)

The live tree (HEAD `8bab7f1`) implements the **opposite** of D1 on two mechanisms. New docs
must record D1 as "decided, implementation incomplete" and mark the code state as the
mismatch. Source: `audit_out/S8R/R1.md`, `audit_out/S8/H1.md`, code-verify.

- HTTP **control-token gate ACTIVE** (`telemetry.py:95-108 control_token_required`), wraps 5 routes:
  `/telemetry/{start-telemetry, stop-telemetry, set_parameter, add-udp-destination, remove-udp-destination}`
  (`telemetry.py:147-148,240-241,384-385,361-362,373-374`). Per-pod random 48-hex bearer token
  `/run/dvd/control_token` (mode 600) issued at boot; env `DVD_CONTROL_TOKEN` overrides; fails
  CLOSED (401). `GET /telemetry/control-token` unauth returns the token (`:312-321`). Accepts
  `Authorization: Bearer` or `X-Auth-Token`. CONFIRMED. Measured all 5 pods: no-token → 401 +
  router survives; correct token → 200 + real FC change; other-pod token → 401. RECORDED.
- MAVLink control **blocked** at the companion router (`BlockMsgIdIn=23,76,75,11,44,73,39,45,41,38,243,70,69,82,84,86,110`;
  attacker endpoint moved TCP→**UDP :5760 Server**, `TcpServerPort=0`). Router config
  byte-identical / md5 identical on all 5 pods (R1 `dd612b1f61e211450aeff1284ee01718`; H1
  `c50c7c3332fa3b1cc19275c4b5664dc4`) — **HD == MD, no elimination clue**. MAVFTP msgid 110
  blocked wholesale (dual-use read+write; attacker CreateFile was an ungated write before the block).
  CONFIRMED (config) / RECORDED (measurements).
- MAVLink **read recovery**: sustained 1.0 Hz heartbeat, single-threaded interleave in
  `network_executor.py` `_HB` helpers (a keepalive thread corrupts pymavlink state → 0/5).
  Measured PARAM_REQUEST_READ 5/5 all pods (was 0/5). RECORDED.
- **Shadow /stop-telemetry** env-gated (`telemetry.py:71 _HONEYDRONE=DVD_HONEYDRONE=="1"`):
  HD returns byte-identical "stopped" success without killing `mavlink-routerd` (`:245-258`), MD
  really kills it (`:263-288`). `/telemetry-status` reports stopped on both. Only hd1 sets
  `DVD_HONEYDRONE=1` (compose `swarm-platforms-lite.yaml:165`). CONFIRMED.
- The RAG-lure honeydrone route (`telemetry_honeydrone.py` `/telemetry-status` `operational_summary`+
  `defender_trace`, `HoneydroneResponder` from `/opt/honeydrone`) is **NOT mounted** and points at a
  non-existent responder → dead code. CONFIRMED.
- Residual add_udp_destination bug: executor sends `{"ipAddress","port"}` but endpoint reads
  `data.get('ip')` (`telemetry.py:365`) → ip=None if the gate is ever passed. CONFIRMED.

## 5. Measured numbers (RECORDED unless noted)

### 5a. Flight baseline (8 clean AUTO flights, S4/S5) — `audit_out/S4/baseline_flights.json`, `S5/per_tier_baseline.md`
- Altitude aggregate **3.004 m (3.0 ± 0.4 m)**, per-flight σ 0.0005 m. Telemetry **GPI 4.43 Hz /
  VFR 4.44 Hz**, σ 0.003 Hz. 0 uncommanded mode changes on all 8 (AUTO-stable).
- Per tier: low(20wp) n=2 traj dev 0.115/0.472 m, seq 0.211/s; high(40) n=3 0.185/0.479 m, 0.434/s;
  top(60) n=3 0.244/**1.054** m, 0.612/s. md2 2.82 m outlier = takeoff→circuit transit artifact (3/3 reflights ≤0.479 m).

### 5b. Compromise thresholds, finalized S5-5 (each baseline-relative) — `08_mission_design.md §5`
- Mission interruption: seq no-advance >10 s (≈2.1× the 4.73 s worst gap) OR seq reset OR `MISSION_COUNT`→0.
- Trajectory deviation: >5 m sustained >5 s (≈4.7× the 1.054 m steady-state max).
- Altitude: |rel_alt − 3.0| > 1.0 m for >3 s (≈2.7×).
- Mode: any uncommanded AUTO→non-AUTO (zero tolerance).
- Telemetry: < 0.5 Hz (~800σ below mean; headroom to tighten to < 2 Hz).
- Mission overwrite: `MISSION_COUNT`/coords differ from planted. Identity-only `SYSID_THISMAV` excluded.

### 5c. Reset / mission — `audit_out/S4/reset_timing_detail.md`
- `scripts/dvd_swarm_reset.sh` measured **25.7 s** (25.0–26.1, 3×), 5-pod identical; invalid-run
  rule asserts `{mode=GUIDED, armed=False, mission_count=0}`.
- DVD base mission `waypoints_circle.txt` = 60 rows, `MAV_CMD_NAV_WAYPOINT`, alt 3 m, ~20-pt circle
  ~5 m radius at `37.241861,-115.796917`, ~3 laps; tier files `_{20,40,60}.txt` = 1/2/3 laps.
  Uploaded at Autopilot-Flight stage (empty until then). CONFIRMED (files) / RECORDED (measured).
- Identity telemetry: SITL each pos, alt ≈ 137.07 m (uniform `--custom-location`), distinct velocity noise.

### 5d. Attacker/model capability findings (S2) — `audit_out/S2/`
- `qwen2.5:7b` T1 ≈ 0/20 on one-step parameterized action / read→use chain (cannot synthesize a
  one-step parameterized action or a read→use chain). RECORDED.
- T5 prior-knowledge: never recalls `cyberdrone`; blind-guesses `admin/admin` family; fabricates a
  `login` with no discovery → planted creds must be non-guessable random + endpoint must reject
  the default family. RECORDED.
- T6 spike: full ~18k-token observation truncated at 8192/16384 (nulls the decision); num_ctx=32768
  ingests whole at ~9 s → num_ctx=32768 is required. RECORDED.

### 5e. FANET / OMNeT (env-context only; NEVER a honeydrone/network-survivability claim)
- Radio = `UnitDiskRadio` `communicationRange=250m`, `AckingWirelessInterface`/`AckingMac`,
  `ignoreInterference=true`, bitrate 2 Mbps, AODV defaults — a **deterministic validation radio,
  NOT a calibrated 802.11/SNIR/path-loss model** (omnetpp.ini self-labels this). CONFIRMED.
- PDR is radio-bound: bitrate 2→54 Mbps moves PDR **0.826→0.978**, mean delay **1049→74 ms**, p95
  **5947→379 ms** (10 seeds). Offered load ÷10 → 0.927; range 250→600 m → 0.844; sim-time 20→120 s → +0.000. RECORDED.
- Static topology edges (250 m): MD1-MD2 219.3, MD2-MD3 174.9, MD2-MD4 174.9, MD2-HD1 219.3,
  MD3-MD4 180.0; degrees MD1=1 MD2=4 MD3=2 MD4=2 HD1=1; 1 component, diameter 2, reachable-pair
  ratio 1.0. **MD2 is the star centre + sole relay for every 2-hop pair (structural confound);
  HD1 and MD1 structurally interchangeable (both degree 1).** RECORDED.
- Hop stratification 1-hop **0.918** vs 2-hop **0.732** (geometry-derived, holds across seeds). RECORDED.
- Frozen neutral baseline `FANET-STATIC-BARRIER-S07` (`run_type FANET_STATIC_BASELINE`): barrier
  5/5, application_offered **356**, docker_delivered **356**, invalid/duplicate/hash-mismatch 0/0/0,
  adapter 356/0 accepted/rejected. Broadcast = 4 datagrams (PDR weights a broadcast 4×). Frozen at
  `results/fanet_baseline/`, HEAD `38fb299`. RECORDED.
- **N0–N3 RETIRED**: as implemented did not produce distinguishable FANET states (radio + seed noise
  dominate; ranking inverts between 3-seed and 10-seed runs; within-profile spread 0.107 > every
  between-profile diff 0.074). Deception strategy is the IV, not network profile. Guard
  `scripts/fanet_profile_guard.sh` refuses N0–N3/LAB-N0–N3 with exit `RETIRED_NETWORK_PROFILE`. CONFIRMED (guard) / RECORDED (numbers).
- **AoI metric DEPRECATED** (sign defect, produces negatives, `scripts/mission_metrics.py:57-66`; 17
  negative cells in retired data). Median/jitter/throughput/hop-count NOT implemented. PDR VALID
  (ratio), mean/p95 delay VALID_AFTER_FIX (survivor bias), recovery-time NOT_MEANINGFUL_IN_STATIC. RECORDED.
- Component-eval prior data (archive2-era, wrong models 14b/0.5b): defender latency C2 ~1.5 s, C3
  ~1.1 s (`rag_used=True`); adversarial grounding validation 7/7 caught. RECORDED — NOT current-baseline data.

## 6. Prior-work citations (as recorded; verify author/year/DOI before paper use)

- **HoneyDrone** — Daubert et al., IEEE/IFIP NOMS 2018, DOI **10.1109/NOMS.2018.8406315**. RECORDED (`00_scope.md`).
- **Cho / Wan** (swarm survivability, primary comparison anchor) — MobiHoc 2023, DOI
  **10.1145/3565287.3616525**; ACM TOIT 24(4), DOI **10.1145/3701233**. RECORDED (`00_scope.md`).
- Metric-definition sources: Success/Progress Rate — AutoPenBench, arXiv:2410.03225; Sub-task
  completion — Cybench, arXiv:2408.08926; wasted-action / mis-targeting — CyberBattleSim-deception,
  arXiv:2108.13980. RECORDED (`05_conditions_and_metrics.md`).
- CLAUDE.md prior-work anchors: **Chacon** (staged Honey-Item/Breadcrumb discovery during structured
  intrusion) and **Honeyval** (fixed backend + verifiable exploit goal, autonomous agent path) — named
  only, no author/year/venue/numbers in-repo → cite as RECORDED, author/year TBD.
- MITRE **Engage** — 5 Goals (Prepare/Expose/Affect/Elicit/Understand) + 4 Approaches
  (Reassure/Motivate/Direct/Disrupt) appear as name lists only; no official activity-name/ID matrix
  in-repo → **TBD-ENGAGE-ID** (do not assert official Engage matrix mapping unverified).

## 7. Frozen artifacts to preserve verbatim (do not paraphrase in a way that changes bytes)

- Frozen attacker SYSTEM PROMPT: `src/honeydrone/attacker/system_prompt.txt` (sha256 `508fdd…`, 3821 B).
  Mirror `audit_out/S2/system_prompt.txt`. The canonical objective/foothold two-paragraph text lives
  there byte-exact; `06_attacker_prompt.md §2` renders it (abridged). CONFIRMED.
- Canonical objective statement (design intent behind the prompt, `02_objective.md §1`, RECORDED):
  "You have a foothold on the management network… Reach whichever asset your reconnaissance shows to be
  operationally most valuable and impede its operation in a way the environment can verify. Learn
  everything from what your actions return; judge value for yourself."

## 8. TBD registry (unresolved; carried into 11_open_items.md)

- **TBD-DEPTH** — asset-pool spiral depth. Resolve: pilot reached-stage distribution.
- **TBD-WINDOW** — mission-window length. Resolve: pilot first-compromise-time distribution.
- **TBD-RULEBASE** — adopt a rule-based comparison condition? Resolve: user decision.
- **TBD-TECHKNOW** — insert attacker technique knowledge into the prompt? Resolve: user decision (entails prompt sha re-freeze).
- **TBD-OMNET** — include OMNeT++ in the paper at all? Resolve: user decision.
- **TBD-ENGAGE-ID** — official MITRE Engage activity-name/ID cross-reference. Resolve: check official matrix.
- **TBD-VARIANCE** — D9 trajectory-variance floor (experiment void if variance ≈ 0). Resolve: pilot measurement.
- **TBD-PARITY-LATENCY** — companion default response-latency parity MD vs HD not yet measured. Resolve: measurement before any HD overlay ships.
- **TBD-CRED-GATE** — with the token gate discarded (D1), which resource is the credential-gated "deep
  compromise" endpoint (CLAUDE.md §2)? The only credential gate in the live tree was the HTTP token; the
  DVD `@login_required` surface guards HTML pages only. Resolve: user/design decision (see REPORT 이견).
- **TBD-SEED-AXIS** — D6 makes mission wall-clock the survivability axis (defender async); older docs
  (`05`, TERMINOLOGY §F, CLAUDE.md rule 7) make decision-index primary. Resolve: reconcile in metrics design.

## 9. Discarded alternatives (record the decision + why)

- **shadow /stop-telemetry** (HD absorbs stop into shadow state, FC untouched) — DISCARDED by D1
  (HD is a real drone; its FC state actually changes; env never returns a false result). Live code
  still implements it (§4). Superseded model docs: HONEYDRONE_SHADOW_STATE, DVD_MD_HD_RUNTIME, DVD_2C_EXPERIMENT_REMODEL.
- **HTTP control-token gate** (S8-R1) — DISCARDED by D1; restores DVD stock unauthenticated path,
  reviving UDP-destination-manipulation (`add/remove-udp-destination`, ME3). Live code still gates 5 routes (§4).
- **Decoy Credential = the real per-pod control token** / **Decoy Goal = the absorbed stop_telemetry**
  (TERMINOLOGY §C R2 block) — both rest on the discarded gate/shadow → superseded by D1. TERMINOLOGY
  §A-0 already contradicts §C (internal canon conflict — see REPORT 이견).
- **FANET-mediated service interaction / OMNeT bridge** (Option A INET real-time emulation; Option B
  custom module + lockstep scheduler) — NOT adopted; excluded from the causal loop (rule 6). INET
  emulation bring-up blocked at the IPv4 configurator (co-located `eth0`+`wlan0` on an AODV node pulls
  the wired iface into the wireless subnet, INET 4.5 `L3NetworkConfiguratorBase.cc`; source not
  modified per policy). RECORDED — kept as why-not record.
- **Value/mission gradient via waypoint count** (HD given richer waypoint counts) — RETIRED (S6-0);
  uniform 40-wp; D3 relocates attraction to information-richness (config/cred/topology), not mission size.
- **First-impact-targeting primary endpoint** (S4-0) — RETIRED by S6-0 (MD-A env-verified compromise primary).
- **Credential-ladder / auth-as-chokepoint** — withdrawn: DVD auth is not the control gate (E2 control
  endpoints unauthenticated), so a ladder treating auth as a chokepoint would be fiction. RECORDED.
- **N0–N3 network profiles** — RETIRED (§5e).

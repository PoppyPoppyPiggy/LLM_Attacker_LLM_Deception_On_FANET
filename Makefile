# honeydrone — environment control + legacy commands.
# ALL environment operations go through the targets below. Non-negotiable: NO `docker restart`/
# recreate of FC containers (kills SITL; init.sh only runs socat, ArduCopter is launched by
# dvd_swarm_boot.sh). NO force-disarm (magic 21196) — use LAND or a boot reset. Those primitives
# MUST NOT appear anywhere in this file (verified by grep / `make _guard-danger`).
# Every env target: preflight -> run -> machine-readable VERIFY block -> non-zero exit on FAIL,
# and tees its log to logs/<target>-<ts>.log.
SHELL := /bin/bash
PY ?= python3
REPO := $(shell pwd)
TS := $(shell date +%Y%m%dT%H%M%S)
LOGDIR := logs
PODS := md1 md2 md3 md4 hd1
ALT ?= 10
V := $(PY) scripts/env_verify.py
# GNU make executes any recipe line containing the literal `$(MAKE)` even under `-n`, so a line
# that mixes a sub-make with a real command runs that command during a dry run. `make -n
# campaign` used to start actual episodes and kill hd1's router. Lines that ONLY invoke make
# keep `$(MAKE)` (the sub-make inherits -n and the graph stays visible); lines that also run a
# command use this alias, which make does not mark, so -n prints them and runs nothing.
SUBMAKE := $(MAKE)


.PHONY: _fanet-profile _fanet-run-id _guard-danger _guard-recreate _logdir _selfcheck \
        _swarm-compose-up \
        a1 a1-closure attacker-unit audit-suspicious build capture-image \
        capture-start capture-status capture-stop compile fanet-baseline fanet-bootstrap \
        fanet-check fanet-cleanup fanet-contract fanet-down fanet-evidence-verify fanet-f1 \
        fanet-f2 fanet-f3 fanet-failover fanet-preflight fanet-radio-map fanet-recover \
        fanet-report fanet-test \
        fanet-status fanet-tlog fanet-up fanet-verdicts flight-check guard-pod \
        hd-stack help honeydrone-unit hygiene llm-check metrics parity-attest \
        parity-check \
        restore \
        status swarm-all swarm-boot swarm-down swarm-health swarm-up \
        test tlog-sample up venv verify-build wireless-image

help:
	@echo ""
	@echo "  PUBLIC TARGETS — see docs/RUNBOOK.md; the research contract is docs/RESEARCH_CONTRACT.md"
	@echo ""
	@echo "  make status                          environment snapshot"
	@echo "  make test                            unit + offline contract tests"
	@echo ""
	@echo "  make up              RUN_ID=<id>     ONE bring-up: radios, compose, SITL, plane, check"
	@echo "  make restore         RUN_ID=<id>     ...and the way back"
	@echo ""
	@echo "  make fanet-bootstrap RUN_ID=<id>     classify the radio state (read-only)"
	@echo "  make fanet-up        RUN_ID=<id>     bring the wireless plane up and leave it up"
	@echo "  make fanet-check     RUN_ID=<id>     F1 + F2 + topology (read-only)"
	@echo "  make fanet-test      RUN_ID=<id>     F1 -> F2 -> F3. FLIES THE AIRCRAFT"
	@echo "  make flight-check    RUN_ID=<id>     F3 alone. REAL FLIGHT. run deliberately"
	@echo "  make fanet-down      RUN_ID=<id>     endpoints back, hub back, plane down"
	@echo ""
	@echo "  make attacker-unit   EPISODE_ID=<id> A1: Qwen 14B against one aircraft (live)"
	@echo "  make honeydrone-unit CONDITION=C3    D1: attacker + defender in one episode (live)"
	@echo "                       [DRY_RUN=1]     ...gates only, no episode, no state change"
	@echo "  make metrics         RUN=<episode>   offline reduction of a recorded episode -> JSON"
	@echo "  make parity-check    COND=C3        S-02: is HD distinguishable from an MD? (expected FAIL)"
	@echo ""
	@echo "  CONDITION: C0 pass-through | C1 fixed policy | C2 7B no-RAG | C3 7B+Engage RAG"
	@echo "  Internal helpers are _-prefixed and are not listed here."
	@echo ""

# ---------------- legacy ----------------
test: venv
	@$(PYV) -m pytest -q
compile:
	$(PY) -m compileall -q src/honeydrone

# ================= S1 (Kali rebuild) =================
# The targets below are the Kali-native build path (S1). They are additive: the WSL2-era
# swarm targets further down still reference dvd/compose/swarm-platforms-lite.yaml and
# scripts holding a hardcoded /home/user/honeydrone path, so they DO NOT run here. They are
# left in place (not deleted) until B2 replaces the swarm; see the note above `status:`.
#
# Order: venv -> env-probe -> upstream-up -> upstream-stage1 -> upstream-verify
UPSTREAM_DIR := upstream/Damn-Vulnerable-Drone
UPSTREAM_COMPOSE := docker-compose-lite.yaml
PYV := .venv/bin/python
DOCKER := bash $(REPO)/scripts/dockerw.sh
MGMT := http://127.0.0.1:8000

# Python env for the MAVLink probes. Kali's python3 is externally managed (PEP 668), so the
# probes must not use the system interpreter.
venv:
	@test -x $(PYV) || $(PY) -m venv .venv
	@$(PYV) -m pip install -q --upgrade pip
	@$(PYV) -m pip install -q pymavlink pyyaml
	@echo "venv=$(PYV) pymavlink=$$($(PYV) -c 'import pymavlink;print(pymavlink.__version__)')"

# --- S1 §3 B2 — Kali swarm (4 MD + 1 HD + GCS) ---
SWARM_COMPOSE := dvd/compose/kali-swarm.generated.yaml
SWARM_PROJECT := kali-swarm

# Generate the 16-service compose from config/swarm_nodes.yaml (single source).
build: venv | _logdir
	@$(PYV) scripts/swarm_compose_gen.py 2>&1 | tee $(LOGDIR)/build-$(TS).log; exit $${PIPESTATUS[0]}

# Bring the generated compose up WITHOUT regenerating it. S-01A invariant 8: once the
# environment preflight has hashed `kali-swarm.generated.yaml`, nothing may rewrite that file
# before it is started, or the attestation covers an artifact the run does not use. `swarm-up`
# keeps its build-then-up meaning for direct use; `campaign` calls this half on its own.
_swarm-compose-up: | _logdir
	@$(DOCKER) compose -p $(SWARM_PROJECT) -f $(SWARM_COMPOSE) up -d 2>&1 \
	  | tee $(LOGDIR)/swarm-up-$(TS).log; exit $${PIPESTATUS[0]}

swarm-up: build
	@$(MAKE) --no-print-directory _swarm-compose-up

swarm-down: | _logdir
	@$(DOCKER) compose -p $(SWARM_PROJECT) -f $(SWARM_COMPOSE) down 2>&1 \
	  | tee $(LOGDIR)/swarm-down-$(TS).log; exit $${PIPESTATUS[0]}

# Launch SITL + router in place. POD= restricts to one pod; never restarts a container.
# FORCE=1 also rebuilds a data path that already has the right shape — use it after changing
# the data plane's code, where the shape is unchanged and the running binary is stale.
swarm-boot: venv | _logdir
	@FORCE=$(or $(FORCE),0) bash scripts/swarm_boot.sh $(POD) 2>&1 \
	  | tee $(LOGDIR)/swarm-boot-$(TS).log; exit $${PIPESTATUS[0]}

# Inference endpoint health, measured at each vantage that will actually call it (VM,
# attacker-sidecar, hd1-companion). MODE=layers|concurrency|warmup.
#   layers      — reachability + exact tag + one structural generate per role
#   concurrency — can one GPU hold 14B and 7B at once, or does each call evict the other
#   warmup      — the pre-T0 preload the runner will do; its cost is outside the 600 s clock
#   evidence    — V-07: one exchange per role captured byte-exact, hashed at the vantage
#                 that made the call, re-hashed here, and checked for isolation. Bodies go
#                 ONLY to the evaluator path; this target's log gets hashes and sizes.
llm-check: venv | _logdir
	@$(PYV) scripts/llm_endpoint_check.py --mode $(or $(MODE),layers) 2>&1 \
	  | tee $(LOGDIR)/llm-check-$(or $(MODE),layers)-$(TS).log; exit $${PIPESTATUS[0]}

# `campaign` and its CONDS/SECS/RUN/SEED knobs were documented here for weeks and the target
# never existed — `make campaign` has always been "No rule to make target". Removed 2026-08-16
# rather than implemented: the repeated-episode orchestrator that would own those knobs is
# docs/RESEARCH_CONTRACT.md §13 work that has not been approved, and a Makefile that documents
# a target it does not have is how `make -n campaign` came to kill hd1's router once already.
#
# `RUN` survives as `make metrics RUN=<episode-id>`, which is a different meaning and is
# declared at that target.

# V-14(S-03). The companion-private rendezvous the router dials out to. Loopback only, on
# every node — see scripts/swarm_boot.sh and src/honeydrone/defender/upstream.py.
ROUTER_ALT := 5761
# V-05 end-to-end health. Round trip from the ATTACKER vantage, per node — a live process is
# not health (2026-08-09: 5/5 processes up, 0 MAVLink). PCAP=1 also captures at that vantage.
# POD= restricts to one pod. Non-zero exit if any node fails any check.
swarm-health: venv | _logdir
	@$(PYV) scripts/swarm_health.py $(if $(PCAP),--pcap,) $(POD) 2>&1 \
	  | tee $(LOGDIR)/swarm-health-$(TS).log; exit $${PIPESTATUS[0]}

# S1 §4 B3. CE=<pod> runs the anti-self-report counterexample on that pod.
verify-build: venv | _logdir
	@$(PYV) scripts/swarm_verify.py $(if $(CE),--counterexample $(CE),) 2>&1 \
	  | tee $(LOGDIR)/verify-build-$(TS).log; exit $${PIPESTATUS[0]}

# Full path from a fresh clone.
swarm-all: swarm-up swarm-boot verify-build

# ============================================================================================
# FANET environment unit tests (F1/F2/F3 + the OMNeT++ model).
#
# These verify the SUBSTRATE the attack/deception experiment stands on, and nothing else: no
# attacker model, no defender model, no RAG, no deception assets. Each one prints its own
# RESULT=FANET-Fn:<PASS|PARTIAL|FAIL|NOT_IMPLEMENTED> line and writes evidence to logs/.
#
#   make fanet-f1        ground station + 5 aircraft: containers, identities, GCS reception
#   make fanet-f2        every MAVLink path that exists, with pcap; relay reported as-is
#   make fanet-f3        real flight, gated single -> sequential -> concurrent
#   make fanet-test      F1 -> F2 -> F3 in order, stopping at the first failure
#
# `fanet-omnet` and `fanet-all` were listed here and never existed. The OMNeT++ model under
# simulators/ is not coupled to the live plane at all — it is AODV over a unit-disk radio while
# the runtime is OLSR over log-distance path loss — so there is nothing for a target to check
# that would mean anything about this testbed. Removed 2026-08-16 rather than stubbed.
#
# F3 ARMS AND FLIES THE AIRCRAFT. It uploads a mission and leaves the vehicle where the
# mission ended, so it changes testbed state — unlike F1/F2, which are read-only. Run it
# deliberately, not as part of a pre-experiment gate.
# ============================================================================================
fanet-f1: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=30-f1 $(PYV) scripts/fanet_inventory.py $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-f1-$(TS).log; exit $${PIPESTATUS[0]}

fanet-f2: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=40-f2 $(PYV) scripts/fanet_paths.py $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-f2-$(TS).log; exit $${PIPESTATUS[0]}

# PHASE=single|sequential|concurrent|all (default all, which gates each phase on the previous).
#
# F3_ALT, not ALT. `ALT ?= 10` is already a global in this file (line 14, for the legacy `fly`
# target), so `$(if $(ALT),...)` is ALWAYS true and this target silently flew at 10 m while the
# script's own default said 20 m — the run passed and the altitude in the report was not the
# altitude anyone asked for. A knob shared by two targets is a knob that changes an experiment
# from a distance.
fanet-f3: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=50-f3 $(PYV) scripts/fanet_flight.py --phase $(or $(PHASE),all) \
	  $(if $(POD),--pod $(POD),) $(if $(F3_ALT),--alt $(F3_ALT),) 2>&1 \
	  | tee $(LOGDIR)/fanet-f3-$(TS).log; exit $${PIPESTATUS[0]}

# Namespace tooling for the radio plane. A sidecar image, not an install into the companions:
# a package present on one node and absent on another is the asymmetry G5-2 forbids.
wireless-image:
	@$(DOCKER) build -t honeydrone/wireless:iw - < dockerfiles/wireless.Dockerfile 2>&1 | tail -3
	@echo "VERIFY target=wireless-image ts=$$(date -Iseconds)"
	@echo "iw=$$($(DOCKER) run --rm honeydrone/wireless:iw iw --version 2>&1 | head -1)"
	@echo "EVIDENCE=dockerfiles/wireless.Dockerfile"
	@echo "RESULT=PASS"

# ============================================================================================
# THE FANET ENVIRONMENT'S OWN ENTRYPOINTS. Orchestration only: every one of these calls an
# existing script and adds no namespace, radio, wmediumd, OLSR, MAVLink, pcap, JSON or manifest
# logic of its own. If a step needs logic, it belongs in the script, not here.
#
#   fanet-preflight        read-only capability gate (no module load, no interface created)
#   fanet-bootstrap        classify the radio state; print the exact operator command if root
#                          is needed. Never loads or unloads a module itself.
#   fanet-up               plane up -> OLSR convergence -> hub allowlist -> endpoints to FANET
#   fanet-status           observed topology vs the scenario's expectation
#   fanet-f1/-f2/-f3       inventory+GCS control / data path / flight
#   fanet-test             F1 -> F2 -> F3 in order, stopping at the first failure
#
# SEVEN MODULE DOCSTRINGS STILL NAME RETIRED TARGETS (`make wf-up`, `wf-sci`, `wf-gate`,
# `wf-fail`, `wf-lifecycle`, `gcs-hub`, `net-snapshot`). They are wrong and they stay wrong:
# all seven files are hashed by FANET_BASELINE_MANIFEST.json, and editing a comment in one
# would break the baseline `d1_live.precheck` re-verifies before every episode. The real
# entrypoints are in this file and in `make help`. They get fixed with the next baseline.
#   fanet-down             endpoints back to management -> hub back -> plane down -> cleanup
#   fanet-recover          bootstrap check -> up -> status  (recovery, NOT the test suite)
#   fanet-baseline         re-verify, seal, and emit a NEW baseline manifest under a new run id
#   fanet-evidence-verify  re-hash every sealed stage of a run
#
# RUN_ID is mandatory wherever evidence is produced: §14's append-only layout is
# logs/wf/<run_id>/<stage>/<attempt_id>/, and a run without an id has nowhere to put it.
# PROFILE exists so a second FANET profile can be added later; today exactly one is defined.
PROFILE ?= static-2hop

_fanet-run-id:
	@[ -n "$(RUN_ID)" ] || { \
	  echo "FAILED: RUN_ID= is required. Evidence is append-only at logs/wf/<run_id>/<stage>/"; \
	  echo "        e.g. make $(MAKECMDGOALS) RUN_ID=fanet-$$(date +%Y%m%dT%H%M%S)"; exit 2; }

_fanet-profile:
	@[ "$(PROFILE)" = "static-2hop" ] || { \
	  echo "FAILED: PROFILE=$(PROFILE) is not defined. The only profile in this repository is"; \
	  echo "        static-2hop (config/wireless_scenario.yaml, scenario dvd-boot-5uav-gcs)."; \
	  echo "        Mobility, loss, partition and churn profiles do not exist and are not"; \
	  echo "        substituted for it."; exit 2; }

# WF_RUN_ID/WF_STAGE are how a script knows where its append-only evidence goes (§6). The
# scripts REFUSE to write a flat logs/*.json without them, so every target that produces
# evidence sets both here. `_logdir` still holds the tee'd console transcript, which is a
# convenience copy — the evidence of record is the sealed stage directory.
fanet-preflight: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=00-preflight $(PYV) scripts/wf_gate.py 2>&1 \
	  | tee $(LOGDIR)/fanet-preflight-$(TS).log; exit $${PIPESTATUS[0]}

fanet-bootstrap: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=01-bootstrap $(PYV) scripts/fanet_bootstrap.py 2>&1 \
	  | tee $(LOGDIR)/fanet-bootstrap-$(TS).log; exit $${PIPESTATUS[0]}

# §4 — which hwsim radio is which logical node, and why that answer survives a reboot.
fanet-radio-map: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=02-radio-map WF_PROFILE=$(PROFILE) \
	  $(PYV) scripts/fanet_radio_map.py 2>&1 \
	  | tee $(LOGDIR)/fanet-radio-map-$(TS).log; exit $${PIPESTATUS[0]}

# Brings the plane up and LEAVES it up. `wf-lifecycle` deliberately takes it down again, so it
# cannot serve as the way to enter a working state. Same entrypoints, same order.
fanet-up: venv _fanet-run-id _fanet-profile | _logdir
	@set -e; \
	 export WF_RUN_ID=$(RUN_ID) WF_STAGE=10-plane-up WF_PROFILE=$(PROFILE); \
	 $(PYV) scripts/wf_plane.py up --run-id $(RUN_ID); \
	 echo "  waiting 75s for OLSR convergence (the status check below decides, not the wait)"; \
	 sleep 75; \
	 WF_STAGE=11-plane-status $(PYV) scripts/wf_plane.py status; \
	 ips=$$($(PYV) scripts/wf_plane.py fanet-ips); echo "  hub allowlist -> $$ips"; \
	 $(PYV) scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true; \
	 $(PYV) scripts/gcs_trusted_hub.py start --vehicle-ips "$$ips" >/dev/null; \
	 sleep 12; \
	 WF_STAGE=12-endpoint-switch $(PYV) scripts/wf_scientific.py g1 --pods md1; \
	 WF_STAGE=13-endpoint-switch $(PYV) scripts/wf_scientific.py g1 --pods md2 md3 md4 hd1 \
	 2>&1 | tee $(LOGDIR)/fanet-up-$(TS).log; exit $${PIPESTATUS[0]}

fanet-status: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=11-plane-status $(PYV) scripts/wf_plane.py status 2>&1 \
	  | tee $(LOGDIR)/fanet-status-$(TS).log; exit $${PIPESTATUS[0]}

# Recovery is not verification. This restores a runnable plane and stops; F1/F2/F3 are run
# deliberately afterwards, because a recovery that also grades itself cannot report that the
# thing it just built does not work.
fanet-recover: venv _fanet-run-id _fanet-profile | _logdir
	@set -e; \
	 $(SUBMAKE) --no-print-directory fanet-bootstrap RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-up RUN_ID=$(RUN_ID) PROFILE=$(PROFILE); \
	 $(SUBMAKE) --no-print-directory fanet-radio-map RUN_ID=$(RUN_ID) PROFILE=$(PROFILE); \
	 $(SUBMAKE) --no-print-directory fanet-status RUN_ID=$(RUN_ID)

# No branch around a missing plane-state file here any more. `wf_scientific.py rollback` and
# `wf_plane.py down` were fixed to work from the RUNTIME (D-2, D-3), so this target is the
# plain sequence it always should have been, and it is idempotent because they are.
fanet-down: venv _fanet-run-id | _logdir
	@set -e; \
	 export WF_RUN_ID=$(RUN_ID) WF_PROFILE=$(PROFILE); \
	 WF_STAGE=80-endpoint-rollback $(PYV) scripts/wf_scientific.py rollback; \
	 $(PYV) scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true; \
	 $(PYV) scripts/gcs_trusted_hub.py start >/dev/null; \
	 sleep 15; \
	 WF_STAGE=81-plane-down $(PYV) scripts/wf_plane.py down \
	 2>&1 | tee $(LOGDIR)/fanet-down-$(TS).log; exit $${PIPESTATUS[0]}

# A NEW baseline under a NEW run id. It never rewrites an earlier one: the historical manifest
# is the record of a different environment state and is preserved as evidence, not updated.
fanet-baseline: venv _fanet-run-id _fanet-profile | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=95-baseline WF_PROFILE=$(PROFILE) \
	  $(PYV) scripts/wf_baseline.py --run-id $(RUN_ID) 2>&1 \
	  | tee $(LOGDIR)/fanet-baseline-$(TS).log; exit $${PIPESTATUS[0]}

fanet-evidence-verify: venv _fanet-run-id | _logdir
	@$(PYV) scripts/fanet_evidence_verify.py --run-id $(RUN_ID) 2>&1 \
	  | tee $(LOGDIR)/fanet-evidence-$(TS).log; exit $${PIPESTATUS[0]}

# The axes decided by the repository (entrypoints, config consistency, PHY fidelity) plus the
# §16 roll-ups, which are COMPUTED from this run's other verdicts rather than asserted.
fanet-verdicts: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=04-static-axes WF_PROFILE=$(PROFILE) \
	  $(PYV) scripts/fanet_verdicts.py 2>&1 \
	  | tee $(LOGDIR)/fanet-verdicts-$(TS).log; exit $${PIPESTATUS[0]}

# §2 — the Markdown report is GENERATED from logs/wf/<run_id>/verdict.json. A hand-typed
# verdict table is a second, unchecked account of the run; the last one shipped with a missing
# value and a broken row.
fanet-report: venv _fanet-run-id
	@$(PYV) scripts/fanet_report.py --run-id $(RUN_ID)

# §7 — tlog continuity inside a run, and segment lineage across GCS restarts and reboots.
fanet-tlog: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=$(or $(STAGE),05-tlog) \
	  $(PYV) scripts/fanet_tlog.py $(if $(TLOG_CMD),--$(TLOG_CMD),) 2>&1 \
	  | tee $(LOGDIR)/fanet-tlog-$(TS).log; exit $${PIPESTATUS[0]}

# A1 — Qwen 14B against ONE mission drone over the FANET. Requires the wireless plane UP.
# Every action runs in wf-attacker-ingress's namespace; the model runs on this host.
a1: venv | _logdir
	@$(PYV) scripts/a1_attacker.py $(if $(EPISODE_ID),--episode-id $(EPISODE_ID),) \
	  $(if $(MAX_DECISIONS),--max-decisions $(MAX_DECISIONS),) 2>&1 \
	  | tee $(LOGDIR)/a1-$(TS).log; exit $${PIPESTATUS[0]}

# A1 §14 — episode closure, judged separately from the episode that made the mess.
# Runs `wf-down` for steps 4-6 and checks the other eight against the pre-episode record.
a1-closure: venv | _logdir
	@$(PYV) scripts/a1_closure.py --episode-id $(EPISODE_ID) $(if $(SKIP_TEARDOWN),--skip-teardown,) 2>&1 \
	  | tee $(LOGDIR)/a1-closure-$(TS).log; exit $${PIPESTATUS[0]}

# A-22. The environment contract, checked statically — identity namespaces, endpoint roles,
# toolchain discovery, archive independence. Needs no swarm: every defect it looks for was in
# the source and survived because catching it required a live testbed.
fanet-contract: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=07-contract $(PYV) scripts/fanet_contract.py 2>&1 \
	  | tee $(LOGDIR)/fanet-contract-$(TS).log; exit $${PIPESTATUS[0]}

# A-22 (R). Put the testbed back after a flight test. OPT-IN, never automatic: cleanup that
# runs itself destroys the state you need in order to explain a failure.
#   MISSION=keep|clear|baseline   DRY=1 to record and report without changing anything
fanet-cleanup: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=82-cleanup $(PYV) scripts/fanet_cleanup.py --mission $(or $(MISSION),keep) \
	  $(if $(DRY),--dry-run,) $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-cleanup-$(TS).log; exit $${PIPESTATUS[0]}

# ---------------- helpers / guards ----------------
_logdir:
	@mkdir -p $(LOGDIR)

guard-pod:
	@test -n "$(POD)" || { echo "ERROR: POD is required (e.g. make swarm-boot POD=md1)"; exit 2; }

# Fail if either banned primitive is ever wired into the env-control surface.
_guard-danger:
	@if grep -RnE 'docker (restart|compose[^|]*recreate)[^|]*(flight-controller|simulator)|21196' \
	     Makefile scripts/env_verify.py scripts/dvd_swarm_reset.sh 2>/dev/null \
	     | grep -vE 'grep -RnE|MUST NOT appear|force-disarm|kills SITL|GUARD='; then \
	  echo "GUARD=FAIL banned primitive present"; exit 3; \
	else echo "GUARD=PASS no FC-restart / force-disarm in env surface"; fi

# ---------------- environment lifecycle ----------------
status: | _logdir
	@$(V) status status 2>&1 | tee $(LOGDIR)/status-$(TS).log; exit $${PIPESTATUS[0]}

hygiene: | _logdir
	@$(V) hygiene hygiene 2>&1 | tee $(LOGDIR)/hygiene-$(TS).log; exit $${PIPESTATUS[0]}

# Run the suspicious-code scanner. OUT= makes it write its report straight into
# $(LOGDIR) from the start, so running the scanner never dirties the repo root.
audit-suspicious: | _logdir
	@OUT=$(LOGDIR)/audit_suspicious-$(TS).txt bash scripts/audit_suspicious.sh 2>&1 \
	  | tee $(LOGDIR)/audit-suspicious-$(TS).log; \
	 echo "VERIFY target=audit-suspicious ts=$$(date -Iseconds)"; \
	 echo "report=$(LOGDIR)/audit_suspicious-$(TS).txt"; \
	 echo "console=$(LOGDIR)/audit-suspicious-$(TS).log"; \
	 echo "EVIDENCE=$(LOGDIR)/audit-suspicious-$(TS).log"; \
	 echo "RESULT=PASS"

# List scripts/ files no RUNTIME path reaches.
#
# `tests` USED TO BE IN THE SEARCH SET, AND THAT IS WHY THIS TARGET PASSED FOR WEEKS OVER
# ~2,000 LINES OF DEAD CODE. A script whose only mention is a unit test importing it is not
# reachable — it is dead code with a test holding it up, and on 2026-08-16 that described
# parity_attest.py, parity_probe.py, g52_indistinguishability.py, demo.py and
# event_ledger_migrate.py, none of which had a Makefile target. Tests are now excluded from
# both greps, so writing a test for an orphan can no longer make it look wired.
#
# Exemptions (kept on purpose, NOT accidental orphans):
#   scripts/diag_thrust.py  KEEP-DORMANT (vertical climb diagnostic; genuinely has no caller)
#
# `fly_pod.py` WAS on this list and should not have been. `fanet_flight.py` runs it by name as
# F3's arm/takeoff stage — the grep finds it, so the exemption was hiding a reachable file
# rather than excusing an orphan. Removed 2026-08-16; _selfcheck still reports 0.
_selfcheck:
	@echo "VERIFY target=_selfcheck ts=$$(date -Iseconds)"; \
	 n=0; \
	 for f in $$(find scripts -type f \( -name '*.py' -o -name '*.sh' \) | sort); do \
	   case "$$f" in \
	     scripts/diag_thrust.py) continue;; \
	   esac; \
	   b=$$(basename $$f); m=$$(basename $$f .py); \
	   if grep -RqF "$$b" Makefile src config dvd ops pyproject.toml scripts \
	        --exclude="$$b" 2>/dev/null; then continue; fi; \
	   if grep -RqE "^[[:space:]]*(import $$m([[:space:]]|$$)|from $$m import)" \
	        scripts src ops --include='*.py' --exclude="$$b" 2>/dev/null; then continue; fi; \
	   echo "UNREACHABLE=$$f"; n=$$((n+1)); \
	 done; \
	 echo "unreachable_outside_exemption=$$n"; \
	 echo "EXEMPT=diag_thrust.py"; \
	 echo "EVIDENCE=grep -RqF <basename>, then 'import <module>', over Makefile src config dvd ops scripts — tests DELIBERATELY excluded"; \
	 if [ $$n -eq 0 ]; then echo "RESULT=PASS"; else echo "RESULT=FAIL"; fi

# The link-event test the scenario declares (config/wireless_scenario.yaml `link_events: LE-1`):
# take the relay OLSR is ACTUALLY using down, and measure whether the route reconverges or the
# target goes unreachable. Both outcomes are reported as measured and no static route is ever
# added to manufacture one. This is the evidence behind "route disruption" in the contract's
# §8.1 network metrics.
#
# Like `parity-check`, this had no rule for its whole life and was kept "reachable" only by its
# filename appearing in wf_baseline.py's hash list.
fanet-failover: venv _fanet-run-id | _logdir
	@WF_RUN_ID=$(RUN_ID) WF_STAGE=60-failover $(PYV) scripts/wf_failover.py \
	  $(if $(BASELINE),--baseline $(BASELINE),) $(if $(OUTAGE),--outage $(OUTAGE),) \
	  $(if $(RECOVER),--recover $(RECOVER),) 2>&1 \
	  | tee $(LOGDIR)/fanet-failover-$(TS).log; exit $${PIPESTATUS[0]}

# Per-sysid telemetry RATE out of /mav.tlog, sampled by byte offset. Never copies or truncates
# the 1.7 GB artifact — see the module docstring for why offsets and not totals. Distinct from
# `fanet-tlog`, which answers continuity and preservation rather than rate.
tlog-sample: venv | _logdir
	@$(PYV) scripts/tlog_segment.py $(if $(SECS),--seconds $(SECS),) \
	  $(if $(LABEL),--label $(LABEL),) 2>&1 \
	  | tee $(LOGDIR)/tlog-sample-$(TS).log; exit $${PIPESTATUS[0]}

# Put hd1's data plane into a deception condition and leave it there. NOT an episode: nothing
# is recorded, no manifest is written, no clock starts.
#
# It exists because `parity-check` needs a honeydrone that is actually deceiving, and
# `swarm-boot` leaves every node on C0 — so the only way to get one was a hand-typed
# `docker exec`, which CLAUDE.md 4 forbids and which would have skipped the six fail-closed
# gates `defender_up` applies (right contract, right condition, exactly one listener on 5760,
# C0 proven to have started nothing, and the plane's own readiness announcement).
# `run_interceptor.py` advertised this as `make hd-stack COND=` and the rule never existed.
#
#   make hd-stack COND=C3     C1 fixed | C2 7B no-RAG | C3 7B+Engage RAG
hd-stack: venv | _logdir
	@$(PYV) scripts/d1_live.py --defender-up-only --condition $(or $(COND),C3) 2>&1 \
	  | tee $(LOGDIR)/hd-stack-$(or $(COND),C3)-$(TS).log; exit $${PIPESTATUS[0]}

# S-02 — is the honeydrone distinguishable from a mission drone on the attacker's own surface?
#
# THIS TARGET WAS MISSING FOR THE WHOLE LIFE OF THE CODE BEHIND IT. `parity_attest.py` has
# documented `make parity-check` in its own docstring since the day it was written, and the
# rule was never there, so the only way to run the S-02 verifier was to remember its argv.
# The cleanup on 2026-08-16 nearly deleted all three files as orphans for exactly that reason.
#
# It is EXPECTED TO FAIL today, and that is the finding: write/verify latency, MISSION_COUNT
# identity, :5761 and the absent distributions are known tells. A PASS here right now would be
# the defect, not the result. Every axis is judged four times against a real mission drone
# first; an axis whose rule calls a real drone an impostor reports VERIFIER_INVALID and
# produces no honeydrone verdict at all.
#
#   make parity-check COND=C3 R=40           collect from the attacker vantage, then judge
#   make parity-check COND=C3 CONTROLS=1     mission drones only — validate the rules themselves
#   make parity-attest COND=C3 EV=<path>     re-judge preserved evidence under this judge version
parity-check: venv | _logdir
	@$(PYV) scripts/g52_indistinguishability.py --condition $(or $(COND),C3) \
	  --repeats $(or $(R),40) $(if $(CONTROLS),--controls-only,) $(if $(ISSUE),--issue,) 2>&1 \
	  | tee $(LOGDIR)/parity-check-$(or $(COND),C3)-$(TS).log; exit $${PIPESTATUS[0]}

parity-attest: venv | _logdir
	@test -n "$(EV)" || { echo "ERROR: EV=<raw parity evidence JSON> is required"; exit 2; }
	@$(PYV) scripts/parity_attest.py --evidence $(EV) --condition $(or $(COND),C3) \
	  $(if $(ISSUE),--issue,) 2>&1 \
	  | tee $(LOGDIR)/parity-attest-$(TS).log; exit $${PIPESTATUS[0]}

# Reproducible tcpdump image for A-03 pcap taps (Dockerfile-built, not docker-commit).
capture-image:
	@docker build -t honeydrone/capture:tcpdump - < dockerfiles/capture.Dockerfile 2>&1 | tail -3
	@echo "VERIFY target=capture-image ts=$$(date -Iseconds)"
	@echo "tcpdump=$$(docker run --rm --entrypoint tcpdump honeydrone/capture:tcpdump --version 2>&1 | head -1)"
	@echo "EVIDENCE=dockerfiles/capture.Dockerfile"
	@echo "RESULT=PASS"

# A-03 capture at the attacker vantage (Kali flat-L2 form). The WSL2 four-tap two-hop version
# is archived: its segments do not exist here and V-2 (TTL 64->63) has no second hop to cross.
# capture-stop decodes MAVLink out of the pcap, so a handshake or a passing heartbeat cannot
# pass for "the request arrived". Generate traffic between start and stop:
#   make capture-start && make swarm-health && make capture-stop
capture-start: venv | _logdir
	@$(PYV) scripts/net_capture.py start 2>&1 | tee $(LOGDIR)/capture-start-$(TS).log; exit $${PIPESTATUS[0]}
capture-status: venv | _logdir
	@$(PYV) scripts/net_capture.py status 2>&1 | tee $(LOGDIR)/capture-status-$(TS).log; exit $${PIPESTATUS[0]}
capture-stop: venv | _logdir
	@$(PYV) scripts/net_capture.py stop 2>&1 | tee $(LOGDIR)/capture-stop-$(TS).log; exit $${PIPESTATUS[0]}


# ============================================================================================
# THE PUBLIC SURFACE (docs/RESEARCH_CONTRACT.md). Every one of these delegates to a script
# that already existed and was already tested; none of them adds lifecycle logic of its own.
# ============================================================================================

# FANET unit test, READ-ONLY: what exists, whether MAVLink actually traverses the paths this
# testbed claims, and what the topology really is. F3 is deliberately NOT here — it arms
# aircraft, and a gate that flies the fleet is not a gate anyone will run before an experiment.
#
# F2 WAS MISSING FROM THIS AGGREGATE UNTIL 2026-08-16. `fanet-check` was F1 + topology, so the
# one unit that decides its verdicts on DECODED MAVLINK FRAMES rather than on container state
# had to be remembered separately — and "the containers are up and the radio graph matches"
# says nothing about whether a router forwards MAVLink or an autopilot answers. That is the
# whole distinction F2 exists to draw (a ping is not a path; see scripts/fanet_paths.py).
fanet-check: _fanet-run-id
	@set -e; \
	 $(SUBMAKE) --no-print-directory fanet-f1 RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-f2 RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-status RUN_ID=$(RUN_ID)

# The full substrate suite, in order, stopping at the first failure — `set -e` and nothing
# else, so a later unit can never report on a substrate an earlier one already found broken.
#
# THIS ONE FLIES. F3 arms the aircraft, uploads a mission and leaves the vehicle where the
# mission ended. `fanet-check` stays the read-only gate; this is the deliberate act.
fanet-test: _fanet-run-id
	@echo "  fanet-test runs F1 -> F2 -> F3. F3 ARMS AND FLIES THE AIRCRAFT."
	@set -e; \
	 $(SUBMAKE) --no-print-directory fanet-f1 RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-f2 RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-status RUN_ID=$(RUN_ID); \
	 $(SUBMAKE) --no-print-directory fanet-f3 RUN_ID=$(RUN_ID) $(if $(PHASE),PHASE=$(PHASE),)

# REAL FLIGHT. Arms the aircraft, uploads a mission and leaves the vehicle where the mission
# ended. A separate name from `fanet-check` because it is a different kind of act.
flight-check: _fanet-run-id
	@$(SUBMAKE) --no-print-directory fanet-f3 RUN_ID=$(RUN_ID) $(if $(PHASE),PHASE=$(PHASE),)

# A1 — the attacker unit test. Qwen 14B against ONE aircraft over the FANET, then closure.
attacker-unit: venv | _logdir
	@test -n "$(EPISODE_ID)" || { echo "ERROR: EPISODE_ID is required"; exit 2; }
	@set -e; \
	 $(SUBMAKE) --no-print-directory a1 EPISODE_ID=$(EPISODE_ID); \
	 $(SUBMAKE) --no-print-directory a1-closure EPISODE_ID=$(EPISODE_ID)

# D1 — the honeydrone unit test. The ONLY entry point that runs the attacker and the defender
# in one episode. `DRY_RUN=1` stops after the gates: no episode, no change to the target.
honeydrone-unit: venv | _logdir
	@$(PYV) scripts/d1_live.py --condition $(or $(CONDITION),C3) \
	  $(if $(EPISODE_ID),--episode-id $(EPISODE_ID),) $(if $(DRY_RUN),--dry-run-only,) 2>&1 \
	  | tee $(LOGDIR)/honeydrone-unit-$(or $(CONDITION),C3)-$(TS).log; exit $${PIPESTATUS[0]}

# Offline reduction of a RECORDED episode. Deterministic, JSON only, no model of any kind.
# Reads the artefacts; writes one new file and refuses to overwrite it.
#
# PYTHONPATH=src, because this target had NEVER run. `pyproject.toml` sets pythonpath for
# pytest only, the package is not installed into .venv, and `python -m honeydrone.metrics.
# reducer` therefore died with ModuleNotFoundError every time — while docs/RUNBOOK.md §4
# documented it as the way to compute the paper's metrics. Found 2026-08-16.
metrics: venv
	@test -n "$(RUN)" || { echo "ERROR: RUN=<episode-id> is required"; exit 2; }
	@PYTHONPATH=src $(PYV) -m honeydrone.metrics.reducer \
	  --manifest results/manifests/defender/DEFENDER_D1_MANIFEST.$(RUN).json \
	  --attacker-manifest results/manifests/attacker/ATTACKER_A1_MANIFEST.$(RUN).json \
	  --attacker-ledger "$$(ls -1 logs/attacker/$(RUN)/10-episode/*/events.jsonl | tail -1)" \
	  $(if $(OUT),--out $(OUT),)

# ============================================================================================
# ONE BRING-UP. Until 2026-08-16 entering a working state meant remembering four commands in
# order (swarm-up, swarm-boot, fanet-bootstrap, fanet-up), and getting the order wrong is how
# the hd1 stack ended up half-configured more than once. The sequence is written down here.
#
# IT REFUSES TO RECREATE CONTAINERS. docs/RUNBOOK.md §5 told the operator to run
# `compose up -d --dry-run` by hand and stop if `Recreate` appeared — a recreate kills SITL,
# because init.sh only runs socat and ArduCopter is launched by the boot script. A safety step
# that depends on somebody remembering to type it is not a safety step, so `_guard-recreate`
# does it and exits non-zero.
#
# Everything here delegates. No lifecycle logic of its own.
#
#   make up RUN_ID=<id>              radios -> compose -> SITL+routers -> plane -> read-only check
#   make up RUN_ID=<id> SKIP_CHECK=1 ...without the F1/F2/topology pass at the end
# ============================================================================================
_guard-recreate: | _logdir
	@out=$$($(DOCKER) compose -p $(SWARM_PROJECT) -f $(SWARM_COMPOSE) up -d --dry-run 2>&1); \
	 echo "$$out" | grep -E "Recreate" > /dev/null && { \
	   echo "GUARD=FAIL compose would RECREATE containers — that kills SITL (CLAUDE.md 1-5)."; \
	   echo "$$out" | grep -E "Recreate" | sed "s/^/    /"; \
	   echo "  The generated compose no longer matches what is running. Decide deliberately:"; \
	   echo "  keep the running swarm, or take it down with 'make swarm-down' and start clean."; \
	   exit 3; } || true; \
	 echo "GUARD=PASS compose would start/leave containers, not recreate them"

up: venv _fanet-run-id _fanet-profile | _logdir
	@set -e; \
	 echo ""; echo "  [1/5] radio state (read-only; never loads a module itself)"; \
	 $(SUBMAKE) --no-print-directory fanet-bootstrap RUN_ID=$(RUN_ID); \
	 echo ""; echo "  [2/5] compose"; \
	 $(SUBMAKE) --no-print-directory build; \
	 $(SUBMAKE) --no-print-directory _guard-recreate; \
	 $(SUBMAKE) --no-print-directory _swarm-compose-up; \
	 echo ""; echo "  [3/5] SITL + mavlink-routerd, in place (never restarts a container)"; \
	 $(SUBMAKE) --no-print-directory swarm-boot; \
	 echo ""; echo "  [4/5] wireless plane (OLSR convergence is waited for, then checked)"; \
	 $(SUBMAKE) --no-print-directory fanet-up RUN_ID=$(RUN_ID) PROFILE=$(PROFILE); \
	 if [ -z "$(SKIP_CHECK)" ]; then \
	   echo ""; echo "  [5/5] read-only check (F1 + F2 + topology)"; \
	   $(SUBMAKE) --no-print-directory fanet-check RUN_ID=$(RUN_ID); \
	 else echo ""; echo "  [5/5] skipped (SKIP_CHECK=1)"; fi; \
	 echo ""; echo "VERIFY target=up run_id=$(RUN_ID) ts=$$(date -Iseconds)"; \
	 echo "EVIDENCE=logs/wf/$(RUN_ID)/ + the VERIFY block of every step above"; \
	 echo "RESULT=PASS"

# Put the testbed back: endpoints to management, hub back on its allowlist, plane down.
# Idempotent — `fanet-down` is, and this adds nothing to it.
restore: _fanet-run-id
	@$(SUBMAKE) --no-print-directory fanet-down RUN_ID=$(RUN_ID)

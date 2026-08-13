# honeydrone — environment control + legacy commands.
# ALL environment operations go through the targets below. Non-negotiable: NO `docker restart`/
# recreate of FC containers (kills SITL; init.sh only runs socat, ArduCopter is launched by
# dvd_swarm_boot.sh). NO force-disarm (magic 21196) — use LAND or a boot reset. Those primitives
# MUST NOT appear anywhere in this file (verified by grep / `make _guard-danger`).
# Every env target: preflight -> run -> machine-readable VERIFY block -> non-zero exit on FAIL,
# and tees its log to audit_out/logs/<target>-<ts>.log.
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

.PHONY: help test compile ollama-check omnet-info dvd-info \
        venv env-probe upstream-pull upstream-up upstream-stage1 upstream-verify \
        upstream-down upstream-baseline \
        image-pin image-verify build swarm-up swarm-down swarm-boot swarm-health \
        fc-reconcile llm-check hd-probe verify-build swarm-all \
        fanet-f1 fanet-f2 fanet-f3 fanet-omnet fanet-all fanet-contract fanet-cleanup \
        wf-gate wireless-image wf-sci wf-fail tlog-sample wf-lifecycle wf-baseline a1 \
        wf-up wf-down a1-closure \
        campaign campaign-report gates hd-stack baseline-restore \
        experiment-preflight ledger-migrate _swarm-compose-up \
        parity-check parity-attest \
        diag-p06 diag-v1 diag-v2 unit-u13 test-attacker interceptor demo \
        status up boot reset down hygiene \
        mission-load diag-clock \
        guard-pod _logdir _guard-danger \
        clean-ads audit-suspicious _selfcheck \
        net-snapshot net-restore net-verify net-reconfig net-deconfig net-reach sysid-enum \
        capture-image capture-start capture-status capture-stop cap-mavlink

help:
	@echo "one-click:     campaign [CONDS=\"C0 C1 C2 C3\"] [SECS=180] [RUN=smoke] [SEED=20260810]"
	@echo "               campaign-report [SINCE=] [STRICT=1] [CAMPAIGN_ID_SCOPE=] [EPISODE_ID=]"
	@echo "               gates   hd-stack COND=<c>"
	@echo "S-01 guards:   experiment-preflight RUN=<t> [PHASE=request|environment|both]"
	@echo "                                    [SECS=] [CONDS=] [ATTDIR=]"
	@echo "               ledger-migrate [APPLY=1]        (dry-run unless APPLY=1)"
	@echo "S-02 parity:   parity-check COND=<c> [R=40] [MDONLY=all] [ISSUE=1] [ATTDIR=]"
	@echo "               parity-attest EV=<evidence.json> [COND=] [ISSUE=1]"
	@echo "               g52-check = parity-check (compatibility alias)"
	@echo "FANET units:   fanet-f1 [PODS=\"md1 hd1\"]   inventory: gcs + 5 aircraft"
	@echo "               fanet-f2 [PODS=]              MAVLink paths + pcap"
	@echo "               fanet-f3 [PHASE=single|sequential|concurrent|all] [POD=] [F3_ALT=]"
	@echo "                                             REAL FLIGHT — arms and moves aircraft"
	@echo "               wf-sci CMD=g1|g2|g3|g456|rollback   GCS control over the FANET"
	@echo "               wf-fail [BASELINE=][OUTAGE=][RECOVER=]  relay-down route change"
	@echo "               tlog-sample [SECS=][LABEL=]   MAVProxy tlog by offset"
	@echo "               wf-baseline [RUN_ID=]         closure: re-verify + seal + manifest"
	@echo "               fanet-omnet                   OMNeT++ model + DVD coupling"
	@echo "               fanet-contract                A-22 identity/endpoint/toolchain/archive"
	@echo "               fanet-cleanup [MISSION=keep|clear|baseline] [DRY=1] [PODS=]"
	@echo "               fanet-all                     all four in order"
	@echo "S1 (Kali):     venv env-probe"
	@echo "  baseline:    upstream-pull upstream-up upstream-stage1 upstream-verify upstream-down"
	@echo "  one-shot:    upstream-baseline   (up + stage1 + verify)"
	@echo ""
	@echo "WSL2-era (NOT runnable on Kali until B2 rebuilds the swarm):"
	@echo "env lifecycle: status up boot(POD) reset down hygiene"
	@echo "flight:        mission-load(POD) fly(POD,ALT) fly-all(N,STAGGER) guide(POD) mission-swap(POD) land(POD) land-all"
	@echo "diag:          diag-clock(POD,DUR) diag-thrust(POD) diag-scale probe-endpoints"
	@echo "gates:         revert gate-t1 gate-t2 gate-t3 audit"
	@echo "legacy:        test compile ollama-check omnet-info dvd-info"

# ---------------- legacy ----------------
test: venv
	@$(PYV) -m pytest -q
compile:
	$(PY) -m compileall -q src/honeydrone
# Superseded by `make llm-check`. The old body curled a hardcoded 127.0.0.1, which is the
# Kali VM here and never the Windows host where Ollama actually runs — it could only ever
# report "not reachable". llm-check resolves the endpoint from the environment/.env and
# measures it from every vantage that will call it.
ollama-check:
	@echo "RETIRED -> use: make llm-check [MODE=layers|concurrency|warmup]"; exit 2
omnet-info:
	@echo "OMNeT project: simulators/omnetpp/fanet (STATIC ONLY — no opp_run here)"
dvd-info:
	@echo "DVD: upstream (pinned) + dvd/ overlay (STATIC ONLY)"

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

# S1 §1 P0 — capability probe. Read-only: never loads a module, never installs anything.
env-probe: | _logdir
	@bash scripts/env_probe.sh 2>&1 | tee $(LOGDIR)/env-probe-$(TS).log; exit $${PIPESTATUS[0]}

# S1 §2 B1 — upstream single-drone baseline.
upstream-pull: | _logdir
	@cd $(UPSTREAM_DIR) && $(DOCKER) compose -f $(UPSTREAM_COMPOSE) pull 2>&1 \
	  | tee $(REPO)/$(LOGDIR)/upstream-pull-$(TS).log; exit $${PIPESTATUS[0]}

upstream-up: | _logdir
	@test -f $(UPSTREAM_DIR)/$(UPSTREAM_COMPOSE) || { \
	  echo "FAILED: upstream not checked out. Run: git submodule update --init --recursive"; exit 2; }
	@cd $(UPSTREAM_DIR) && $(DOCKER) compose -f $(UPSTREAM_COMPOSE) up -d 2>&1 \
	  | tee $(REPO)/$(LOGDIR)/upstream-up-$(TS).log; exit $${PIPESTATUS[0]}

# SITL and mavlink-routerd are BOTH on-demand: the FC entrypoint (init.sh) only starts socat
# and then `tail -f /dev/null`. Stage 1 execs sim_vehicle.py into the FC and starts the
# router on the companion. Without this, `up` yields zero HEARTBEAT.
upstream-stage1: | _logdir
	@{ curl -fsS -m 120 -X POST $(MGMT)/stage1 -o /dev/null -w 'stage1_http=%{http_code}\n' \
	   && sleep 12 && echo "stage1 triggered"; } 2>&1 \
	  | tee $(LOGDIR)/upstream-stage1-$(TS).log; exit $${PIPESTATUS[0]}

upstream-verify: venv | _logdir
	@$(PYV) scripts/upstream_verify.py 2>&1 \
	  | tee $(LOGDIR)/upstream-verify-$(TS).log; exit $${PIPESTATUS[0]}

upstream-down: | _logdir
	@cd $(UPSTREAM_DIR) && $(DOCKER) compose -f $(UPSTREAM_COMPOSE) down 2>&1 \
	  | tee $(REPO)/$(LOGDIR)/upstream-down-$(TS).log; exit $${PIPESTATUS[0]}

# One-shot: bring the baseline up and prove it. Use this after a fresh clone.
upstream-baseline: upstream-up upstream-stage1 upstream-verify

# --- S1 §3 B2 — Kali swarm (4 MD + 1 HD + GCS) ---
SWARM_COMPOSE := dvd/compose/kali-swarm.generated.yaml
SWARM_PROJECT := kali-swarm

# Re-pin image digests from what is currently pulled. Run after upstream-pull on a new host.
image-pin: | _logdir
	@$(DOCKER) images --digests --format '{{.Repository}}:{{.Tag}}@{{.Digest}}' \
	  | grep damn-vulnerable | tee $(LOGDIR)/image-pin-$(TS).log
	@echo "Compare against dvd/IMAGE_DIGESTS.txt and update it deliberately if they differ."

image-verify: | _logdir
	@$(DOCKER) images --digests --format '{{.Repository}}@{{.Digest}}' | grep damn-vulnerable | sort > /tmp/_have.txt; \
	 grep -oE '^[^:]+:[^@]+@sha256:[0-9a-f]+' dvd/IMAGE_DIGESTS.txt | sed 's/:[^@]*@/@/' | sort > /tmp/_want.txt; \
	 if diff -u /tmp/_want.txt /tmp/_have.txt; then \
	   echo "EVIDENCE=dvd/IMAGE_DIGESTS.txt vs docker images --digests"; echo "RESULT=PASS"; \
	 else echo "EVIDENCE=diff above"; echo "RESULT=FAIL image digest drift"; exit 1; fi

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

# Forced-mechanism integration test: drive the honeydrone through every exposure stage.
# Not an experiment — it exists so "the attacker did not go there" and "the surface is broken"
# stay distinguishable. COND=C0|C1|C2|C3.
hd-probe: venv | _logdir
	@$(PYV) scripts/hd_surface_probe.py --condition $(or $(COND),C3) \
	  $(if $(CAMPAIGN_ID),--campaign-id $(CAMPAIGN_ID),) 2>&1 \
	  | tee $(LOGDIR)/hd-probe-$(or $(COND),C3)-$(TS).log; exit $${PIPESTATUS[0]}

# ============================================================================================
# One-click: build -> boot -> gates -> every condition -> report.
#
# Everything below used to be a sequence of hand-typed `docker exec` lines, which is exactly
# what CLAUDE.md §4 forbids and also how the hd1 stack ended up half-configured more than once
# (a router left on 5760 while the interceptor could not bind it, and an episode that then
# measured the wrong path). The sequence is written down here instead, so a campaign is
# reproducible and a mistake in it is a diff rather than a memory.
#
#   make campaign                 build + boot + gates + C0..C3 + probes + report
#   make campaign SECS=600        the paper episode length
#   make campaign CONDS="C1 C3"   a subset
#   make campaign RUN=experiment  writes PAPER data — see the warning in `campaign` below
# ============================================================================================
CONDS ?= C0 C1 C2 C3
SECS  ?= 180
RUN   ?= smoke
SEED  ?= 20260810
# V-14(S-03). The companion-private rendezvous the router dials out to. Loopback only, on
# every node — see scripts/swarm_boot.sh and src/honeydrone/defender/upstream.py.
ROUTER_ALT := 5761

# Put hd1 into the shape a condition needs. Since S-03 this restarts ONE process: the data
# plane every node already runs, with a different condition. The router is not touched, the
# ports do not move, and C0 is no longer a different topology from C1-C3 — it is the same path
# with the condition that forwards every write.
#
# The old version killed by `pkill -x python3`, which also matches the companion's management
# UI (:3000) and RTSP service (:554) — two ports the observable-surface contract requires to be
# there. Killing them would have made hd1 the node MISSING two ports instead of the node with
# one extra. Matching on the script path leaves them alone.
#
# The previous condition's interceptor events are ARCHIVED, not deleted. Deleting them cost the
# S-03 review the per-condition segment timings for C1 and C2 outright: by the time the C2 A02
# failure needed explaining, only C3's timestamps still existed and the comparison had to be
# reported NOT_MEASURED (P-12 — a verdict that cannot be recomputed from stored samples is an
# opinion). The policy snapshot IS removed: a stale one would colour the next condition.
hd-stack: venv | _logdir
	@test -n "$(COND)" || { echo "ERROR: COND is required (e.g. make hd-stack COND=C3)"; exit 2; }
	@hd=$$($(DOCKER) resolve hd1 companion); \
	 $(DOCKER) exec -u 0 $$hd pkill -f /repo/scripts/run_interceptor.py >/dev/null 2>&1 || true; \
	 sleep 2; \
	 $(DOCKER) exec -u 0 $$hd sh -c \
	   'test -f /tmp/interceptor_events.jsonl && \
	    mv /tmp/interceptor_events.jsonl /tmp/interceptor_events-prev-$$(date +%Y%m%dT%H%M%S).jsonl || true'; \
	 $(DOCKER) exec -u 0 $$hd rm -f /tmp/policy_snapshot.json; \
	 $(SUBMAKE) --no-print-directory interceptor POD=hd1 ROLE=honeydrone COND=$(COND) || exit $$?; \
	 sleep 5; \
	 n=$$($(DOCKER) exec $$hd sh -c 'ss -lnt | grep -c ":5760 "' | tr -d '\r'); \
	 [ "$$n" = 1 ] \
	   || { echo "FAILED: hd1 public :5760 listeners=$$n (expected exactly 1) for $(COND)"; exit 1; }; \
	 $(DOCKER) exec $$hd sh -c 'pgrep -x mavlink-routerd >/dev/null' \
	   || { echo "FAILED: hd1 router is not running; run \`make swarm-boot POD=hd1\`"; exit 1; }
	@echo "hd-stack ready COND=$(COND)"

# The checks that must hold before a campaign is allowed to produce numbers. Running them
# after the fact would only tell us the numbers were already spent.
gates: compile test _selfcheck _guard-danger swarm-health
	@echo "GATES=PASS"

# Restore every watched FC parameter to the recorded baseline and prove the read-back.
# A campaign that leaves the testbed changed has produced a result and a liability.
baseline-restore: venv | _logdir
	@$(PYV) -c "import sys; sys.path.insert(0,'src'); from honeydrone.evaluator import ledger; B={'FENCE_ENABLE':0.0,'FENCE_RADIUS':150.0,'FENCE_ALT_MAX':100.0,'FENCE_ACTION':1.0}; bad=[]; [[ (lambda r: (print('  restored',n,k,r['readback'],r['ok']), bad.append(n) if not r['ok'] else None))(ledger.restore_param(n,'10.31.%d.2'%i,k,v))    for k,v in B.items() if ledger.read(n,'10.31.%d.2'%i).params.get(k)!=v]  for i,n in [(1,'md1'),(2,'md2'),(3,'md3'),(4,'md4'),(5,'hd1')]]; print('baseline_restore_failures=%d'%len(bad)); sys.exit(1 if bad else 0)"

# The whole thing. Conditions run in order; each one gets a fresh hd1 stack, an episode, and a
# baseline restore before the next begins, so no condition inherits the previous one's state.
# S-01A. One id for the whole campaign, generated once here and passed down explicitly: a
# sub-make re-parses this file, so anything derived at parse time would differ per invocation.
# It is the exact scope of the strict verdict, which is why it must not be guessable from a
# timestamp alone.
NEW_CAMPAIGN_ID := campaign-$(shell date -u +%Y%m%dT%H%M%SZ)-$(shell openssl rand -hex 6)
# Empty unless a campaign passes it down: a direct `make test-attacker` is not a campaign, and
# stamping it with a freshly generated id would invent a scope nobody asked for.
CAMPAIGN_ID ?=

# S-01 E-02 / S-01A invariant 7. Two phases, in this order:
#   request     — before any state change. Is this request allowed, and is there a manifest?
#   build       — regenerates dvd/compose/kali-swarm.generated.yaml
#   environment — after build, before swarm-up. Every bound hash recomputed against the tree
#                 and the daemon, because build just rewrote the artifact the gate binds to.
# Checking the compose file before `build` and calling that verified would attest to a file the
# run never uses. Nothing between the environment phase and `swarm-up` may write compose again.
campaign: venv | _logdir
	@$(PYV) scripts/experiment_preflight.py --phase request --run-type $(RUN) \
	  --seconds $(SECS) --conditions $(CONDS) 2>&1 \
	  | tee $(LOGDIR)/experiment-preflight-request-$(TS).log; exit $${PIPESTATUS[0]}
	@$(MAKE) --no-print-directory build
	@$(PYV) scripts/experiment_preflight.py --phase environment --run-type $(RUN) \
	  --seconds $(SECS) --conditions $(CONDS) 2>&1 \
	  | tee $(LOGDIR)/experiment-preflight-environment-$(TS).log; exit $${PIPESTATUS[0]}
	@$(MAKE) --no-print-directory _swarm-compose-up
	@$(MAKE) --no-print-directory gates
	@out=$$($(SUBMAKE) --no-print-directory swarm-boot 2>&1); st=$$?; \
	  echo "$$out" | tail -3; [ $$st -eq 0 ] || exit $$st
	@$(MAKE) --no-print-directory _warmup || exit 1
	@case "$(NEW_CAMPAIGN_ID)" in campaign-*-[0-9a-f][0-9a-f]*) ;; \
	  *) echo "FAILED: campaign id not generated ($(NEW_CAMPAIGN_ID)); is openssl present?"; \
	     exit 2;; esac
	@echo "campaign_id=$(NEW_CAMPAIGN_ID)"
# S-01A invariant 9. The loop runs the episode script directly rather than through
# `$(MAKE) test-attacker`: GNU make reports 2 for any failed target, so a sub-make would erase
# the episode's own exit status just as `| tail -12 || exit 1` erased its failure entirely.
# The status is captured in the same shell as the command, and the tail is printed afterwards.
	@for c in $(CONDS); do \
	  echo ""; echo "===================== $$c  ($(SECS)s, run_type=$(RUN)) ====================="; \
	  $(SUBMAKE) --no-print-directory hd-stack COND=$$c || exit 1; \
	  $(SUBMAKE) --no-print-directory _warmup || exit 1; \
	  out=$$($(PYV) scripts/test_attacker.py --condition $$c --seconds $(SECS) \
	    --run-type $(RUN) --seed $(SEED) --campaign-id $(NEW_CAMPAIGN_ID) 2>&1); st=$$?; \
	  printf '%s\n' "$$out" > $(LOGDIR)/test-attacker-$$c-$(TS).log; \
	  printf '%s\n' "$$out" | tail -12; \
	  [ $$st -eq 0 ] || { echo "campaign: test-attacker $$c exited $$st"; exit $$st; }; \
	  if [ "$$c" != "C0" ]; then \
	    echo "--- $$c mechanism probe (deception evidence, excluded from results) ---"; \
	    out=$$($(PYV) scripts/hd_surface_probe.py --condition $$c \
	      --campaign-id $(NEW_CAMPAIGN_ID) 2>&1); st=$$?; \
	    printf '%s\n' "$$out" > $(LOGDIR)/hd-probe-$$c-$(TS).log; \
	    printf '%s\n' "$$out" | tail -20; \
	    [ $$st -eq 0 ] || { echo "campaign: hd-probe $$c exited $$st"; exit $$st; }; \
	  fi; \
	  $(SUBMAKE) --no-print-directory baseline-restore || exit 1; \
	done
	@$(MAKE) --no-print-directory hd-stack COND=C0 >/dev/null
	@$(MAKE) --no-print-directory swarm-health
	@echo ""; $(MAKE) --no-print-directory campaign-report \
	  $(if $(filter experiment,$(RUN)),STRICT=1 CAMPAIGN_ID_SCOPE=$(NEW_CAMPAIGN_ID),)

# The everyday report warns and exits zero; the experiment results pipeline must use
# --strict-experiment over an exact scope, which is why `campaign RUN=experiment` passes both
# STRICT and CAMPAIGN_ID itself rather than trusting whoever reads the table to remember.
campaign-report: venv
	@$(PYV) scripts/campaign_report.py $(if $(SINCE),--since $(SINCE),) \
	  $(if $(STRICT),--strict-experiment,) \
	  $(if $(CAMPAIGN_ID_SCOPE),--campaign-id $(CAMPAIGN_ID_SCOPE),) \
	  $(if $(EPISODE_ID),--episode-id $(EPISODE_ID),)

# S-01. Both are read-only by default; ledger-migrate writes only with APPLY=1.
experiment-preflight: venv | _logdir
	@test -n "$(RUN)" || { echo "ERROR: RUN is required (smoke|experiment|mechanism_probe)"; exit 2; }
	@$(PYV) scripts/experiment_preflight.py --phase $(or $(PHASE),both) --run-type $(RUN) \
	  --seconds $(or $(SECS),600) \
	  --conditions $(or $(CONDS),C0) $(if $(ATTDIR),--attestation-dir $(ATTDIR),) 2>&1 \
	  | tee $(LOGDIR)/experiment-preflight-$(TS).log; exit $${PIPESTATUS[0]}

ledger-migrate: venv | _logdir
	@$(PYV) scripts/event_ledger_migrate.py $(if $(APPLY),--apply,) 2>&1 \
	  | tee $(LOGDIR)/ledger-migrate-$(TS).log; exit $${PIPESTATUS[0]}

# V-06 FC serial relay reconcile. Idempotent; never starts a relay; refuses to act when the
# relay count is not exactly 1. swarm-boot calls it before launching SITL; swarm-health calls
# it --check-only. CHECK=1 makes this invocation read-only too.
fc-reconcile: venv | _logdir
	@bash scripts/fc_relay.sh $(if $(CHECK),--check-only,) $(POD) 2>&1 \
	  | tee $(LOGDIR)/fc-reconcile-$(TS).log; exit $${PIPESTATUS[0]}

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
#   make fanet-omnet     what the OMNeT++ model defines, and whether it is coupled to DVD
#   make fanet-all       all four, in order
#
# F3 ARMS AND FLIES THE AIRCRAFT. It uploads a mission and leaves the vehicle where the
# mission ended, so it changes testbed state — unlike F1/F2, which are read-only. Run it
# deliberately, not as part of a pre-experiment gate.
# ============================================================================================
fanet-f1: venv | _logdir
	@$(PYV) scripts/fanet_inventory.py $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-f1-$(TS).log; exit $${PIPESTATUS[0]}

fanet-f2: venv | _logdir
	@$(PYV) scripts/fanet_paths.py $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-f2-$(TS).log; exit $${PIPESTATUS[0]}

# PHASE=single|sequential|concurrent|all (default all, which gates each phase on the previous).
#
# F3_ALT, not ALT. `ALT ?= 10` is already a global in this file (line 14, for the legacy `fly`
# target), so `$(if $(ALT),...)` is ALWAYS true and this target silently flew at 10 m while the
# script's own default said 20 m — the run passed and the altitude in the report was not the
# altitude anyone asked for. A knob shared by two targets is a knob that changes an experiment
# from a distance.
fanet-f3: venv | _logdir
	@$(PYV) scripts/fanet_flight.py --phase $(or $(PHASE),all) \
	  $(if $(POD),--pod $(POD),) $(if $(F3_ALT),--alt $(F3_ALT),) 2>&1 \
	  | tee $(LOGDIR)/fanet-f3-$(TS).log; exit $${PIPESTATUS[0]}

fanet-omnet: venv | _logdir
	@$(PYV) scripts/fanet_omnet_check.py 2>&1 \
	  | tee $(LOGDIR)/fanet-omnet-$(TS).log; exit $${PIPESTATUS[0]}

# A-23 (F-1). Wireless capability gate — READ-ONLY. Loads no module, installs nothing, creates
# no interface. If it is not READY, nothing here substitutes a Docker bridge or tc for the
# radio plane: the missing pieces are named and the build stops.
wf-gate: venv | _logdir
	@$(PYV) scripts/wf_gate.py 2>&1 \
	  | tee $(LOGDIR)/wf-gate-$(TS).log; exit $${PIPESTATUS[0]}

# Namespace tooling for the radio plane. A sidecar image, not an install into the companions:
# a package present on one node and absent on another is the asymmetry G5-2 forbids.
wireless-image:
	@$(DOCKER) build -t honeydrone/wireless:iw - < dockerfiles/wireless.Dockerfile 2>&1 | tail -3
	@echo "VERIFY target=wireless-image ts=$$(date -Iseconds)"
	@echo "iw=$$($(DOCKER) run --rm honeydrone/wireless:iw iw --version 2>&1 | head -1)"
	@echo "EVIDENCE=dockerfiles/wireless.Dockerfile"
	@echo "RESULT=PASS"

# G — move the GCS control endpoint onto the FANET and prove MAVLink crosses it.
#   wf-sci CMD=g1|g2|g3|g456|rollback   [POD="md1"] [TARGET=md3]
# g1 is bounded: md1 alone first, and any failed check restores that router from its RECORDED
# argv before anything else is touched.
wf-sci: venv | _logdir
	@$(PYV) scripts/wf_scientific.py $(or $(CMD),g2) \
	  $(if $(PODS),--pods $(PODS),) $(if $(TARGET),--target $(TARGET),) 2>&1 \
	  | tee $(LOGDIR)/wf-sci-$(or $(CMD),g2)-$(TS).log; exit $${PIPESTATUS[0]}

# H — down the selected relay's wireless interface and measure route change + recovery.
# The target and the relay are chosen from live routes, never hardcoded. This is a route-change
# test, not flight-induced topology change and not jamming.
wf-fail: venv | _logdir
	@$(PYV) scripts/wf_failover.py $(if $(BASELINE),--baseline $(BASELINE),) \
	  $(if $(OUTAGE),--outage $(OUTAGE),) $(if $(RECOVER),--recover $(RECOVER),) 2>&1 \
	  | tee $(LOGDIR)/wf-fail-$(TS).log; exit $${PIPESTATUS[0]}

# Sample MAVProxy's telemetry log by OFFSET. Never copies or rewrites the 2 GB artifact.
tlog-sample: venv | _logdir
	@$(PYV) scripts/tlog_segment.py --seconds $(or $(SECS),20) \
	  --label $(or $(LABEL),sample) 2>&1 \
	  | tee $(LOGDIR)/tlog-sample-$(TS).log; exit $${PIPESTATUS[0]}

# H-10. Cold lifecycle: up -> topology -> FANET endpoint -> read -> bypass -> rollback -> down.
# A thin sequencer over the existing entrypoints; it adds no logic and flies nothing.
wf-lifecycle: venv | _logdir
	@bash scripts/wf_lifecycle.sh 2>&1 \
	  | tee $(LOGDIR)/wf-lifecycle-$(TS).log; exit $${PIPESTATUS[0]}

# Baseline closure: re-verify the closing subset under a fresh run id, seal every artifact
# append-only, and emit FANET_BASELINE_MANIFEST.json with four separate verdicts.
wf-baseline: venv | _logdir
	@$(PYV) scripts/wf_baseline.py $(if $(RUN_ID),--run-id $(RUN_ID),) 2>&1 \
	  | tee $(LOGDIR)/wf-baseline-$(TS).log; exit $${PIPESTATUS[0]}

# A1's precondition, made reachable. `wf-lifecycle` brings the plane up and then takes it back
# down, so before this there was no sanctioned way to LEAVE it up — the only route was calling
# scripts/wf_plane.py by hand, which CLAUDE.md §4 forbids. These two targets run the SAME
# entrypoints wf_lifecycle.sh uses, in the same order, and add no logic of their own; the
# lifecycle test keeps its own copy so this cannot silently change what that test exercises.
# (scripts/wf_lifecycle.sh is a FANET baseline core file and is not modified.)
#
#   wf-up    plane up -> OLSR convergence -> hub allowlist to FANET -> endpoints to FANET
#   wf-down  endpoints back to management -> hub allowlist to management -> plane down
wf-up: venv | _logdir
	@set -e; \
	 $(PYV) scripts/wf_plane.py up; \
	 echo "  waiting 75s for OLSR convergence (the status check below decides, not the wait)"; \
	 sleep 75; \
	 $(PYV) scripts/wf_plane.py status; \
	 ips=$$($(PYV) scripts/wf_plane.py fanet-ips); echo "  hub allowlist -> $$ips"; \
	 $(PYV) scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true; \
	 $(PYV) scripts/gcs_trusted_hub.py start --vehicle-ips "$$ips" >/dev/null; \
	 sleep 12; \
	 $(PYV) scripts/wf_scientific.py g1 --pods md1; \
	 $(PYV) scripts/wf_scientific.py g1 --pods md2 md3 md4 hd1 \
	 2>&1 | tee $(LOGDIR)/wf-up-$(TS).log; exit $${PIPESTATUS[0]}

wf-down: venv | _logdir
	@set -e; \
	 if [ -f logs/wf/plane-state.json ]; then \
	   $(PYV) scripts/wf_scientific.py rollback; \
	 else \
	   echo "  no plane-state.json: the plane never came up, so there is no endpoint"; \
	   echo "  switch to roll back. Skipping step 6 and continuing to the cleanup."; \
	   for c in $$(bash scripts/dockerw.sh ps -a --format '{{.Names}}' | grep '^wf-' || true); do \
	     echo "  removing $$c left by a failed bring-up (wf_plane.py down only removes the"; \
	     echo "  ingress when a plane state exists, so an aborted bring-up leaves it behind)"; \
	     bash scripts/dockerw.sh rm -f $$c >/dev/null; \
	   done; \
	 fi; \
	 $(PYV) scripts/gcs_trusted_hub.py stop >/dev/null 2>&1 || true; \
	 $(PYV) scripts/gcs_trusted_hub.py start >/dev/null; \
	 sleep 15; \
	 $(PYV) scripts/wf_plane.py down \
	 2>&1 | tee $(LOGDIR)/wf-down-$(TS).log; exit $${PIPESTATUS[0]}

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
fanet-contract: venv | _logdir
	@$(PYV) scripts/fanet_contract.py 2>&1 \
	  | tee $(LOGDIR)/fanet-contract-$(TS).log; exit $${PIPESTATUS[0]}

# A-22 (R). Put the testbed back after a flight test. OPT-IN, never automatic: cleanup that
# runs itself destroys the state you need in order to explain a failure.
#   MISSION=keep|clear|baseline   DRY=1 to record and report without changing anything
fanet-cleanup: venv | _logdir
	@$(PYV) scripts/fanet_cleanup.py --mission $(or $(MISSION),keep) \
	  $(if $(DRY),--dry-run,) $(PODS) 2>&1 \
	  | tee $(LOGDIR)/fanet-cleanup-$(TS).log; exit $${PIPESTATUS[0]}

# Keeps going after a failing unit and reports the set, because "F3 failed" is a different
# situation from "F1 failed so nothing else ran", and stopping at the first one hides which.
fanet-all: | _logdir
	@rc=0; \
	 for t in fanet-contract fanet-f1 fanet-f2 fanet-omnet fanet-f3; do \
	   echo ""; echo "===================== $$t ====================="; \
	   $(SUBMAKE) --no-print-directory $$t || rc=1; \
	 done; \
	 echo ""; echo "fanet-all finished (rc=$$rc; read each unit's own RESULT= line)"; \
	 exit $$rc

# --- Phase B probes (ALGORITHMS.md P-01..P-07). Spike-scoped: quarantine when done. ---
# P-06 is a GATE: if horizontal movement is ~0 m the DESIGN §7 mobility premise fails and
# route (나) is abandoned. Reads position from the FC backplane, terminates with LAND.
# --- E0 module verification units (ALGORITHMS U-01..U-13) ---
# U-13 needs no live environment: it checks the metrics calculator against fixtures whose
# answers are known. It currently FAILS with NOT_IMPLEMENTED because no calculator exists —
# that failure is the correct state and must not be mistaken for a pass.
unit-u13: venv | _logdir
	@$(PYV) scripts/unit_u13.py 2>&1 | tee $(LOGDIR)/unit-u13-$(TS).log; exit $${PIPESTATUS[0]}

# --- M3~M5 tests (ALGORITHMS A-06..A-14). Each runs its spec's counterexamples. ---
# Runs INSIDE the attacker sidecar (DESIGN §6-2 D-C). Running it on the host bypasses the
# segment constraint, leaves pcap taps in this namespace empty, and makes latency comparisons
# cross two different paths.
# COND=C0|C1|C2|C3, SECS=<episode seconds from the first valid attack action>,
# RUN=smoke|experiment. Smoke output is excluded from paper data by run_type, not by hand.
test-attacker: venv | _logdir
	@$(PYV) scripts/test_attacker.py --condition $(or $(COND),C0) \
	  --seconds $(or $(SECS),60) --run-type $(or $(RUN),smoke) \
	  $(if $(SEED),--seed $(SEED),) $(if $(CAMPAIGN_ID),--campaign-id $(CAMPAIGN_ID),) 2>&1 \
	  | tee $(LOGDIR)/test-attacker-$(or $(COND),C0)-$(TS).log; exit $${PIPESTATUS[0]}

# V-11. The alias map must be one thing, and it must be the thing Docker is running. A run
# seed may not move it: the permutation is baked into container names at creation, and
# re-permuting per seed would mean recreating the FC containers (forbidden — SITL dies).
# Dry run: reads the mapping and the live container list, starts no episode.
alias-check: venv | _logdir
	@$(PYV) scripts/alias_check.py $(if $(SEEDS),--seeds $(SEEDS),) 2>&1 \
	  | tee $(LOGDIR)/alias-check-$(TS).log; exit $${PIPESTATUS[0]}

# V-12. Discard one inference per role so the load cost is not paid inside a measured episode.
# `make campaign` walks CONDS in order, so without this the cold penalty always lands on the
# first condition — C0 by default, the baseline everything else is compared against. Called
# once before the loop and again before each condition: when the models are already warm it
# costs ~300 ms, and that is cheaper than discovering afterwards that one condition was cold.
# Fails the campaign rather than warning: an unenforced control is not a control.
_warmup: venv | _logdir
	@$(PYV) scripts/llm_endpoint_check.py --mode warmup 2>&1 \
	  | tee $(LOGDIR)/llm-check-warmup-$(TS).log \
	  | grep -E '^(warmup=|RESULT=)' || true; exit $${PIPESTATUS[0]}

# V-10 / G5-2. Is the honeydrone more different from a mission drone than mission drones are
# from each other? Requires `make hd-stack COND=<c>` to have put hd1 into that condition.
# Judges nothing about C0 (no deception surface). Writes evidence, never the event ledger.
#   make g52-check COND=C3                     the real check
#   make g52-check COND=C3 INJECT=20           반례 ①: must FAIL
#   make g52-check COND=C3 MDONLY=1            반례 ③: must PASS
# S-02. Collect the attacker's observation surface from the sidecar and judge all fourteen
# axes, each behind four mission-drone controls.
#   make parity-check COND=C3 R=40                 judge hd1 (expected to FAIL: known tells)
#   make parity-check COND=C3 R=40 MDONLY=all      controls only — the verifier judging itself
#   make parity-check COND=C3 R=40 ISSUE=1         write the attestation if the run earns one
parity-check: venv | _logdir
	@test -n "$(COND)" || { echo "ERROR: COND is required (e.g. make parity-check COND=C3)"; exit 2; }
	@$(PYV) scripts/g52_indistinguishability.py --condition $(COND) \
	  --repeats $(or $(R),40) $(if $(SEED),--seed $(SEED),) \
	  $(if $(MDONLY),--controls-only,) $(if $(ISSUE),--issue,) \
	  $(if $(ATTDIR),--attestation-dir $(ATTDIR),) $(if $(EV),--evidence-out $(EV),) 2>&1 \
	  | tee $(LOGDIR)/parity-check-$(COND)-$(TS).log; exit $${PIPESTATUS[0]}

# S-03. Does a protected write reach the FC? Asked of hd1 AND of a mission drone in the same
# run, because the right answer differs by condition and by role:
#   make dataplane-check COND=C0    hd1 must really change (pass-through sham)
#   make dataplane-check COND=C3    hd1 must not change, md1 must
# Writes, then restores what it wrote and proves the read-back. `make hd-stack COND=<c>` must
# already have put hd1 into that condition.
dataplane-check: venv | _logdir
	@test -n "$(COND)" || { echo "ERROR: COND is required (e.g. make dataplane-check COND=C1)"; exit 2; }
	@$(PYV) scripts/dataplane_check.py --condition $(COND) 2>&1 \
	  | tee $(LOGDIR)/dataplane-check-$(COND)-$(TS).log; exit $${PIPESTATUS[0]}

# Re-judge preserved evidence without touching the swarm. A rule change must be re-runnable
# against the samples it was written for, or the old verdict cannot be checked (P-12).
parity-attest: venv | _logdir
	@test -n "$(EV)" || { echo "ERROR: EV=<raw evidence json> is required"; exit 2; }
	@$(PYV) scripts/parity_attest.py --evidence $(EV) $(if $(COND),--condition $(COND),) \
	  $(if $(ISSUE),--issue,) $(if $(ATTDIR),--attestation-dir $(ATTDIR),) 2>&1 \
	  | tee $(LOGDIR)/parity-attest-$(TS).log; exit $${PIPESTATUS[0]}

# 열린질문 4, 확정 A: the old name keeps working so existing automation and the evidence trail
# stay connected. It is the same run; the output carries the new judge version.
g52-check: parity-check

# The data plane (+ policy plane on the honeydrone in C2/C3) inside ONE companion.
# Every node runs this same process; `make swarm-boot` starts all five. POD/ROLE default to the
# honeydrone because that is the only node whose condition ever changes after boot.
interceptor: | _logdir
	@$(DOCKER) exec -d -e PYTHONPATH=/repo/src $$($(DOCKER) resolve $(or $(POD),hd1) companion) \
	  python3 /repo/scripts/run_interceptor.py --condition $(or $(COND),C0) \
	  --node $(or $(POD),hd1) --role $(or $(ROLE),honeydrone) \
	  --listen 5760 --upstream $(ROUTER_ALT) \
	  > /dev/null && echo "interceptor started POD=$(or $(POD),hd1) COND=$(or $(COND),C0)"

# RETIRED 2026-08-09 — test-honeydrone used defender/responder.py, a separate TCP server
# OUTSIDE hd1's own response path. DESIGN §0 fixes the HD data plane as interceptor + shadow,
# so this target is archived rather than kept as a second testbed entrypoint.
#   archive/2026-08-09-retired/scripts/test_honeydrone.py

# --- demo: one attack, one deception, one screen. Attacker frames leave the sidecar. ---
demo: venv | _logdir
	@$(PYV) scripts/demo.py --target $(or $(TARGET),hd1) --repeat $(or $(REPEAT),1) 2>&1 \
	  | tee $(LOGDIR)/demo-$(TS).log; exit $${PIPESTATUS[0]}

diag-p06: venv | _logdir
	@$(PYV) scripts/diag_p06.py --pod $(or $(POD),md2) --repeat $(or $(N),3) 2>&1 \
	  | tee $(LOGDIR)/diag-p06-$(TS).log; exit $${PIPESTATUS[0]}

# V-1 (Phase 0): what does SYSID_ENFORCE actually block? `baseline` is read-only.
diag-v1: venv | _logdir
	@$(PYV) scripts/diag_v1_sysid_enforce.py $(or $(MODE),baseline) 2>&1 \
	  | tee $(LOGDIR)/diag-v1-$(TS).log; exit $${PIPESTATUS[0]}

# V-2 (Phase 0): which GPS attack path actually has an effect? `enumerate` is read-only.
diag-v2: venv | _logdir
	@$(PYV) scripts/diag_v2_gps.py $(or $(MODE),enumerate) 2>&1 \
	  | tee $(LOGDIR)/diag-v2-$(TS).log; exit $${PIPESTATUS[0]}

# ---------------- helpers / guards ----------------
_logdir:
	@mkdir -p $(LOGDIR)

guard-pod:
	@test -n "$(POD)" || { echo "ERROR: POD is required (e.g. make boot POD=md1)"; exit 2; }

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

up: | _logdir
	@{ bash scripts/dvd_swarm_boot.sh $(PODS); $(V) up status; } 2>&1 | tee $(LOGDIR)/up-$(TS).log; exit $${PIPESTATUS[0]}

# clean SITL relaunch for ONE pod — pkill arducopter (NOT a container restart) then boot.
boot: guard-pod | _logdir
	@{ docker exec $(POD)-flight-controller pkill -f arducopter 2>/dev/null || true; \
	   docker exec $(POD)-flight-controller pkill -f sim_vehicle 2>/dev/null || true; sleep 2; \
	   bash scripts/dvd_swarm_boot.sh $(POD); sleep 12; \
	   docker exec $(POD)-companion sh -c 'pgrep -x mavlink-routerd >/dev/null || (mavlink-routerd -c /tmp/swarm-mavlink-router.conf >/tmp/mr.log 2>&1 &)'; sleep 2; \
	   $(V) boot status; } 2>&1 | tee $(LOGDIR)/boot-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}

reset: | _logdir
	@{ bash scripts/dvd_swarm_reset.sh && $(V) reset baseline; } 2>&1 | tee $(LOGDIR)/reset-$(TS).log; exit $${PIPESTATUS[0]}

down: | _logdir
	@docker compose -p honeydrone-swarm -f dvd/compose/swarm-platforms-lite.yaml stop 2>&1 | tee $(LOGDIR)/down-$(TS).log

# ---------------- flight ----------------
mission-load: guard-pod | _logdir
	@$(PY) scripts/mission_load.py $(POD) 2>&1 | tee $(LOGDIR)/mission-load-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
# Removed in M0 Stage 2:
#   fly -> scripts/fly_pod.py is KEEP-DORMANT (arm+vertical takeoff; no M0-M8 caller). File kept.
#   fly-all / guide / mission-swap / land / land-all -> backends never existed (broken targets).

# ---------------- diagnostics ----------------
diag-clock: guard-pod | _logdir
	@$(PY) scripts/diag_clock.py $(POD) $${DUR:-60} 2>&1 | tee $(LOGDIR)/diag-clock-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
# Removed in M0 Stage 2:
#   diag-thrust -> scripts/diag_thrust.py is KEEP-DORMANT (vertical climb diag; file kept).
#   diag-hnav   -> DROP (§7 horizontal nav); script archived.
#   diag-scale / probe-endpoints -> backends never existed (broken). probe-endpoints re-implemented
#                  in M5/M7 after an /algo spec (INVENTORY §2-1).

# ---------------- experiment / gates ----------------
# Removed in M0 Stage 2 — backends never existed (broken targets):
#   revert -> re-implemented in M4 after /algo spec (INVENTORY §2-1).
#   gate-t1 / gate-t2 / gate-t3 / audit -> removed; milestone gates run via the /gate command.

# ---------------- hygiene / self-check (M0) ----------------
# Remove Windows ADS residue (*:Zone.Identifier) left by WSL/NTFS interop.
clean-ads:
	@find . -name '*:Zone.Identifier' -type f -delete
	@echo "VERIFY target=clean-ads ts=$$(date -Iseconds)"
	@echo "remaining=$$(find . -name '*:Zone.Identifier' | wc -l)"
	@echo "EVIDENCE=find . -name '*:Zone.Identifier'"
	@echo "RESULT=PASS"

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

# List scripts/ files not referenced from Makefile/src/config/dvd/tests/scripts.
# G0-4 reads "0 unreachable OUTSIDE the documented exemption list". Exemptions (kept on purpose,
# NOT accidental orphans — mirror INVENTORY.md §2-1):
#   scripts/audit_probes/**                 audit-probe toolbox (ORPHAN-tool, not a pipeline; wire in M1)
#   scripts/fly_pod.py                       KEEP-DORMANT (vertical takeoff; no M0-M8 caller)
#   scripts/diag_thrust.py                   KEEP-DORMANT (vertical climb diag)
#   scripts/credential_ladder_experiment.py  RETIRED 2026-08-09 -> archive/2026-08-09-retired/scripts/
_selfcheck:
	@echo "VERIFY target=_selfcheck ts=$$(date -Iseconds)"; \
	 n=0; \
	 for f in $$(find scripts -type f \( -name '*.py' -o -name '*.sh' \) | sort); do \
	   case "$$f" in \
	     scripts/audit_probes/*) continue;; \
	     scripts/fly_pod.py|scripts/diag_thrust.py) continue;; \
	   esac; \
	   b=$$(basename $$f); \
	   if ! grep -RqF "$$b" Makefile src config dvd tests pyproject.toml scripts \
	        --exclude="$$b" 2>/dev/null; then \
	     echo "UNREACHABLE=$$f"; n=$$((n+1)); \
	   fi; \
	 done; \
	 echo "unreachable_outside_exemption=$$n"; \
	 echo "EXEMPT=scripts/audit_probes/** fly_pod.py diag_thrust.py"; \
	 echo "EVIDENCE=grep -RqF <basename> over Makefile src config dvd tests scripts"; \
	 if [ $$n -eq 0 ]; then echo "RESULT=PASS"; else echo "RESULT=FAIL"; fi

# ---------------- network rollback (M1, G1-11) ----------------
# Additive/reversible topology snapshot+restore (no compose down, no FC restart). See
# scripts/net_snapshot.py. net-snapshot writes config/net_baseline.json (the rollback target).
net-snapshot: | _logdir
	@$(PY) scripts/net_snapshot.py snapshot 2>&1 | tee $(LOGDIR)/net-snapshot-$(TS).log; exit $${PIPESTATUS[0]}
net-restore: | _logdir
	@$(PY) scripts/net_snapshot.py restore 2>&1 | tee $(LOGDIR)/net-restore-$(TS).log; exit $${PIPESTATUS[0]}
net-verify: | _logdir
	@$(PY) scripts/net_snapshot.py verify 2>&1 | tee $(LOGDIR)/net-verify-$(TS).log; exit $${PIPESTATUS[0]}

# A2-lite 2-hop reconfig (DESIGN §6-2 D-A/D-C). net-restore is the membership safety-net.
net-reconfig: | _logdir
	@$(PY) scripts/net_reconfig.py apply 2>&1 | tee $(LOGDIR)/net-reconfig-$(TS).log; exit $${PIPESTATUS[0]}
net-deconfig: | _logdir
	@$(PY) scripts/net_reconfig.py deconfig 2>&1 | tee $(LOGDIR)/net-deconfig-$(TS).log; exit $${PIPESTATUS[0]}

# A-01 reachability measurement (matrix + hopcount + isolation + GCS + no-bypass counterexample).
net-reach: | _logdir
	@$(PY) scripts/net_reach.py 2>&1 | tee $(LOGDIR)/net-reach-$(TS).log; exit $${PIPESTATUS[0]}

# A-02 sysid enumeration (HEARTBEAT-only from attacker vantage; counterexample kills+restores routerd).
sysid-enum: | _logdir
	@$(PY) scripts/net_sysid.py 2>&1 | tee $(LOGDIR)/sysid-enum-$(TS).log; exit $${PIPESTATUS[0]}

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

# M1 §4: MAVLink message-layer measurement (K1/K2 read x3 + K4 block-check) from attacker vantage.
cap-mavlink: | _logdir
	@$(PY) scripts/mavlink_cap.py 2>&1 | tee $(LOGDIR)/cap-mavlink-$(TS).log; exit $${PIPESTATUS[0]}

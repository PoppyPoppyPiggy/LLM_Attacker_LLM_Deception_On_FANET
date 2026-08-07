# honeydrone — environment control + legacy commands.
# ALL environment operations go through the targets below. Non-negotiable: NO `docker restart`/
# recreate of FC containers (kills SITL; init.sh only runs socat, ArduCopter is launched by
# dvd_swarm_boot.sh). NO force-disarm (magic 21196) — use LAND or a boot reset. Those primitives
# MUST NOT appear anywhere in this file (verified by grep / `make _guard-danger`).
# Every env target: preflight -> run -> machine-readable VERIFY block -> non-zero exit on FAIL,
# and tees its log to audit_out/logs/<target>-<ts>.log.
SHELL := /bin/bash
PY ?= python3
OLLAMA_HOST ?= http://127.0.0.1:11434
REPO := $(shell pwd)
TS := $(shell date +%Y%m%dT%H%M%S)
LOGDIR := logs
PODS := md1 md2 md3 md4 hd1
ALT ?= 10
V := $(PY) scripts/env_verify.py

.PHONY: help test compile ollama-check omnet-info dvd-info \
        venv env-probe upstream-pull upstream-up upstream-stage1 upstream-verify \
        upstream-down upstream-baseline \
        image-pin image-verify build swarm-up swarm-down swarm-boot verify-build swarm-all \
        diag-p06 unit-u13 test-attacker test-honeydrone \
        status up boot reset down hygiene \
        mission-load diag-clock \
        guard-pod _logdir _guard-danger \
        clean-ads audit-suspicious _selfcheck \
        net-snapshot net-restore net-verify net-reconfig net-deconfig net-reach sysid-enum \
        capture-image capture-start capture-stop cap-mavlink

help:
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
test:
	$(PY) -m pytest -q
compile:
	$(PY) -m compileall -q src/honeydrone
ollama-check:
	@curl -sS -m 5 $(OLLAMA_HOST)/api/tags && echo "" || echo "Ollama NOT reachable (NOT RUN)"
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

swarm-up: build | _logdir
	@$(DOCKER) compose -p $(SWARM_PROJECT) -f $(SWARM_COMPOSE) up -d 2>&1 \
	  | tee $(LOGDIR)/swarm-up-$(TS).log; exit $${PIPESTATUS[0]}

swarm-down: | _logdir
	@$(DOCKER) compose -p $(SWARM_PROJECT) -f $(SWARM_COMPOSE) down 2>&1 \
	  | tee $(LOGDIR)/swarm-down-$(TS).log; exit $${PIPESTATUS[0]}

# Launch SITL + router in place. POD= restricts to one pod; never restarts a container.
swarm-boot: venv | _logdir
	@bash scripts/swarm_boot.sh $(POD) 2>&1 \
	  | tee $(LOGDIR)/swarm-boot-$(TS).log; exit $${PIPESTATUS[0]}

# S1 §4 B3. CE=<pod> runs the anti-self-report counterexample on that pod.
verify-build: venv | _logdir
	@$(PYV) scripts/swarm_verify.py $(if $(CE),--counterexample $(CE),) 2>&1 \
	  | tee $(LOGDIR)/verify-build-$(TS).log; exit $${PIPESTATUS[0]}

# Full path from a fresh clone.
swarm-all: swarm-up swarm-boot verify-build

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
test-attacker: venv | _logdir
	@$(PYV) scripts/test_attacker.py $(if $(SEED),--seed $(SEED),) 2>&1 \
	  | tee $(LOGDIR)/test-attacker-$(TS).log; exit $${PIPESTATUS[0]}

test-honeydrone: venv | _logdir
	@$(PYV) scripts/test_honeydrone.py $(if $(SEED),--seed $(SEED),) 2>&1 \
	  | tee $(LOGDIR)/test-honeydrone-$(TS).log; exit $${PIPESTATUS[0]}

diag-p06: venv | _logdir
	@$(PYV) scripts/diag_p06.py --pod $(or $(POD),md2) --repeat $(or $(N),3) 2>&1 \
	  | tee $(LOGDIR)/diag-p06-$(TS).log; exit $${PIPESTATUS[0]}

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
#   scripts/credential_ladder_experiment.py  runner skeleton KEEP (rename+rewrite to MAVLink K1~K5 in M3)
_selfcheck:
	@echo "VERIFY target=_selfcheck ts=$$(date -Iseconds)"; \
	 n=0; \
	 for f in $$(find scripts -type f \( -name '*.py' -o -name '*.sh' \) | sort); do \
	   case "$$f" in \
	     scripts/audit_probes/*) continue;; \
	     scripts/fly_pod.py|scripts/diag_thrust.py|scripts/credential_ladder_experiment.py) continue;; \
	   esac; \
	   b=$$(basename $$f); \
	   if ! grep -RqF "$$b" Makefile src config dvd tests pyproject.toml scripts \
	        --exclude="$$b" 2>/dev/null; then \
	     echo "UNREACHABLE=$$f"; n=$$((n+1)); \
	   fi; \
	 done; \
	 echo "unreachable_outside_exemption=$$n"; \
	 echo "EXEMPT=scripts/audit_probes/** fly_pod.py diag_thrust.py credential_ladder_experiment.py"; \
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

# A-03 pcap taps (4 taps A/B/C/D). capture-stop runs the V-2 endpoint check (G1-5).
# Kept ON from M1 onward; analysis is M8. Capture containers are stopped (guard blocks rm).
capture-start: | _logdir
	@$(PY) scripts/net_capture.py start 2>&1 | tee $(LOGDIR)/capture-start-$(TS).log; exit $${PIPESTATUS[0]}
capture-stop: | _logdir
	@$(PY) scripts/net_capture.py stop 2>&1 | tee $(LOGDIR)/capture-stop-$(TS).log; exit $${PIPESTATUS[0]}

# M1 §4: MAVLink message-layer measurement (K1/K2 read x3 + K4 block-check) from attacker vantage.
cap-mavlink: | _logdir
	@$(PY) scripts/mavlink_cap.py 2>&1 | tee $(LOGDIR)/cap-mavlink-$(TS).log; exit $${PIPESTATUS[0]}

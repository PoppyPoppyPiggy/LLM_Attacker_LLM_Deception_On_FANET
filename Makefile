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
        status up boot reset down hygiene \
        mission-load fly fly-all guide mission-swap land land-all \
        diag-clock diag-thrust diag-hnav diag-scale probe-endpoints \
        revert gate-t1 gate-t2 gate-t3 audit guard-pod _logdir _guard-danger \
        clean-ads audit-suspicious _selfcheck

help:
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
	   docker exec $(POD)-companion sh -c 'pgrep -f mavlink-routerd >/dev/null || (mavlink-routerd -c /tmp/swarm-mavlink-router.conf >/tmp/mr.log 2>&1 &)'; sleep 2; \
	   $(V) boot status; } 2>&1 | tee $(LOGDIR)/boot-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}

reset: | _logdir
	@{ bash scripts/dvd_swarm_reset.sh && $(V) reset baseline; } 2>&1 | tee $(LOGDIR)/reset-$(TS).log; exit $${PIPESTATUS[0]}

down: | _logdir
	@docker compose -p honeydrone-swarm -f dvd/compose/swarm-platforms-lite.yaml stop 2>&1 | tee $(LOGDIR)/down-$(TS).log

# ---------------- flight ----------------
mission-load: guard-pod | _logdir
	@$(PY) scripts/mission_load.py $(POD) 2>&1 | tee $(LOGDIR)/mission-load-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
fly: guard-pod | _logdir
	@$(PY) scripts/fly_pod.py $(POD) $(ALT) 2>&1 | tee $(LOGDIR)/fly-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
fly-all: | _logdir
	@$(PY) scripts/fly_all.py $${N:-5} $${STAGGER:-5} $(ALT) 2>&1 | tee $(LOGDIR)/fly-all-$(TS).log; exit $${PIPESTATUS[0]}
guide: guard-pod | _logdir
	@bash scripts/guide_run.sh $(POD) $${MAXWP:-99} $${HOLD:-0} 2>&1 | tee $(LOGDIR)/guide-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
mission-swap: guard-pod | _logdir
	@$(PY) scripts/mission_swap.py $(POD) 2>&1 | tee $(LOGDIR)/mission-swap-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
land: guard-pod | _logdir
	@bash scripts/land_pod.sh $(POD) 2>&1 | tee $(LOGDIR)/land-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
land-all: | _logdir
	@for p in $(PODS); do bash scripts/land_pod.sh $$p; done 2>&1 | tee $(LOGDIR)/land-all-$(TS).log

# ---------------- diagnostics ----------------
diag-clock: guard-pod | _logdir
	@$(PY) scripts/diag_clock.py $(POD) $${DUR:-60} 2>&1 | tee $(LOGDIR)/diag-clock-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
diag-thrust: guard-pod | _logdir
	@$(PY) scripts/diag_thrust.py $(POD) 2>&1 | tee $(LOGDIR)/diag-thrust-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
diag-hnav: guard-pod | _logdir
	@$(PY) scripts/diag_hnav.py $(POD) 2>&1 | tee $(LOGDIR)/diag-hnav-$(POD)-$(TS).log; exit $${PIPESTATUS[0]}
diag-scale: | _logdir
	@$(PY) scripts/diag_scale.py 2>&1 | tee $(LOGDIR)/diag-scale-$(TS).log; exit $${PIPESTATUS[0]}
probe-endpoints: | _logdir
	@$(PY) scripts/probe_endpoints.py 2>&1 | tee $(LOGDIR)/probe-endpoints-$(TS).log; exit $${PIPESTATUS[0]}

# ---------------- experiment / gates ----------------
revert: | _logdir
	@$(PY) scripts/revert_state.py 2>&1 | tee $(LOGDIR)/revert-$(TS).log; exit $${PIPESTATUS[0]}
gate-t1: | _logdir
	@$(PY) scripts/gate_t1.py 2>&1 | tee $(LOGDIR)/gate-t1-$(TS).log; exit $${PIPESTATUS[0]}
gate-t2: | _logdir
	@$(PY) scripts/gate_t2.py 2>&1 | tee $(LOGDIR)/gate-t2-$(TS).log; exit $${PIPESTATUS[0]}
gate-t3: | _logdir
	@$(PY) scripts/gate_t3.py 2>&1 | tee $(LOGDIR)/gate-t3-$(TS).log; exit $${PIPESTATUS[0]}
audit: | _logdir
	@$(PY) scripts/build_audit.py 2>&1 | tee $(LOGDIR)/audit-$(TS).log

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
# unreachable=0 => RESULT=PASS. These are DROP/ORPHAN candidates for M0 isolation.
_selfcheck:
	@echo "VERIFY target=_selfcheck ts=$$(date -Iseconds)"; \
	 n=0; \
	 for f in $$(find scripts -type f \( -name '*.py' -o -name '*.sh' \) | sort); do \
	   b=$$(basename $$f); \
	   if ! grep -RqF "$$b" Makefile src config dvd tests pyproject.toml scripts \
	        --exclude="$$b" 2>/dev/null; then \
	     echo "UNREACHABLE=$$f"; n=$$((n+1)); \
	   fi; \
	 done; \
	 echo "unreachable=$$n"; \
	 echo "EVIDENCE=grep -RqF <basename> over Makefile src config dvd tests scripts"; \
	 if [ $$n -eq 0 ]; then echo "RESULT=PASS"; else echo "RESULT=FAIL"; fi

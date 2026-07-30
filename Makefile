# FANET Honeydrone — minimal commands for the clean foundation.
# Nothing here fakes a PASS: OMNeT/DVD targets only print static info because
# neither is runnable/started in this environment.
SHELL := /bin/bash
PY ?= python3
OLLAMA_HOST ?= http://127.0.0.1:11434

.PHONY: help test compile ollama-check omnet-info dvd-info

help:
	@echo "make test         - run the skeleton test suite (pytest)"
	@echo "make compile      - byte-compile src/fanet_honeydrone"
	@echo "make ollama-check - probe the local Ollama endpoint (real)"
	@echo "make omnet-info   - static info about the OMNeT project (STATIC ONLY)"
	@echo "make dvd-info      - static info about the DVD overlay (STATIC ONLY)"

test:
	$(PY) -m pytest -q

compile:
	$(PY) -m compileall -q src/fanet_honeydrone

ollama-check:
	@echo "Probing $(OLLAMA_HOST)/api/tags ..."
	@curl -sS -m 5 $(OLLAMA_HOST)/api/tags \
		&& echo "" || echo "Ollama NOT reachable (NOT RUN)"

omnet-info:
	@echo "OMNeT project: simulators/omnetpp/fanet (STATIC ONLY — no opp_run here)"
	@echo "Network/ini:"; ls simulators/omnetpp/fanet/*.ini simulators/omnetpp/fanet/ned/*.ned
	@command -v opp_run >/dev/null 2>&1 && echo "opp_run: present" || echo "opp_run: ABSENT (cannot build/run)"

dvd-info:
	@echo "DVD: upstream/Damn-Vulnerable-Drone (pinned) + dvd/ overlay (STATIC ONLY — not started)"
	@echo "Overlay compose: dvd/compose/docker-compose.runtime-overlay.yaml"
	@echo "Pre-apply drift check: bash scripts/verify_dvd_overlay_target.sh"
	@command -v docker >/dev/null 2>&1 && docker --version || echo "docker: ABSENT"

# Makefile — convenience entry points for the DVD-FANET-Honeydrone testbed.
# Phase 0 targets only. See docs/IMPLEMENTATION_PLAN.md for later phases.

SHELL := /bin/bash

.DEFAULT_GOAL := help

.PHONY: help check bootstrap audit lint-scripts docs-check status repo-audit

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n", $$1, $$2}'

check: ## Read-only host prerequisite check (installs nothing)
	@bash scripts/check_prerequisites.sh

bootstrap: ## Clone + pin upstream DVD submodule (network required, one time)
	@bash scripts/bootstrap_upstream.sh

audit: ## Print key audit facts (see docs/REPO_AUDIT.md for full detail)
	@echo "Kernel:  $$(uname -r)"
	@echo "Docker:  $$(docker --version 2>/dev/null || echo missing)"
	@echo "Compose: $$(docker compose version 2>/dev/null | head -n1 || echo missing)"
	@echo "Python:  $$(python3 --version 2>/dev/null || echo missing)"
	@echo "DVD pin: d757a31aa7da091c1ee1d649efcd0b3d6ba28580 (master)"
	@echo "See docs/STATUS.md for current phase and blockers."

lint-scripts: ## Syntax-check shell scripts (bash -n; shellcheck if present)
	@for f in scripts/*.sh; do echo "bash -n $$f"; bash -n "$$f"; done
	@if command -v shellcheck >/dev/null 2>&1; then shellcheck scripts/*.sh; \
	 else echo "shellcheck not installed — skipped (bash -n only)"; fi

docs-check: ## Report-only repo structure/naming validation (no auto-fix)
	@bash scripts/validate_repository.sh

repo-audit: audit ## Alias for audit (see docs/REPO_AUDIT.md)

status: ## Show current project status (docs/STATUS.md)
	@sed -n '1,40p' docs/STATUS.md

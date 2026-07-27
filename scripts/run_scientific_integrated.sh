#!/usr/bin/env bash
set -Eeuo pipefail

# ============================================================
# V2 SCIENTIFIC COLLECTION OPERATOR (operational wrapper only)
#
# USER-ADJUSTABLE OPERATIONAL SETTINGS
# Scientific parameters are intentionally NOT configurable here.
# (seed / network profile / realization / scenario context / mission phase /
#  attacker model / defender condition / run position / temperature / digest /
#  RAG / lure / controlled contact / max turns / stopping / endpoint /
#  censoring / reducer / statistical method / execution order are owned ONLY
#  by the frozen manifests + committed Python runner.)
# ============================================================
REPO="${REPO:-$HOME/honeydrone}"
SIM_ENV="${SIM_ENV:-$HOME/.honeydrone_sim_env}"

AUTO_START_DVD="${AUTO_START_DVD:-1}"
AUTO_STOP_DVD="${AUTO_STOP_DVD:-1}"
REQUIRE_MANUAL_CHECKPOINT_BETWEEN_RQ2_RQ1="${REQUIRE_MANUAL_CHECKPOINT_BETWEEN_RQ2_RQ1:-1}"
AUTO_REDUCE="${AUTO_REDUCE:-1}"
AUTO_ANALYZE="${AUTO_ANALYZE:-0}"
NETWORK_VERIFY_TRACES="${NETWORK_VERIFY_TRACES:-1}"
MIN_FREE_GB="${MIN_FREE_GB:-20}"
OPERATOR_LOG_DIR="${OPERATOR_LOG_DIR:-$REPO/artifacts/operator_logs}"
TEE_CONSOLE="${TEE_CONSOLE:-1}"
KEEP_DVD_UP_ON_FAILURE="${KEEP_DVD_UP_ON_FAILURE:-0}"
DVD_HEALTH_RETRIES="${DVD_HEALTH_RETRIES:-18}"     # health-check retries only (NOT scientific-cell retries)
DVD_HEALTH_SLEEP="${DVD_HEALTH_SLEEP:-5}"

# Live observer (read-only dashboard). Operational only; a crash here cannot affect science.
START_LIVE_OBSERVER="${START_LIVE_OBSERVER:-0}"
LIVE_OBSERVER_HOST="${LIVE_OBSERVER_HOST:-127.0.0.1}"
LIVE_OBSERVER_PORT="${LIVE_OBSERVER_PORT:-8765}"
LIVE_OBSERVER_OPEN_BROWSER="${LIVE_OBSERVER_OPEN_BROWSER:-0}"

# Scientific-baseline freeze (the pre-run-ready HEAD). Only OPERATIONAL descendants (wrapper/docs/tests +
# labctl operational commands, none of which are in freeze_hashes) are permitted. Scientific identity is
# attested by the canonical `experiment verify` frozen hashes, NOT by an exact HEAD match.
SCI_BASELINE_HEAD="dc0282f99c718ba4b5f32edea549784fc1f25e07"
PY="${PY:-python3}"
LABCTL=("$PY" "experiment/labctl.py")

# ------------------------------------------------------------ helpers
_ts() { date -u +%Y%m%dT%H%M%SZ; }
# operational logs -> stderr; stdout is reserved for clean machine-readable command output (labctl JSON, plans)
log()  { printf '[%s] %s\n' "$(_ts)" "$*" >&2; }
ok()   { printf '[%s] [ ok ] %s\n' "$(_ts)" "$*" >&2; }
die()  { printf '[%s] [FAIL] %s\n' "$(_ts)" "$*" >&2; exit "${2:-1}"; }
require_command() { command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"; }
require_file()    { [[ -f "$1" ]] || die "required file not found: $1"; }
labctl() { ( cd "$REPO" && "${LABCTL[@]}" "$@" ); }
jqget()  { "$PY" -c "import sys,json;d=json.load(sys.stdin);print(eval('d'+sys.argv[1]))" "$1"; }

# ------------------------------------------------------------ env / traps
load_environment() {
  [[ -d "$REPO" ]] || die "REPO not found: $REPO"
  cd "$REPO"
  # optional operational env file (operational settings only)
  [[ -f "experiment/scientific_integrated_runtime.env" ]] && { log "loading operational env file"; set -a; . experiment/scientific_integrated_runtime.env; set +a; }
  require_file "$SIM_ENV"
  # the OMNeT/INET setenv scripts reference unbound vars + print a banner -> relax nounset/errexit and send
  # the banner to stderr so stdout stays clean machine-readable output (env changes persist across redirection)
  set +u; set +e
  # shellcheck disable=SC1090
  { . "$SIM_ENV"; deactivate 2>/dev/null || true; } >&2
  set -u; set -e
  mkdir -p "$OPERATOR_LOG_DIR"
  require_command git; require_command docker; require_command "$PY"
}

_dvd_teardown_if_configured() {
  if [[ "$AUTO_STOP_DVD" == "1" && "${_KEEP_UP:-0}" != "1" ]]; then
    log "tearing down DVD runtime (AUTO_STOP_DVD=1)"; labctl dvd down >/dev/null 2>&1 || true
  fi
}
on_err()  { local ec=$?; log "ERROR (exit=$ec) — preserving all scientific output; launching no new work"; [[ "$KEEP_DVD_UP_ON_FAILURE" == "1" ]] && _KEEP_UP=1; }
on_int()  { log "INTERRUPT — stopping safely; scientific output/manifests preserved (no destructive cleanup)"; exit 130; }
on_exit() { _dvd_teardown_if_configured; }
trap on_err ERR; trap on_int INT TERM; trap on_exit EXIT

# ------------------------------------------------------------ gates
verify_repository() {
  local branch head
  branch="$(git -C "$REPO" branch --show-current)"
  head="$(git -C "$REPO" rev-parse HEAD)"
  [[ "$branch" == "feat/a3-multi-uav" ]] || die "wrong branch: $branch (expected feat/a3-multi-uav)"
  # scientific baseline must be an ancestor (we build only operational descendants on the freeze)
  git -C "$REPO" merge-base --is-ancestor "$SCI_BASELINE_HEAD" HEAD 2>/dev/null \
    || die "scientific baseline $SCI_BASELINE_HEAD is not an ancestor of HEAD $head"
  ok "repo: branch=$branch head=$head (baseline $SCI_BASELINE_HEAD is ancestor)"
}
verify_dependencies() {
  docker ps >/dev/null 2>&1 || die "Docker daemon not usable (docker ps failed)"
  ok "docker usable"
  command -v ollama >/dev/null 2>&1 && ollama list >/dev/null 2>&1 && ok "ollama reachable" || log "ollama list not reachable (experiment verify will enforce digests)"
}
verify_network() {
  local out
  out="$(labctl network matrix)" || die "network matrix failed"
  local ready reals ctx
  ready="$(printf '%s' "$out" | jqget "['all_ready']")"
  reals="$(printf '%s' "$out" | jqget "['distinct_network_realizations']")"
  ctx="$(printf '%s' "$out" | jqget "['scenario_contexts']")"
  [[ "$ready" == "True" && "$reals" == "8" && "$ctx" == "24" ]] || die "network matrix not ready (ready=$ready reals=$reals ctx=$ctx)"
  ok "network matrix: N0-N3 ready, realizations=$reals contexts=$ctx"
  if [[ "$NETWORK_VERIFY_TRACES" == "1" ]]; then
    log "network verify --all (deterministic trace-hash reconstruction; may take minutes)"
    labctl network verify --all >/dev/null 2>&1 && ok "all 24 contexts reconstruct to frozen trace hashes" \
      || die "network verify --all failed (trace hash mismatch)"
  else
    log "NETWORK_VERIFY_TRACES=0 -> skipped slow trace re-verification (matrix readiness checked)"
  fi
}
experiment_verify() {
  local out pass
  out="$(labctl experiment verify)" || { printf '%s\n' "$out"; die "experiment verify FAILED (hard scientific-identity gate)"; }
  pass="$(printf '%s' "$out" | jqget "['VERIFY_PASS']")"
  [[ "$pass" == "True" ]] || { printf '%s\n' "$out"; die "experiment verify did not PASS"; }
  ok "experiment verify PASS (frozen scientific identities + stat-spec + runner activation)"
}
check_disk() {
  local free; free="$(df -PBG "$REPO" | awk 'NR==2{gsub("G","",$4);print $4}')"
  (( free >= MIN_FREE_GB )) || die "insufficient disk: ${free}GB free < MIN_FREE_GB=${MIN_FREE_GB}"
  ok "disk free ${free}GB (>= ${MIN_FREE_GB}GB)"
}

# ------------------------------------------------------------ DVD
dvd_up() {
  [[ "$AUTO_START_DVD" == "1" ]] || { log "AUTO_START_DVD=0 -> assuming DVD already up"; return 0; }
  log "starting DVD-derived runtime (MD1-4, HD1; GCS is a modeled FANET/mission node)"
  labctl dvd up >/dev/null 2>&1 || die "labctl dvd up failed"
  local i n; for ((i=1;i<=DVD_HEALTH_RETRIES;i++)); do            # bounded HEALTH-CHECK retries only
    n="$(labctl dvd status | "$PY" -c "import sys,json;d=json.load(sys.stdin);print(sum(1 for k in ('MD1','MD2','MD3','MD4','HD1') if d.get(k,{}).get('running') and d.get(k,{}).get('cyber_surface_http')))" 2>/dev/null || echo 0)"
    [[ "$n" == "5" ]] && { ok "DVD swarm healthy (5/5 nodes; Flask service + DB ready)"; return 0; }
    log "waiting for DVD nodes ($n/5) ... ($i/$DVD_HEALTH_RETRIES)"; sleep "$DVD_HEALTH_SLEEP"
  done
  die "DVD swarm did not become healthy within $((DVD_HEALTH_RETRIES*DVD_HEALTH_SLEEP))s"
}
dvd_status() { labctl dvd status; }

# ------------------------------------------------------------ scientific run (frozen runner; authorization scoped)
_run_rq() {
  local rq="$1"                                                  # split from logf: `local a=$1 b=${a}` is unbound under set -u
  local logf="$OPERATOR_LOG_DIR/${rq}_$(_ts).log"
  local sched; sched="$(labctl experiment plan "$rq" | jqget "['scheduled_cells']")"
  log "$rq scientific design: scheduled_cells=$sched (24 contexts x 4 arms). Executing frozen manifest order."
  log "operator log: $logf (NOT scientific raw data)"
  # authorization exists ONLY for this invocation; no global export. NO retry wrapper around scientific cells.
  if [[ "$TEE_CONSOLE" == "1" ]]; then
    ( cd "$REPO" && SCIENTIFIC_EXECUTE=1 "${LABCTL[@]}" experiment run "$rq" ) 2>&1 | tee "$logf"
  else
    ( cd "$REPO" && SCIENTIFIC_EXECUTE=1 "${LABCTL[@]}" experiment run "$rq" ) >"$logf" 2>&1
  fi
}
run_rq2() { check_disk; _run_rq rq2; }
run_rq1() { check_disk; _run_rq rq1; }

verify_integrity() {
  local rq="$1" out pass
  out="$(labctl experiment integrity "$rq")" ; pass="$(printf '%s' "$out" | jqget "['INTEGRITY_PASS']")"
  printf '%s\n' "$out"
  [[ "$pass" == "True" ]] || die "$rq integrity FAILED — stopping (no downstream step)"
  ok "$rq integrity PASS"
}
verify_full_dataset() { verify_integrity rq2; verify_integrity rq1; }

operator_checkpoint() {
  [[ "$REQUIRE_MANUAL_CHECKPOINT_BETWEEN_RQ2_RQ1" == "1" ]] || { log "checkpoint disabled -> continuing to RQ1"; return 0; }
  if [[ -t 0 ]]; then
    printf '\nRQ2 collection and integrity completed. No treatment analysis has been performed.\n'
    printf 'Press ENTER to continue to RQ1, or Ctrl+C to stop safely.\n'; read -r _
  else
    log "non-interactive stdin -> continuing to RQ1 (checkpoint auto-continue)"
  fi
}
run_reducer()  { [[ "$AUTO_REDUCE"  == "1" ]] && { log "running frozen deterministic reducer"; labctl experiment reduce; } || log "AUTO_REDUCE=0 -> skipped"; }
run_analysis() { [[ "$AUTO_ANALYZE" == "1" ]] && { log "running frozen analysis (exact clusterwise sign-flip)"; labctl experiment analyze; } || log "AUTO_ANALYZE=0 -> analysis NOT auto-run (avoids viewing results during collection)"; }

print_plan() {
  local rq="${1:-rq2}"
  echo "PLAN ($rq) — operational preview, NO science executed:"
  echo "  preflight: load_env -> verify_repository -> verify_dependencies -> verify_network -> experiment verify"
  echo "  dvd:       AUTO_START_DVD=$AUTO_START_DVD -> labctl dvd up + health"
  echo "  run:       SCIENTIFIC_EXECUTE=1 ${LABCTL[*]} experiment run $rq   (frozen manifest owns order/params)"
  labctl experiment plan "$rq"
}

# ------------------------------------------------------------ live observer (read-only; never affects science)
observe_fg() {
  local mode="$1"
  log "starting READ-ONLY observer ($mode) on http://$LIVE_OBSERVER_HOST:$LIVE_OBSERVER_PORT  (Ctrl+C to stop; experiment unaffected)"
  [[ "$LIVE_OBSERVER_OPEN_BROWSER" == "1" ]] && command -v xdg-open >/dev/null 2>&1 && xdg-open "http://$LIVE_OBSERVER_HOST:$LIVE_OBSERVER_PORT" >/dev/null 2>&1 || true
  exec "$PY" experiment/lab/live_observer.py --mode "$mode" --host "$LIVE_OBSERVER_HOST" --port "$LIVE_OBSERVER_PORT"
}
demo_observe() {
  # DEMO is only for scientific_episode=false data; refuse if any scientific dataset exists
  if "$PY" -c "import sys;sys.path.insert(0,'.');from experiment.lab import live_observer_state as S;sys.exit(1 if S.any_scientific_present() else 0)"; then
    log "generating a non-scientific rehearsal record for DEMO (fixture actor; scientific_episode=false)"
    "$PY" -c "import sys;sys.path.insert(0,'.');from experiment.lab import live_observer_state as S;print(S.demo_rehearse())"
    observe_fg demo
  else
    die "REFUSING demo-observe: an active scientific_episode=true dataset exists (fail-safe redaction)"
  fi
}
maybe_start_observer_bg() {
  [[ "$START_LIVE_OBSERVER" == "1" ]] || return 0
  log "launching background READ-ONLY observer (safe mode) — a crash here cannot affect the experiment"
  ( "$PY" experiment/lab/live_observer.py --mode safe --host "$LIVE_OBSERVER_HOST" --port "$LIVE_OBSERVER_PORT" \
      >"$OPERATOR_LOG_DIR/observer_$(_ts).log" 2>&1 & echo "observer pid $!" ) || log "observer failed to start (ignored; science continues)"
}

preflight() { load_environment; verify_repository; verify_dependencies; verify_network; experiment_verify; ok "PREFLIGHT PASS (0 scientific episodes generated)"; }

do_all() {
  preflight; dvd_up
  run_rq2; verify_integrity rq2
  operator_checkpoint
  run_rq1; verify_integrity rq1
  verify_full_dataset
  run_reducer; run_analysis
  print_summary
}
print_summary() {
  echo "==================== SUMMARY ===================="; labctl experiment status; echo "================================================="
  ok "done (DVD teardown per AUTO_STOP_DVD=$AUTO_STOP_DVD)"
}

usage() { cat <<EOF
Usage: $(basename "$0") <mode>
  preflight        env+repo+deps+network+experiment verify (0 episodes)
  rq2              collect the frozen 96-cell RQ2/RQ3 matrix (+ integrity)
  rq1              collect the frozen 96-cell RQ1 matrix (+ integrity)
  all              preflight -> rq2 -> integrity -> checkpoint -> rq1 -> integrity -> reduce [-> analyze if AUTO_ANALYZE=1]
  status           operational accounting only (no efficacy)
  integrity        validate collected data (never executes a cell)
  reduce           frozen deterministic reducer
  analyze          frozen exact clusterwise sign-flip analysis (RQ2 primary)
  observe          READ-ONLY scientific-safe live dashboard (http://127.0.0.1:8765)
  demo-observe     READ-ONLY DEMO dashboard (scientific_episode=false only; refuses if a scientific dataset exists)
  --print-plan rq2 show operational plan without executing science
Operational settings: experiment/scientific_integrated_runtime.env (copy from .example). Scientific params are frozen.
EOF
}

main() {
  local mode="${1:-}"
  case "$mode" in
    preflight) preflight ;;
    rq2)       preflight; dvd_up; maybe_start_observer_bg; run_rq2; verify_integrity rq2; run_reducer; print_summary ;;
    rq1)       preflight; dvd_up; maybe_start_observer_bg; run_rq1; verify_integrity rq1; run_reducer; print_summary ;;
    all)       do_all ;;
    observe)      load_environment; observe_fg safe ;;
    demo-observe) load_environment; demo_observe ;;
    status)    load_environment; labctl experiment status ;;
    integrity) load_environment; labctl experiment integrity ;;
    reduce)    load_environment; labctl experiment reduce ;;
    analyze)   load_environment; labctl experiment analyze ;;
    --print-plan) load_environment >/dev/null 2>&1 || true; cd "$REPO"; print_plan "${2:-rq2}" ;;
    -h|--help|"") usage ;;
    *) usage; die "unknown mode: $mode" ;;
  esac
}
main "$@"

#!/usr/bin/env bash
# validate_repository.sh — REPORT-ONLY repository structure & naming checks.
# Performs NO modifications and NO auto-fix. Exit non-zero if any issue found.
#
# The vendored DVD submodule (upstream/Damn-Vulnerable-Drone/**) is EXCLUDED from
# project naming/markdown/empty-file checks — it is third-party code we do not
# police. The submodule PIN (upstream/DVD_UPSTREAM_PIN.txt) and .gitmodules ARE
# still checked (see the "Upstream submodule pin" section).
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$REPO_ROOT"

issues=0
hdr()  { printf '\n== %s ==\n' "$*"; }
bad()  { printf '  [ISSUE] %s\n' "$*"; issues=$((issues+1)); }
warn() { printf '  [WARN ] %s\n' "$*"; }
good() { printf '  [ ok  ] %s\n' "$*"; }

# ---- shared exclusion set -------------------------------------------------
# Prune the vendored submodule tree and local/generated dirs. NOTE: this prunes
# only 'upstream/Damn-Vulnerable-Drone' — 'upstream/DVD_UPSTREAM_PIN.txt' stays in scope.
scan_files() {
  find . \( -path './.git' -o -path './upstream/Damn-Vulnerable-Drone' \
            -o -path './.venv' -o -path './artifacts' \
            -o -path './stack_generator/generated' \) -prune -o -type f -print
}
scan_dirs() {
  find . \( -path './.git' -o -path './upstream/Damn-Vulnerable-Drone' \
            -o -path './.venv' -o -path './artifacts' \
            -o -path './stack_generator/generated' \) -prune -o -type d -print
}

# 1. Zone.Identifier artifacts
hdr "Windows Zone.Identifier artifacts"
z="$(scan_files | grep ':Zone.Identifier' || true)"
if [ -n "$z" ]; then echo "$z" | while read -r f; do bad "Zone.Identifier: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 2. Filenames with spaces
hdr "Filenames containing spaces"
s="$(scan_files | grep ' ' || true)"
if [ -n "$s" ]; then echo "$s" | while read -r f; do bad "space in name: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 3. Non-ASCII / Hangul filenames
hdr "Non-ASCII filenames"
na="$(scan_files | LC_ALL=C grep -P '[^\x00-\x7F]' || true)"
if [ -n "$na" ]; then echo "$na" | while read -r f; do bad "non-ASCII name: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 4. Forbidden version-ish tokens in FILE NAMES (not contents)
hdr "Forbidden filename tokens (final/latest/copy/new/v2)"
ft="$(scan_files | grep -E '(_|-|\b)(final|latest|copy|new|v2)(\b|_|-|\.)' -i || true)"
if [ -n "$ft" ]; then echo "$ft" | while read -r f; do bad "suspect filename token: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 5. Case-insensitive duplicate paths
hdr "Case-only duplicate filenames"
dup="$(scan_files | tr 'A-Z' 'a-z' | sort | uniq -d || true)"
if [ -n "$dup" ]; then echo "$dup" | while read -r f; do bad "case-collision: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 6. Empty markdown files
hdr "Empty markdown files"
em="$(scan_files | grep -E '\.md$' | while read -r f; do [ -s "$f" ] || echo "$f"; done || true)"
if [ -n "$em" ]; then echo "$em" | while read -r f; do bad "empty markdown: $f"; done
  issues=$((issues+1)); else good "none"; fi

# 7. Empty directories (informational)
hdr "Empty directories"
ed="$(scan_dirs | while read -r d; do [ -n "$(ls -A "$d" 2>/dev/null)" ] || echo "$d"; done || true)"
if [ -n "$ed" ]; then echo "$ed" | while read -r d; do printf '  [note ] empty dir: %s\n' "$d"; done
  else good "none"; fi

# 8. Required documents present
hdr "Required documents"
req=(
  CLAUDE.md
  docs/DVD_FANET_HONEYDRONE_SPEC.md
  docs/REPO_AUDIT.md
  docs/DVD_COMPONENT_MAP.md
  docs/DVD_NATIVE_ATTACK_SURFACE_MAPPING.md
  docs/ATTACKER_DECISION_MODEL.md
  docs/HONEYDRONE_DECEPTION_MODEL.md
  docs/BASELINE_AND_ABLATION_MATRIX.md
  docs/TOPOLOGY_AND_SURVIVABILITY_PLAN.md
  docs/REFERENCE_TRACEABILITY_MATRIX.md
  docs/SELF_REVIEW_AND_RESEARCH_GAPS.md
  docs/IMPLEMENTATION_PLAN.md
  docs/STATUS.md
  docs/PROJECT_STATE.md
  docs/REPOSITORY_STRUCTURE_AND_DOCUMENT_RULES.md
)
for f in "${req[@]}"; do
  if [ -f "$f" ]; then good "$f"; else bad "missing required doc: $f"; fi
done

# 9. ADR numbering: no duplicate 4-digit prefixes, kebab-case
hdr "ADR numbering & naming"
if [ -d docs/adr ]; then
  nums="$(find docs/adr -name '*.md' -printf '%f\n' | grep -oE '^[0-9]{4}' | sort)"
  d="$(echo "$nums" | uniq -d || true)"
  [ -n "$d" ] && bad "duplicate ADR number(s): $d" || good "no duplicate ADR numbers"
  for f in $(find docs/adr -name '*.md' -printf '%f\n'); do
    echo "$f" | grep -qE '^[0-9]{4}-[a-z0-9]+(-[a-z0-9]+)*\.md$' \
      || bad "ADR name not NNNN-kebab-case: $f"
  done
else
  bad "docs/adr missing"
fi

# 10. Canonical alias-directory misuse at repo root
hdr "Canonical directory aliases"
for alias in mcp tools_server tool_server defender deception honeypot \
             attack_agent red_agent llm_attacker evaluator judge validator_engine \
             experiments runner simulation generator compose_generator config settings \
             results outputs runtime; do
  [ -d "$alias" ] && bad "non-canonical directory present: $alias/" || true
done
good "alias check complete"

# 11. Broken relative markdown links (basic; excludes vendored submodule)
hdr "Relative markdown links (basic existence check)"
link_issues=0
for md in $(scan_files | grep -E '\.md$'); do
  dir="$(dirname "$md")"
  links="$(grep -oE '\]\(([^)]+\.md)(#[^)]*)?\)' "$md" 2>/dev/null | sed -E 's/\]\(([^)#]+).*/\1/' || true)"
  [ -z "$links" ] && continue
  while IFS= read -r link; do
    [ -z "$link" ] && continue
    case "$link" in http*|/*) continue;; esac
    if [ ! -f "$dir/$link" ]; then
      printf '  [ISSUE] %s -> %s (not found)\n' "$md" "$link"; link_issues=$((link_issues+1))
    fi
  done <<< "$links"
done
if [ "$link_issues" -eq 0 ]; then good "no broken relative .md links"; else issues=$((issues+1)); fi

# 12. Canonical IP/port consistency spot-check
hdr "Canonical IP/port spot-check"
for token in "10.20.0.1" "10.20.0.99" "10.20.0.250" "8443" "9443" "14550" "698"; do
  n="$(grep -rl "$token" docs 2>/dev/null | wc -l || true)"
  good "'$token' referenced in $n doc(s)"
done

# 13. Upstream submodule pin integrity (checked even though the tree is pruned)
hdr "Upstream submodule pin"
if [ -f .gitmodules ]; then good ".gitmodules present"; else bad ".gitmodules missing"; fi
PIN="upstream/DVD_UPSTREAM_PIN.txt"
if [ ! -f "$PIN" ]; then
  bad "pin file missing: $PIN"
else
  good "pin file present: $PIN"
  pin_url="$(grep -E '^url=' "$PIN" | head -n1 | cut -d= -f2- || true)"
  pin_ref="$(grep -E '^ref=' "$PIN" | head -n1 | cut -d= -f2- || true)"
  pin_res="$(grep -E '^resolved_commit=' "$PIN" | head -n1 | cut -d= -f2- || true)"
  [ -n "$pin_url" ] && good "url= present" || bad "pin file missing 'url='"
  [ -n "$pin_ref" ] && good "ref= present" || bad "pin file missing 'ref='"
  [ -n "$pin_res" ] && good "resolved_commit= present" || bad "pin file missing 'resolved_commit='"
  if [ -n "$pin_ref" ] && [ -n "$pin_res" ]; then
    if [ "$pin_ref" = "$pin_res" ]; then good "ref == resolved_commit ($pin_ref)"
    else bad "ref ($pin_ref) != resolved_commit ($pin_res)"; fi
  fi
  # Compare against the actual submodule HEAD when initialized.
  if [ -e "upstream/Damn-Vulnerable-Drone/.git" ]; then
    head_sha="$(git -C upstream/Damn-Vulnerable-Drone rev-parse HEAD 2>/dev/null || echo '?')"
    if [ "$head_sha" = "?" ]; then
      warn "submodule present but HEAD unreadable"
    elif [ -n "$pin_res" ] && [ "$head_sha" != "$pin_res" ]; then
      bad "submodule HEAD ($head_sha) != pin resolved_commit ($pin_res)"
    else
      good "submodule HEAD matches pin ($head_sha)"
    fi
  else
    warn "submodule not initialized (upstream/Damn-Vulnerable-Drone) — BLOCKED until 'scripts/bootstrap_upstream.sh'"
  fi
fi

# 14. Canonical experiment directory (singular; 'experiments/' is a forbidden alias)
hdr "Experiment directory (singular)"
if [ -d experiment ]; then good "experiment/ present"; else warn "experiment/ absent (created per phase)"; fi
[ -d experiments ] && bad "forbidden plural directory present: experiments/" || good "no experiments/ (plural)"

# 15. JSON contracts parse (schemas / policies / registries must be valid JSON)
hdr "JSON contract parseability"
json_bad=0
for j in docs/schemas/*.json attacker/*.json dvd/runtime/*.json experiment/*.json; do
  [ -e "$j" ] || continue
  if python3 -c "import json,sys; json.load(open(sys.argv[1]))" "$j" >/dev/null 2>&1; then
    :
  else
    bad "invalid JSON: $j"; json_bad=$((json_bad+1))
  fi
done
[ "$json_bad" -eq 0 ] && good "all schema/policy/registry JSON parses"

# 16. Manifest source-dependency provenance (referenced source exists + tracked + hash matches)
hdr "Manifest source-dependency provenance"
if python3 "$REPO_ROOT/scripts/validate_manifest_sources.py" >/tmp/_ms.out 2>&1; then
  good "$(tail -n1 /tmp/_ms.out)"
else
  while IFS= read -r line; do
    case "$line" in *ISSUE*) bad "${line#*\[ISSUE\] }";; esac
  done < /tmp/_ms.out
fi
rm -f /tmp/_ms.out

# Summary
hdr "Summary"
if [ "$issues" -eq 0 ]; then
  echo "  No blocking issues found (see [note]/[WARN] lines for informational items)."
  exit 0
else
  echo "  Found $issues issue category hit(s). Review [ISSUE] lines above."
  exit 1
fi

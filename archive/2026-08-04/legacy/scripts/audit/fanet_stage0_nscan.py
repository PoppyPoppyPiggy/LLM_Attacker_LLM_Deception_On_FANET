#!/usr/bin/env python3
"""FANET-0 §1 — N-series retirement scan. READ-ONLY.

Greps the repo for the retired-profile tokens and classifies every hit. An
ACTIVE_EXPERIMENT_REFERENCE or FALSE_SEMANTIC_REFERENCE anywhere fails FANET-0.

Classification is file-role aware, because the same token means different things
in different places:
  * `N0` in docs/schemas/ is a DESIGN-STAGE label ("N0 design-time definition"),
    a separate naming scheme that predates the network profiles — a collision,
    not a profile reference.
  * `N0` inside a run_id string is a profile label attached to a run that is not
    a profile run — a false semantic reference.
Data files are aggregated to one row per (file, token, classification) so the
output stays auditable instead of listing every measurement line.

Out: results/fanet_stage0/fanet_nseries_scan.csv
"""
import os, re, csv, subprocess, sys, collections

REPO = "/home/user/honeydrone"
OUT = f"{REPO}/results/fanet_stage0"
PROFILE_TOKENS = ["N0", "N1", "N2", "N3"]
OTHER_TOKENS = ["sustained-partial-partition", "partition-recovery", "edge-instability",
                "profile_partition", "partition_state"]
TOKENS = PROFILE_TOKENS + OTHER_TOKENS

# FANET-0R taxonomy. Order matters: archive and guard are checked before "active".
ARCHIVE_AREA = ("results/_retired_n_series/",
                "simulators/omnetpp/fanet/retired_n_series/")
RETIREMENT_DOC = ("docs/audit/N_SERIES_RETIRED.md",
                  "results/mission_network_validation.README.md",
                  "docs/audit/FANET_STAGE0_REMEDIATION.md")
GUARD_FILES = ("scripts/fanet_profile_guard.sh", "scripts/mission_run_guard.py")
DATA_EXT = (".jsonl", ".csv", ".sca", ".vec", ".vci", ".log", ".json")
# Separate naming schemes that merely collide with the profile tokens.
COLLISION_RE = re.compile(
    r"N1-1|N1-2|N1_OMNETPP|N2-16|N0 design-time|N[0-9]-[0-9]|N[0-9]\.[0-9]|n[0-9]_[0-9]|"
    r"T3-M0|T3-M1|10\.20\.0|10\.31\.|RQ[0-9]|PRE_EXP|exp-[a-z]")
RUNID_RE = re.compile(r'R-[A-Za-z]*-?(N[0-3])-[A-Za-z0-9]')


def is_comment(line, path):
    s = line.lstrip()
    if path.endswith((".py",)):
        return s.startswith("#") or s.startswith('"""') or s.startswith("'''")
    if path.endswith((".sh",)):
        return s.startswith("#")
    return False


def classify(rel, line, token):
    if any(rel.startswith(p) for p in ARCHIVE_AREA):
        return "RETIRED_ARCHIVE", "inside the retired-artifact archive"
    if any(rel == p for p in RETIREMENT_DOC):
        return "RETIREMENT_DOCUMENTATION", "retirement decision record"
    if any(rel == p for p in GUARD_FILES):
        return "REJECTION_GUARD", "the refusal list a runner checks against"
    low0 = line.lower()
    if ("retired" in low0 or "refused" in low0 or "REFUSED" in line
            or "RETIRED_NETWORK_PROFILE" in line or "RETIRED_PROFILES" in line
            or "_retired_n_series" in line or "retired_n_series" in line):
        return "REJECTION_GUARD", "explicit refusal / retirement reference"
    if rel.endswith((".ned",)) and line.lstrip().startswith("//"):
        return "RETIREMENT_DOCUMENTATION", "comment in a NED file"
    if rel == ".gitignore":
        return "UNRELATED_IDENTIFIER", "ignore rule for an output directory name"
    if RUNID_RE.search(line):
        return ("FALSE_SEMANTIC_REFERENCE",
                "run_id carries a retired profile label on a non-profile run")
    if COLLISION_RE.search(line):
        return "UNRELATED_IDENTIFIER", "separate naming scheme colliding with the token"
    low = line.lower()
    if "refused" in low or "retired" in low or "REFUSED" in line:
        return "BACKWARD_COMPATIBILITY_REJECTION", "explicit refusal / retirement notice"
    if rel.startswith("scripts/audit/"):
        return "UNRELATED_IDENTIFIER", "the audit tool's own token list"
    if rel.endswith(".md"):
        return "RETIRED_DOCUMENTATION", "documentation prose"
    if is_comment(line, rel):
        return "RETIRED_DOCUMENTATION", "comment/docstring in live code"
    if token in ("profile_partition", "partition_state"):
        return "PENDING_CODE_REVIEW", "partition plumbing — resolve by reading the code"
    if rel.endswith(DATA_EXT):
        return ("FALSE_SEMANTIC_REFERENCE",
                "retired profile label recorded in a result/measurement artifact")
    return "ACTIVE_EXPERIMENT_REFERENCE", "profile token in executable code"


def main():
    os.makedirs(OUT, exist_ok=True)
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO,
                             capture_output=True, text=True).stdout.split()
    untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"],
                               cwd=REPO, capture_output=True, text=True).stdout.split()
    rows, agg = [], collections.Counter()
    agg_ex = {}
    for rel in sorted(set(tracked + untracked)):
        p = os.path.join(REPO, rel)
        if not os.path.isfile(p) or rel.startswith(("upstream/", ".git/")):
            continue
        # binaries produce garbage token hits; the audit's own outputs would self-match
        if rel.startswith(("results/fanet_stage0/", "results/fanet_stage0r/")) or rel.endswith(
                (".png", ".pdf", ".jpg", ".so", ".pyc", ".tgz", ".gz", ".zip",
                 ".vec", ".vci", ".sca")):
            continue
        try:
            if os.path.getsize(p) > 8_000_000:
                continue
            text = open(p, errors="replace").read()
        except OSError:
            continue
        is_data = rel.endswith(DATA_EXT)
        for i, line in enumerate(text.splitlines(), 1):
            for tok in TOKENS:
                if tok in PROFILE_TOKENS:
                    if not re.search(rf"\b{tok}\b", line):
                        continue
                elif tok not in line:
                    continue
                cls, why = classify(rel, line, tok)
                if is_data:
                    k = (rel, tok, cls, why)
                    agg[k] += 1
                    agg_ex.setdefault(k, (i, line.strip()[:160]))
                else:
                    rows.append({"file": rel, "line": i, "token": tok,
                                 "classification": cls, "reason": why,
                                 "occurrences": 1, "example": line.strip()[:160]})
    for (rel, tok, cls, why), n in agg.items():
        ln, ex = agg_ex[(rel, tok, cls, why)]
        rows.append({"file": rel, "line": ln, "token": tok, "classification": cls,
                     "reason": why + f" (aggregated over {n} lines)",
                     "occurrences": n, "example": ex})

    rows.sort(key=lambda r: (r["classification"], r["file"], r["line"]))
    with open(f"{OUT}/fanet_nseries_scan.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["classification", "file", "line", "token",
                                          "occurrences", "reason", "example"])
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in w.fieldnames})

    c = collections.Counter(r["classification"] for r in rows)
    tot = sum(r["occurrences"] for r in rows)
    print(f"[nscan] {len(rows)} entries ({tot} raw hits) over "
          f"{len({r['file'] for r in rows})} files")
    for k, v in c.most_common():
        n = sum(r["occurrences"] for r in rows if r["classification"] == k)
        print(f"  {k:35s} entries={v:<5d} hits={n}")
    gate_fail = sum(1 for r in rows if r["classification"] in
                    ("ACTIVE_EXPERIMENT_REFERENCE", "FALSE_SEMANTIC_REFERENCE"))
    print(f"\n  GATE: ACTIVE_EXPERIMENT_REFERENCE + FALSE_SEMANTIC_REFERENCE = {gate_fail} "
          f"({'PASS' if gate_fail == 0 else 'FAIL'})")
    for cls in ("ACTIVE_EXPERIMENT_REFERENCE", "FALSE_SEMANTIC_REFERENCE",
                "PENDING_CODE_REVIEW"):
        sel = [r for r in rows if r["classification"] == cls]
        if sel:
            print(f"\n  --- {cls} ({len(sel)}) ---")
            for r in sel[:25]:
                print(f"    {r['file']}:{r['line']} [{r['token']} x{r['occurrences']}] "
                      f"{r['example'][:100]}")
            if len(sel) > 25:
                print(f"    ... +{len(sel)-25} more (see the CSV)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

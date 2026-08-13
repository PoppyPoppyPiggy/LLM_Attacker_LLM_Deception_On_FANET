#!/usr/bin/env python3
"""A-22 verifier — the environment contract, checked statically. `make fanet-contract`

Four propositions, each of which was false on 2026-08-11 and each of which failed silently:

  (I) identity   one string names one aircraft. `uav-01` meant md1 in platform_map.yaml and
                 hd1 in aliases.py; five stored container names had not existed for weeks.
  (E) endpoints  traffic uses its own role's port. The ground-station probe used the
                 attacker's, and the honeydrone told the ground station it held 9 mission
                 items when the aircraft held 8.
  (T) toolchain  paths are discovered. Three scripts defaulted to a directory on a host that
                 was decommissioned, so "not installed" arrived as "No such file or directory".
  (A) archive    the active tree does not depend on retired code. `archive/` is history.

WHY STATIC, AND WHY IT RUNS WITHOUT THE SWARM
Every one of those defects was in the source, not in the running system, and each survived
because the thing that would have caught it needed a live testbed to run. This check needs
nothing: it reads the tree. The parts that DO need the swarm — is the resolver naming
containers that exist, do the identities match the wire — belong to FANET-F1 and stay there.

R4-2: every violation is reported as itself. Nothing here repairs what it measures, because a
checker that fixes things cannot tell you what it found.
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import re
import sys

import fanet_probe as fp

from honeydrone import aliases
from honeydrone import environment as env

# Directories that make up the ACTIVE tree. `archive/` is deliberately absent — scanning it
# would be the very dependency (A) forbids — and so are upstream/, refs/ and data/, which are
# vendored or historical and not ours to hold to this contract.
ACTIVE_DIRS = ("src", "scripts", "config", "simulators", "dockerfiles", "dvd", "tests")
ACTIVE_FILES = ("Makefile",)
SCAN_SUFFIXES = (".py", ".sh", ".yaml", ".yml", ".ini", ".ned", ".json", "")

# (I-4) A container name written as a literal. The resolver exists so that these cannot rot.
CONTAINER_LITERAL = re.compile(
    r"""["'](?:md[1-4]|hd1|uav-0[1-5])-(?:companion|flight-controller|simulator)["']""")

# (T-4) Paths belonging to somebody else's machine.
#
# ASSEMBLED, NOT WRITTEN OUT, so the pattern cannot match its own definition. Spelled in one
# piece it contained a literal Windows mount prefix and this file reported itself as a
# violation — the same self-match that made `pgrep -f` report the wrapper running the grep
# (see scripts/swarm_boot.sh). A checker that flags itself teaches people to ignore it.
_HOME = "/" + "home" + "/"
_MNT = "/" + "mnt" + "/"
FOREIGN_PATH = re.compile(
    rf"{_HOME}(?!kali\b)[A-Za-z0-9_.-]+/|{_MNT}c/|{_MNT}wsl|[A-Za-z]:\\\\")

# (A-1) An execution dependency on the archive: sourcing, running or reading a path under it.
ARCHIVE_EXEC = re.compile(
    r"""(?:bash|sh|source|\.|python3?|exec|open|Path|rglob|glob|import)\s*\(?\s*["']?[^"'\n]*archive/""")

# Generated artifacts. `net_baseline.json` is written by `make net-snapshot`: the container
# names in it are a RECORDING of what was deployed, not a reference the code resolves through,
# and rewriting them would falsify a rollback target rather than fix anything. Its staleness is
# reported separately instead of being edited away.
GENERATED = ("config/net_baseline.json",)

# Dormant: in the tree, referenced by nothing on the active path (verified: no import, no
# Makefile target, no script). Excluded from the ACTIVE scan but never silently — main() prints
# the set and why, because an exemption nobody can see is exactly how stale code survives a
# cleanup and comes back as a bug.
DORMANT = ("src/fanet_honeydrone/", "config/mission_nodes.json")


def prose_lines(path: pathlib.Path, text: str) -> set[int]:
    """Line numbers that are commentary rather than code.

    This distinction is the difference between a useful checker and one that punishes
    documentation. Every foreign path still in this tree sits inside a docstring EXPLAINING
    that the path was removed and why — the kind of record CAPABILITY.md keeps deliberately.
    A regex over raw lines flags those, and the cheapest way to go green would be to delete
    the history. So Python docstrings are excluded by line range via the parser, and `#`
    comments are excluded everywhere.

    Module-level string constants holding probe SOURCE are NOT excluded: this repo ships
    probes as text, so that text is code and has to obey the same rules.
    """
    out: set[int] = set()
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("//"):
            out.add(i)
    if path.suffix != ".py":
        return out
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(node, clean=False) is None:
            continue
        first = node.body[0]
        out.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return out


def active_files() -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for d in ACTIVE_DIRS:
        base = fp.REPO / d
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            rel = str(p.relative_to(fp.REPO))
            if not (p.is_file() and p.suffix in SCAN_SUFFIXES):
                continue
            if "__pycache__" in p.parts:
                continue
            if rel in GENERATED or rel in DORMANT or any(rel.startswith(d_) for d_ in DORMANT):
                continue
            out.append(p)
    for f in ACTIVE_FILES:
        if (fp.REPO / f).is_file():
            out.append(fp.REPO / f)
    return sorted(out)


def scan(files: list[pathlib.Path], pattern: re.Pattern, skip_comments: bool,
         exempt: tuple[str, ...] = ()) -> list[dict]:
    hits = []
    for p in files:
        rel = str(p.relative_to(fp.REPO))
        if any(rel.startswith(e) or rel == e for e in exempt):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        skip = prose_lines(p, text) if skip_comments else set()
        for i, line in enumerate(text.splitlines(), 1):
            if i in skip:
                continue
            if pattern.search(line):
                hits.append({"file": rel, "line": i, "text": line.strip()[:160]})
    return hits


def check_identity(files: list[pathlib.Path]) -> dict:
    """(I) Three namespaces, no collisions, no stored container names."""
    v: list[str] = []
    nodes = env.platform()
    infra = set(nodes)
    alias_ns = set(aliases.internal_map(aliases.ALIAS_SEED))

    if infra & alias_ns:
        v.append(f"I-1: infrastructure ids collide with attacker aliases: "
                 f"{sorted(infra & alias_ns)}")

    pm_path = fp.REPO / "config/platform_map.yaml"
    pm_text = pm_path.read_text(encoding="utf-8")
    pm_skip = prose_lines(pm_path, pm_text)
    for i, line in enumerate(pm_text.splitlines(), 1):
        if i in pm_skip:
            continue
        if "platform_id" in line:
            v.append(f"I-1: platform_map.yaml:{i} still carries `platform_id` — the primary "
                     f"key must be the infrastructure id, not a seed-derived alias")
        if re.search(r"(companion|flight_controller|simulator)\s*:\s*\S+-", line):
            v.append(f"I-2: platform_map.yaml:{i} stores a container name: "
                     f"{line.strip()[:100]}")

    # I-4: literals anywhere in the active tree. `aliases.py` is exempt — it is the resolver,
    # and its own test vectors are the definition rather than a copy of it.
    for hit in scan(files, CONTAINER_LITERAL, skip_comments=True,
                    exempt=("src/honeydrone/aliases.py", "tests/")):
        v.append(f"I-4: {hit['file']}:{hit['line']} container name literal :: {hit['text']}")

    # I-5: an assumption that a particular aircraft is a particular alias or address.
    for hit in scan(files, re.compile(r"hd1\s*(?:==|is|:)\s*['\"]?uav-0\d"), skip_comments=True):
        v.append(f"I-5: {hit['file']}:{hit['line']} assumes hd1's alias :: {hit['text']}")

    return {"violations": v,
            "infrastructure_ids": sorted(infra),
            "alias_namespace": sorted(alias_ns),
            "mapping": {n.infra_id: {"container_companion": n.companion,
                                     "container_fc": n.flight_controller,
                                     "attacker_alias": n.attacker_alias,
                                     "sysid": n.sysid,
                                     "evaluator_role": n.evaluator_role,
                                     "omnet_node": n.omnet_node}
                        for n in nodes.values()}}


def check_endpoints() -> dict:
    """(E) Roles have distinct ports, one source, and a refusal when crossed."""
    v: list[str] = []
    ports: dict[int, list[str]] = {}
    for role, ep in env.ENDPOINTS.items():
        ports.setdefault(ep.port, []).append(role)
    if env.endpoint("trusted_gcs").port == env.endpoint("attacker").port:
        v.append("E-2: trusted_gcs and attacker share a port; the split must be by port, not "
                 "by a condition on one port")
    for port, roles in ports.items():
        if len(roles) > 1 and {"trusted_gcs", "attacker"} & set(roles):
            v.append(f"E-2: port {port} is shared by {roles}")

    # E-1 is enforced at runtime; verify the enforcement actually refuses (R-E).
    refused = []
    for actor, role in (("swarm-gcs", "attacker"), ("attacker-sidecar", "trusted_gcs"),
                        ("attacker-sidecar", "backplane")):
        try:
            env.assert_role_allowed(actor, role)
            v.append(f"E-1: {actor} was ALLOWED to use the {role} endpoint; the guard does "
                     f"not refuse")
        except env.RoleViolation:
            refused.append(f"{actor}->{role}")

    # The boot path must actually launch the trusted endpoint, or the contract is a comment.
    # The boot script keeps the port in a shell variable, so match the VALUE it assigns and
    # the flag that uses it — a literal `:14551` only ever exists after expansion.
    boot = (fp.REPO / "scripts/swarm_boot.sh").read_text(encoding="utf-8")
    port = env.endpoint("trusted_gcs").port
    if not (re.search(rf"GCS_CONTROL_TCP=\s*{port}\b", boot)
            and re.search(r"-p \$GCS_IP:\$GCS_CONTROL_TCP", boot)):
        v.append(f"E-3: scripts/swarm_boot.sh does not configure the trusted_gcs endpoint "
                 f"(:{port}) on the router")

    return {"violations": v,
            "roles": {r: {"proto": e.proto, "port": e.port, "network": e.network,
                          "reachable_from": list(e.reachable_from)}
                      for r, e in env.ENDPOINTS.items()},
            "guard_refused": refused}


def check_toolchain(files: list[pathlib.Path]) -> dict:
    """(T) No foreign paths in the active tree; discovery answers or says TOOLCHAIN_MISSING."""
    v = []
    for hit in scan(files, FOREIGN_PATH, skip_comments=True):
        v.append(f"T-4: {hit['file']}:{hit['line']} foreign path :: {hit['text']}")
    found = env.find_omnetpp()
    if found["state"] not in ("FOUND", env.TOOLCHAIN_MISSING):
        v.append(f"T-2: discovery returned an unexpected state {found['state']!r}")
    if found["state"] == env.TOOLCHAIN_MISSING and found.get("root"):
        v.append("T-2: discovery reported MISSING but still produced a root path")
    return {"violations": v, "discovery": found}


def check_archive(files: list[pathlib.Path]) -> dict:
    """(A) The active tree neither runs nor reads anything under archive/."""
    v = []
    for hit in scan(files, ARCHIVE_EXEC, skip_comments=True):
        v.append(f"A-1: {hit['file']}:{hit['line']} archive dependency :: {hit['text']}")
    missing_ok = not list((fp.REPO / "scripts").rglob("fanet_emu_wire.sh"))
    if not missing_ok:
        v.append("A-2: fanet_emu_wire.sh has been recreated in the active tree; the retired "
                 "coupling must not be restored here")
    archive_present = (fp.REPO / "archive").is_dir()
    if not archive_present:
        v.append("A-3: archive/ is gone — it is history and must not be deleted")
    return {"violations": v, "archive_dir_present": archive_present}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="print the evidence object only")
    args = ap.parse_args()

    ts, st = fp.now_iso(), fp.stamp()
    files = active_files()
    parts = {"identity": check_identity(files), "endpoints": check_endpoints(),
             "toolchain": check_toolchain(files), "archive": check_archive(files)}
    total = sum(len(p["violations"]) for p in parts.values())

    if not args.json:
        print(f"A-22 environment contract  ts={ts}  active files scanned={len(files)}")

        print("\n[I] identity namespaces")
        idm = parts["identity"]
        print(f"  infrastructure: {idm['infrastructure_ids']}")
        print(f"  attacker alias: {idm['alias_namespace']}  (seed={aliases.ALIAS_SEED})")
        for k, m in idm["mapping"].items():
            print(f"    {k:<4} -> companion {m['container_companion']:<18} "
                  f"fc {m['container_fc']:<24} alias {m['attacker_alias']} "
                  f"sysid {m['sysid']} role {m['evaluator_role']} omnet {m['omnet_node']}")

        print("\n[E] endpoint roles")
        for r, e in parts["endpoints"]["roles"].items():
            print(f"    {r:<18} {e['proto']}/{e['port']:<6} {e['network']:<18} "
                  f"from {e['reachable_from']}")
        print(f"  guard refused: {parts['endpoints']['guard_refused']}")

        print("\n[T] toolchain discovery")
        d = parts["toolchain"]["discovery"]
        print(f"    state={d['state']} root={d.get('root')} via={d.get('via')}")
        for t in d.get("tried", []):
            print(f"      tried {t['source']}: usable={t['usable']}")

        print("\n[A] archive independence")
        print(f"    archive/ present (history kept): "
              f"{parts['archive']['archive_dir_present']}")

        # Printed, not hidden. These are the only files the ACTIVE scan skipped, and each one
        # is a decision the reader is entitled to disagree with.
        print("\n[skipped by the active scan — stated, not silent]")
        for g in GENERATED:
            print(f"    generated  {g}  (written by `make net-snapshot`; its container names "
                  f"are a recording)")
        for d in DORMANT:
            print(f"    dormant    {d}  (no import, no Makefile target, no script references "
                  f"it; still carries pre-alias container names)")

        print(f"\nVERIFY target=fanet-contract ts={ts}")
        for name, part in parts.items():
            print(f"  {'PASS' if not part['violations'] else 'FAIL'}  {name} "
                  f"({len(part['violations'])} violations)")
            for x in part["violations"]:
                print(f"      {x}")

    ev = fp.write_evidence(f"fanet-contract-{st}", {"ts": ts, "unit": "A-22", "parts": parts,
                                                    "files_scanned": len(files),
                                                    "generated_skipped": list(GENERATED),
                                                    "dormant_skipped": list(DORMANT),
                                                    "violations": total})
    if not args.json:
        print(f"EVIDENCE={ev.relative_to(fp.REPO)}")
        print(f"RESULT=FANET-CONTRACT:{'PASS' if total == 0 else 'FAIL'} violations={total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

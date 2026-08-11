#!/usr/bin/env python3
"""May this run produce paper data? `make experiment-preflight`  (S-01, spec §1)

WHY THIS EXISTS AS A SEPARATE, EARLIEST STEP
`RUN=experiment` used to be a label. The Makefile printed a note that the paper episode is 600
seconds and then ran whatever `SECS` said; the direct entry point defaulted to 60. Nothing
checked that the honeydrone had passed G5-2 on the code about to be run. So the two ways an
unusable episode gets made — wrong duration, ungated deception surface — were both reachable
without a single failure being raised, and the cost is only visible afterwards, when the run is
already spent.

This validator is called by BOTH entry points (E-02): `make campaign` calls it before any
container is touched, and `scripts/test_attacker.py` calls it as the first thing it does, so
bypassing Make does not bypass the gate.

WHAT IT DOES NOT DO
It does not re-run G5-2 — that needs a live swarm and would make every campaign start with a
40-repeat timing probe. It verifies an *attestation*: a manifest produced by S-02's
`scripts/parity_attest.py`, naming the exact evidence files, their hashes, and the environment
they were produced in. Until S-02 exists no manifest does, and C1-C3 experiments are blocked by
`G52_ATTESTATION_MISSING`. That is the intended state, not a gap.

WHY HEAD IS NOT ENOUGH (spec §1 「Attestation 계약 — 확정」)
A timing gate depends on the image and the deployment as much as on the source. The same commit
with a rebuilt companion image, a regenerated compose file or an edited CTI corpus is a
different system, and a PASS carried across that boundary attests to a machine that no longer
exists. So the manifest binds HEAD *and* the compose file, the three configuration files, the
alias source and the immutable digest of every image the compose references — and every one of
them is recomputed here, against the tree and the daemon, before the gate opens.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import yaml                                                          # noqa: E402

from honeydrone import conditions, paths                              # noqa: E402
from honeydrone.evaluator import event_ledger                         # noqa: E402

# spec §1 「Attestation 계약 — 확정」. None of these are this file's choice.
SCHEMA_VERSION = "honeydrone.g52-attestation.v1"
ATTESTATION_NAME = "g52-{condition}.json"
COMPOSE_PATH = "dvd/compose/kali-swarm.generated.yaml"
CONFIG_PATHS = ("config/swarm_nodes.yaml",
                "config/attacker/cti_corpus.json",
                "config/defender/policy_catalog.yaml")
ALIAS_SOURCE_PATH = "src/honeydrone/aliases.py"
MD_CONTROLS = ("md1", "md2", "md3", "md4")      # spec E-03: four leave-one-out controls

# spec §1 algorithm gives both of these; neither is chosen here.
MIN_REPEATS = 40                                # HARDCODED: spec §1, `repeats < 40` -> FAIL
EXPERIMENT_SECONDS = event_ledger.EXPERIMENT_SECONDS

# C0 is the sham condition: same shape, same path, deception disabled. There is no honeydrone
# surface to be indistinguishable from, so no G5-2 attestation applies (E-04). Every other rule
# — duration, snapshots, ledger completeness — applies to it unchanged.
UNATTESTED_CONDITIONS = ("C0",)

GIT_TIMEOUT_S = 30                              # HARDCODED: local `git rev-parse`, no network
DOCKER_TIMEOUT_S = 60                           # HARDCODED: matches test_attacker.py's wrapper
HASH_CHUNK = 1 << 20                            # HARDCODED: 1 MiB read granularity


class Failure(dict):
    def __init__(self, code: str, condition: str = "", detail: str = ""):
        super().__init__(code=code, condition=condition, detail=detail)


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(HASH_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def current_head() -> str:
    """The commit the run is about to happen on. Raises rather than returning a placeholder:
    an attestation compared against an unknown head is compared against nothing."""
    r = subprocess.run(["git", "-C", str(paths.REPO), "rev-parse", "HEAD"],
                       capture_output=True, text=True, timeout=GIT_TIMEOUT_S)
    if r.returncode != 0:
        raise RuntimeError(f"git rev-parse HEAD failed: {r.stderr.strip()}")
    return r.stdout.strip()


def compose_images() -> list[str]:
    """Every image the generated compose actually references.

    Read from the compose file rather than from the manifest, so a manifest that simply omits an
    image cannot shrink the set it has to account for.
    """
    doc = yaml.safe_load((paths.REPO / COMPOSE_PATH).read_text(encoding="utf-8")) or {}
    return sorted({s["image"] for s in (doc.get("services") or {}).values()
                   if isinstance(s, dict) and s.get("image")})


def live_image_digests(refs: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Immutable id of each image, read from the daemon through the repo's wrapper.

    Returns (digests, errors). A ref the daemon could not answer for lands in `errors` with the
    reason, and the caller fails closed on it — the reason is kept because "the daemon is down"
    and "that image is not built here" need different fixes and look identical otherwise.
    """
    digests: dict[str, str] = {}
    errors: dict[str, str] = {}
    for ref in refs:
        r = subprocess.run(["bash", str(paths.SCRIPTS / "dockerw.sh"), "image", "inspect",
                            ref, "--format", "{{.Id}}"],
                           capture_output=True, text=True, timeout=DOCKER_TIMEOUT_S)
        if r.returncode == 0 and r.stdout.strip():
            digests[ref] = r.stdout.strip()
        else:
            errors[ref] = (r.stderr.strip() or r.stdout.strip()
                           or f"exit {r.returncode}")[:160]
    return digests, errors


def _require(att: dict, field: str, cond: str, failures: list) -> object:
    if field not in att:
        failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond, field))
        return None
    return att[field]


def _check_environment(att: dict, cond: str, image_digests, failures: list) -> None:
    """Recompute every bound value against the tree and the daemon. HEAD-only is not allowed."""
    # --- compose, config, alias source: files, hashed here and now -------------------------
    expected = {COMPOSE_PATH: _require(att, "compose_sha256", cond, failures),
                ALIAS_SOURCE_PATH: _require(att, "alias_source_sha256", cond, failures)}
    cfg = _require(att, "config_sha256", cond, failures)
    if cfg is not None and not isinstance(cfg, dict):
        failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond,
                                "config_sha256 must map each configuration path to its hash"))
        cfg = None
    for rel in CONFIG_PATHS:
        if cfg is None:
            expected[rel] = None
        elif rel not in cfg:
            failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond,
                                    f"config_sha256[{rel}]"))
            expected[rel] = None
        else:
            expected[rel] = cfg[rel]

    for rel, attested in expected.items():
        if attested is None:
            continue                       # already reported as a missing field
        p = paths.REPO / rel
        if not p.is_file():
            failures.append(Failure("G52_ENVIRONMENT_NOT_MEASURED", cond, f"absent: {rel}"))
            continue
        actual = sha256_file(p)
        if actual != attested:
            failures.append(Failure("G52_ENVIRONMENT_HASH_MISMATCH", cond,
                                    f"{rel} attested={str(attested)[:12]} actual={actual[:12]}"))

    # --- images: immutable digests for every service image the compose names ---------------
    declared = _require(att, "image_digests", cond, failures)
    if not isinstance(declared, dict):
        if declared is not None:
            failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond,
                                    "image_digests must map each image ref to its digest"))
        return
    try:
        refs = compose_images()
    except (OSError, yaml.YAMLError) as e:
        failures.append(Failure("G52_ENVIRONMENT_NOT_MEASURED", cond,
                                f"{COMPOSE_PATH}: {type(e).__name__}: {e}"))
        return
    missing_refs = [r for r in refs if r not in declared]
    if missing_refs:
        failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond,
                                f"image_digests omits {','.join(missing_refs)}"))
    for ref, digest in declared.items():
        # "태그 문자열만 기록하면 무효다" — a tag is a moving name, not an identity.
        if not isinstance(digest, str) or "sha256:" not in digest:
            failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond,
                                    f"{ref} digest is not immutable: {digest!r}"))

    probe = image_digests
    errors: dict[str, str] = {}
    if probe is None:
        try:
            probe, errors = live_image_digests(refs)
        except (OSError, subprocess.SubprocessError) as e:
            failures.append(Failure("G52_ENVIRONMENT_NOT_MEASURED", cond,
                                    f"{type(e).__name__}: {e}"))
            return
    for ref in refs:
        attested = declared.get(ref)
        live = probe.get(ref)
        if live is None:
            failures.append(Failure("G52_ENVIRONMENT_NOT_MEASURED", cond,
                                    f"{ref}: {errors.get(ref, 'not reported by the daemon')}"))
        elif attested is not None and live != attested:
            failures.append(Failure("G52_ENVIRONMENT_HASH_MISMATCH", cond,
                                    f"{ref} attested={str(attested)[:19]} live={live[:19]}"))


def _check_side(side, cond: str, label: str, fail_code: str, expect_md_only: bool,
                failures: list, *, structure: bool, evidence: bool) -> dict:
    """One G5-2 run an attestation carries: the subject, or one leave-one-out MD control.

    The controls are not ceremony — the verifier declared a real mission drone an impostor three
    times, and each time the judgement was wrong, not the drone.

    Split across the two phases: whether the manifest *claims* a pass is a question about the
    manifest (request), while whether the evidence file it names still hashes to what it says is
    a question about the tree as it stands (environment).
    """
    if not isinstance(side, dict):
        failures.append(Failure("G52_ATTESTATION_MISSING", cond, f"{label} absent"))
        return {}
    if structure:
        if side.get("verdict") is not True:
            failures.append(Failure(fail_code, cond, f"{label}.verdict={side.get('verdict')!r}"))
        repeats = side.get("repeats")
        if not isinstance(repeats, int) or repeats < MIN_REPEATS:
            failures.append(Failure("G52_REPEATS_BELOW_40", cond,
                                    f"{label}.repeats={repeats!r}"))
        if side.get("md_only") is not expect_md_only:
            failures.append(Failure("G52_ATTESTATION_CONDITION_MISMATCH", cond,
                                    f"{label}.md_only={side.get('md_only')!r}"))
    ev_path, ev_sha = side.get("evidence"), side.get("evidence_sha256")
    if not ev_path or not ev_sha:
        # Reported in BOTH phases. Skipping it in the environment phase made that phase a
        # verifier that returns PASS having observed nothing — the exact shape R4-2 forbids.
        failures.append(Failure(
            "G52_ATTESTATION_FIELD_MISSING" if structure else "G52_ENVIRONMENT_NOT_MEASURED",
            cond, f"{label}.evidence/evidence_sha256"))
        return side
    if evidence:
        p = paths.REPO / ev_path
        if not p.is_file():
            failures.append(Failure("G52_EVIDENCE_HASH_MISMATCH", cond, f"absent: {ev_path}"))
        elif sha256_file(p) != ev_sha:
            failures.append(Failure("G52_EVIDENCE_HASH_MISMATCH", cond, ev_path))
    return side


def load_attestation(condition: str, attestation_dir: pathlib.Path) -> tuple[dict, str]:
    """Read the fixed per-condition manifest. Never a glob, never a newest-file heuristic."""
    path = attestation_dir / ATTESTATION_NAME.format(condition=condition)
    if not path.is_file():
        return {}, "G52_ATTESTATION_MISSING"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return {}, f"G52_ATTESTATION_UNREADABLE:{type(e).__name__}"
    if not isinstance(data, dict):
        return {}, "G52_ATTESTATION_UNREADABLE:not_an_object"
    return data, ""


PHASES = ("request", "environment", "both")


def validate(run_type: str, seconds, condition_list: list[str], *,
             phase: str = "both",
             git_head: str | None = None,
             attestation_dir: pathlib.Path | None = None,
             image_digests: dict | None = None) -> dict:
    """S-01 §1 / S-01A: the single validator both entry points call, in two phases.

    REQUEST runs before anything is built or started: is this request allowed at all, and does a
    manifest exist that claims a pass? ENVIRONMENT runs after `build` and before `swarm-up`,
    because `build` regenerates the compose file the attestation is bound to — hashing it before
    that step and calling the result verified would attest to an artifact the run never uses.

    Every check in the selected phase runs; failures are collected rather than short-circuited,
    so one command tells the operator everything that must be fixed instead of one per attempt.
    """
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {PHASES}, got {phase!r}")
    do_request = phase in ("request", "both")
    do_env = phase in ("environment", "both")

    if run_type != "experiment":
        return {"valid": True, "run_type": run_type, "failures": [], "phase": phase,
                "seconds": seconds, "conditions": list(condition_list),
                "attestations": {}, "git_head": None}

    failures: list[dict] = []
    try:
        seconds_f = float(seconds)
    except (TypeError, ValueError):
        seconds_f = float("nan")
    if do_request and seconds_f != EXPERIMENT_SECONDS:
        failures.append(Failure("EXPERIMENT_SECONDS_MUST_EQUAL_600", "", f"seconds={seconds!r}"))

    head = git_head
    if head is None and do_env:
        try:
            head = current_head()
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            failures.append(Failure("G52_HEAD_UNAVAILABLE", "", f"{type(e).__name__}: {e}"))
            head = None

    adir = attestation_dir or paths.ATTESTATIONS
    attested: dict[str, dict] = {}
    for cond in condition_list:
        if cond not in conditions.CONDITIONS:
            failures.append(Failure("UNKNOWN_CONDITION", cond, ""))
            continue
        if cond in UNATTESTED_CONDITIONS:
            continue
        att, err = load_attestation(cond, adir)
        if err:
            failures.append(Failure(err.split(":")[0], cond, err))
            continue
        if att.get("schema_version") != SCHEMA_VERSION:
            failures.append(Failure("G52_ATTESTATION_SCHEMA_UNSUPPORTED", cond,
                                    f"schema_version={att.get('schema_version')!r}"))
            continue
        if att.get("condition") != cond:
            failures.append(Failure("G52_ATTESTATION_CONDITION_MISMATCH", cond,
                                    f"attested={att.get('condition')!r}"))
        if "git_head" not in att:
            failures.append(Failure("G52_ATTESTATION_FIELD_MISSING", cond, "git_head"))
        elif do_env and head is not None and att["git_head"] != head:
            failures.append(Failure("G52_ATTESTATION_HEAD_MISMATCH", cond,
                                    f"attested={str(att['git_head'])[:12]} head={head[:12]}"))
        if do_env:
            _check_environment(att, cond, image_digests, failures)

        subject = _check_side(att.get("subject"), cond, "subject", "G52_SUBJECT_FAILED",
                              False, failures, structure=do_request, evidence=do_env)
        controls = att.get("md_controls")
        if not isinstance(controls, dict):
            failures.append(Failure("G52_ATTESTATION_MISSING", cond, "md_controls absent"))
            controls = {}
        for node in MD_CONTROLS:
            _check_side(controls.get(node), cond, f"md_controls.{node}", "G52_CONTROL_FAILED",
                        True, failures, structure=do_request, evidence=do_env)

        attested[cond] = {
            "subject": {"evidence": subject.get("evidence"),
                        "evidence_sha256": subject.get("evidence_sha256"),
                        "repeats": subject.get("repeats")},
            "md_controls": {n: {"evidence": (controls.get(n) or {}).get("evidence"),
                                "evidence_sha256": (controls.get(n) or {}).get("evidence_sha256"),
                                "repeats": (controls.get(n) or {}).get("repeats")}
                            for n in MD_CONTROLS},
        }

    return {"valid": not failures, "run_type": run_type, "seconds": seconds_f, "phase": phase,
            "conditions": list(condition_list), "git_head": head,
            "attestations": attested, "failures": failures}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=list(PHASES),
                    help="request = before any state change; environment = after build, "
                         "before swarm-up; both = the single-call compatibility mode")
    ap.add_argument("--run-type", required=True, choices=list(event_ledger.RUN_TYPES))
    ap.add_argument("--seconds", required=True)
    ap.add_argument("--conditions", nargs="+", required=True)
    ap.add_argument("--attestation-dir", default="",
                    help="fixture manifests; defaults to data/evidence/evaluator/attestations")
    ap.add_argument("--image-digests-json", default="",
                    help="offline {ref: digest} map; without it the daemon is probed")
    a = ap.parse_args()

    digests = None
    if a.image_digests_json:
        digests = json.loads(pathlib.Path(a.image_digests_json).read_text(encoding="utf-8"))
    adir = pathlib.Path(a.attestation_dir) if a.attestation_dir else None
    r = validate(a.run_type, a.seconds, a.conditions, phase=a.phase,
                 attestation_dir=adir, image_digests=digests)

    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"VERIFY target=experiment-preflight ts={ts}")
    print(f"phase={a.phase} run_type={a.run_type} seconds={a.seconds} "
          f"conditions={' '.join(a.conditions)}")
    print(f"git_head={r['git_head']}")
    print(f"attestation_dir={paths.rel(adir or paths.ATTESTATIONS)}")
    for f in r["failures"]:
        print(f"  FAILURE {f['code']}"
              f"{' condition=' + f['condition'] if f['condition'] else ''}"
              f"{'  ' + f['detail'] if f['detail'] else ''}")
    print(f"failures={len(r['failures'])} "
          f"codes={sorted({f['code'] for f in r['failures']}) or 'none'}")
    # EVIDENCE names what THIS phase actually observed. The request phase reads the manifest and
    # nothing else; listing hashes it never computed would be a claim, not an observation (R3).
    observed = [paths.rel(adir or paths.ATTESTATIONS)]
    if a.phase in ("environment", "both"):
        observed += ["git rev-parse HEAD",
                     f"sha256({COMPOSE_PATH}, {len(CONFIG_PATHS)} config files, "
                     f"{ALIAS_SOURCE_PATH}, referenced evidence)",
                     "docker image inspect" if digests is None else "supplied image digests"]
    print(f"EVIDENCE={' + '.join(observed)}")
    print("PREFLIGHT=PASS" if r["valid"] else "PREFLIGHT=FAIL")
    print("RESULT=PASS" if r["valid"] else "RESULT=FAIL")
    return 0 if r["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())

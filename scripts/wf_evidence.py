#!/usr/bin/env python3
"""Append-only evidence for the FANET units. `logs/wf/<run_id>/<stage>/<attempt_id>/`

WHY THIS EXISTS
Two of the six G artifacts were destroyed by the H-6 regression, because re-running `g2` and
`g456` wrote to the same paths their first run had used. Nothing warned; the files simply
held later numbers afterwards. The originals are gone and are NOT recoverable — this module
prevents the next occurrence, it does not undo that one.

THE RULE IS REFUSAL, NOT VERSIONING
A write to a path that already exists raises. It does not rename, rotate, or add a suffix:
those all keep the run going, and a run that quietly kept going is how the first loss happened.
Each attempt gets its own directory, so a re-run is a new attempt rather than an overwrite, and
"which run produced this number" is answerable from the path alone.

ATOMIC. Content is written to a temporary file in the same directory and then `os.replace`d
onto the final name, so a reader never sees a half-written artifact and a crash mid-write
leaves the previous state rather than a truncated file.

MANIFEST. Every attempt directory gets `MANIFEST.sha256` listing each file's digest and size,
written last. A file present without a manifest entry, or with a different digest, means the
directory was touched outside this module.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
ROOT = REPO / "logs/wf"
MANIFEST = "MANIFEST.sha256"


class EvidenceExists(RuntimeError):
    """A path that already holds evidence was written to a second time."""


def attempt_id(now: datetime.datetime | None = None) -> str:
    return (now or datetime.datetime.now()).strftime("%Y%m%dT%H%M%S")


def stage_dir(run_id: str, stage: str, attempt: str, create: bool = True) -> pathlib.Path:
    d = ROOT / run_id / stage / attempt
    if create:
        if d.exists() and any(d.iterdir()):
            raise EvidenceExists(f"{d} already holds evidence; a new attempt id is required")
        d.mkdir(parents=True, exist_ok=True)
    return d


def write(d: pathlib.Path, name: str, data: bytes | str) -> pathlib.Path:
    """Atomically create `name` under `d`. Refuses to replace an existing file."""
    p = d / name
    if p.exists():
        raise EvidenceExists(f"{p} exists; evidence is append-only")
    payload = data.encode("utf-8") if isinstance(data, str) else data
    tmp = d / f".{name}.tmp"
    with open(tmp, "wb") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, p)
    return p


def write_json(d: pathlib.Path, name: str, obj) -> pathlib.Path:
    return write(d, name, json.dumps(obj, indent=2, default=str))


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def seal(d: pathlib.Path) -> pathlib.Path:
    """Write the manifest last. After this the directory is complete and checkable."""
    entries = []
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.name != MANIFEST and not p.name.startswith("."):
            entries.append({"file": str(p.relative_to(d)), "bytes": p.stat().st_size,
                            "sha256": sha256_file(p)})
    body = "".join(f"{e['sha256']}  {e['bytes']:>12}  {e['file']}\n" for e in entries)
    return write(d, MANIFEST, body)


def verify(d: pathlib.Path) -> dict:
    """Re-hash everything and compare with the manifest. Missing/extra/changed all reported."""
    man = d / MANIFEST
    if not man.exists():
        return {"dir": str(d), "sealed": False, "error": "no manifest"}
    listed = {}
    for line in man.read_text().splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3:
            listed[parts[2]] = parts[0]
    present = {str(p.relative_to(d)): sha256_file(p) for p in sorted(d.rglob("*"))
               if p.is_file() and p.name != MANIFEST and not p.name.startswith(".")}
    changed = sorted(k for k in listed.keys() & present.keys() if listed[k] != present[k])
    return {"dir": str(d), "sealed": True, "files": len(listed),
            "missing": sorted(listed.keys() - present.keys()),
            "extra": sorted(present.keys() - listed.keys()),
            "changed": changed,
            "intact": not changed and not (listed.keys() ^ present.keys())}

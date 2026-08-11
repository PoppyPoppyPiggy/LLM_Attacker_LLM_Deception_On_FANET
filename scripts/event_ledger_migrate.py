#!/usr/bin/env python3
"""Fold the legacy event ledgers into the canonical one. `make ledger-migrate`  (S-01 §4)

WHY A TOOL AND NOT A `cat`
Two ledgers existed at once — `logs/evaluator/events.jsonl` (3,214 rows) and
`results/evaluator/events.jsonl` (706 rows) — and each was the whole timeline as far as its
reader was concerned. Concatenating them would make a third thing that is neither: duplicate
`event_id`s become two events, and one `episode_id` written twice from different runs becomes
an episode that contradicts itself. This merges by identity, refuses on disagreement, and
writes a manifest saying exactly what it did.

DRY RUN IS THE DEFAULT
Nothing is written without `--apply`. The destination is replaced atomically, only after the
candidate has been written, fsynced, re-read and re-validated; a half-written ledger is a
corrupted evidence trail, and there is no second copy to fall back to.

SOURCES ARE NEVER DELETED
E-10 and the WSL2 pcap loss say the same thing: the only copy of unreproducible evidence must
not be removed by a tool that thinks it has already read it. Retention is a decision for a
person, taken afterwards.
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone import paths                                          # noqa: E402

GIT_TIMEOUT_S = 30              # HARDCODED: local `git rev-parse`, no network involved


def canonical_json(obj) -> str:
    """One spelling per event, so "same content" is a decidable question and not a diff."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes()) if p.is_file() else ""


def read_rows(p: pathlib.Path) -> list[dict]:
    """Every non-empty line, or an exception. A ledger with one unparseable line is not a
    ledger with one fewer event — it is a file we do not understand, and merging from it would
    silently drop whatever that line said."""
    if not p.is_file():
        return []
    rows = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{p}:{n}: invalid JSON: {e}") from e
        if not isinstance(obj, dict) or "event_id" not in obj:
            raise ValueError(f"{p}:{n}: row is not an event object with an event_id")
        rows.append(obj)
    return rows


def episode_index(rows: list[dict]) -> dict[str, dict]:
    idx: dict[str, dict] = {}
    for r in rows:
        ep = idx.setdefault(r.get("episode_id"), {"event_ids": set(), "meta": set()})
        ep["event_ids"].add(r.get("event_id"))
        ep["meta"].add((r.get("run_type"), r.get("condition")))
    return idx


def merge(dest_rows: list[dict], sources: list[tuple[pathlib.Path, list[dict]]]) -> dict:
    """Identity-keyed merge. Returns the candidate rows plus what had to be refused.

    Conflicts are decided in a first pass over every origin, BEFORE a single row is appended.
    Detecting them while appending made the outcome depend on `--source` order and could leave
    half of a contradicted episode in the destination while the report said it was refused.
    """
    merged = list(dest_rows)
    by_id = {r["event_id"]: canonical_json(r) for r in merged}

    # --- pass 1: which episodes do the origins disagree about? ----------------------------
    origins: list[tuple[str, dict]] = [("<destination>", episode_index(merged))]
    origins += [(paths.rel(p), episode_index(rows)) for p, rows in sources]

    seen: dict[str, tuple[str, dict]] = {}
    blocked: dict[str, dict] = {}
    for origin, idx in origins:
        for ep, info in idx.items():
            first = seen.get(ep)
            if first is None:
                seen[ep] = (origin, info)
                continue
            first_origin, first_info = first
            if first_info["event_ids"] != info["event_ids"]:
                reason = "EPISODE_EVENT_SET_DIFFERS"
            elif first_info["meta"] != info["meta"]:
                reason = "EPISODE_METADATA_DIFFERS"
            else:
                continue                      # same episode, same events: a plain duplicate
            blocked.setdefault(ep, {
                "episode_id": ep, "source": origin, "first_seen_in": first_origin,
                "reason": reason,
                "destination_events": len(first_info["event_ids"]),
                "source_events": len(info["event_ids"])})

    # --- pass 2: append, deduplicate, and refuse ------------------------------------------
    dedup = 0
    fatal: list[dict] = []
    for path, rows in sources:
        for r in rows:
            eid, norm = r["event_id"], canonical_json(r)
            # Checked before the block test: one id standing for two different events is fatal
            # wherever it appears, and a contradicted episode must not hide it.
            if eid in by_id and by_id[eid] != norm:
                fatal.append({"event_id": eid, "source": paths.rel(path)})
                continue
            if r.get("episode_id") in blocked:
                continue                      # E-10: never auto-merge a contradicting episode
            if eid not in by_id:
                merged.append(r)
                by_id[eid] = norm
            else:
                dedup += 1

    return {"rows": merged, "dedup": dedup,
            "conflicts": list(blocked.values()), "fatal": fatal}


def write_atomic(dest: pathlib.Path, rows: list[dict]) -> str:
    """Candidate -> fsync -> re-read -> validate rows AND hash -> atomic replace. In that order.

    The hash comparison is the point of the re-read: row count and parseability would both
    survive a truncated final write that happened to land on a newline, and the destination is
    the only copy of the merged timeline.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".candidate")
    payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    expected = sha256_bytes(payload.encode("utf-8"))
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        back = read_rows(tmp)
        if len(back) != len(rows):
            raise RuntimeError(f"candidate re-read gave {len(back)} rows, expected {len(rows)}")
        digest = sha256_file(tmp)
        if digest != expected:
            raise RuntimeError(f"candidate hash {digest[:16]} != expected {expected[:16]}")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, dest)
    return digest


def _verify_block(ts, target_note: str, evidence: str, ok: bool) -> None:
    """R3: no RESULT line without a VERIFY header and an EVIDENCE line above it."""
    print(f"VERIFY target=ledger-migrate ts={ts.isoformat(timespec='seconds')}")
    print(target_note)
    print(f"EVIDENCE={evidence}")
    print("RESULT=PASS" if ok else "RESULT=FAIL")


def main() -> int:
    rc, lock = 2, None
    try:
        rc, lock = _run()
    finally:
        if lock is not None:
            lock.close()          # releases the flock; not left to interpreter shutdown
    return rc


def _run() -> tuple[int, object | None]:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", action="append", default=[],
                    help="legacy ledger; repeatable. Defaults to the two declared in paths.")
    ap.add_argument("--dest", default=str(paths.EVENTS_PATH))
    ap.add_argument("--apply", action="store_true", help="without this nothing is written")
    ap.add_argument("--dry-run", action="store_true",
                    help="explicit no-op: dry run is already the default, and saying so in the "
                         "command is how the reader of a log knows which one was run")
    a = ap.parse_args()
    ts0 = datetime.datetime.now().astimezone()
    if a.dry_run and a.apply:
        _verify_block(ts0, "FAILED: --dry-run and --apply contradict each other",
                      "the invocation above", False)
        return 2, None

    dest = pathlib.Path(a.dest)
    src_paths = [pathlib.Path(s) for s in a.source] or list(paths.LEGACY_EVENTS_PATHS)
    ts = datetime.datetime.now().astimezone()
    stamp = ts.strftime("%Y%m%dT%H%M%S")

    # The lock guards the write, so a dry run does not take it — and therefore leaves nothing
    # behind at all, not even a lock file in a tracked directory. A dry run that has to create
    # a file to tell you it created no files is not a dry run.
    lock = None
    if a.apply:
        lock_path = dest.parent / (dest.name + ".migration.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock = lock_path.open("w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            _verify_block(ts, f"FAILED: another migration holds {paths.rel(lock_path)}",
                          paths.rel(lock_path), False)
            return 1, lock

    try:
        dest_rows = read_rows(dest)
        sources = [(p, read_rows(p)) for p in src_paths]
        result = merge(dest_rows, sources)
    except ValueError as e:
        # A ledger with one line we cannot parse is not a ledger with one fewer event.
        _verify_block(ts, f"FAILED: {e}", "the file and line named above", False)
        return 1, lock

    src_report = [{"path": paths.rel(p), "sha256": sha256_file(p), "rows": len(rows)}
                  for p, rows in sources]
    dest_before = sha256_file(dest)

    print(f"VERIFY target=ledger-migrate ts={ts.isoformat(timespec='seconds')}")
    for s in src_report:
        print(f"  source {s['path']} rows={s['rows']} sha256={s['sha256'][:16]}")
    print(f"  destination {paths.rel(dest)} rows_before={len(dest_rows)} "
          f"sha256_before={dest_before[:16] or 'absent'}")
    print(f"  merged_rows={len(result['rows'])} dedup={result['dedup']} "
          f"episode_conflicts={len(result['conflicts'])} event_id_conflicts={len(result['fatal'])}")
    for c in result["conflicts"]:
        print(f"  CONFLICT {c['reason']} episode={c['episode_id']} source={c['source']} "
              f"dest_events={c['destination_events']} src_events={c['source_events']}")
    for f in result["fatal"]:
        print(f"  FATAL same event_id different payload: {f['event_id']} in {f['source']}")

    if result["fatal"]:
        print(f"destination_unchanged=True sha256={dest_before[:16] or 'absent'}")
        print("EVIDENCE=the event_id lines listed above")
        print("RESULT=FAIL")
        return 1, lock

    if not a.apply:
        print(f"applied=False (dry-run; pass --apply to write) "
              f"projected_rows={len(result['rows'])}")
        print(f"EVIDENCE={paths.rel(dest)} unchanged, sha256={dest_before[:16] or 'absent'}")
        print("RESULT=PASS")
        return 0, lock

    dest_after = write_atomic(dest, result["rows"])
    manifest_dir = dest.parent / "migrations"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest = manifest_dir / f"migration-{stamp}.json"
    head = subprocess.run(["git", "-C", str(paths.REPO), "rev-parse", "HEAD"],
                          capture_output=True, text=True, timeout=GIT_TIMEOUT_S)
    manifest.write_text(json.dumps({
        "timestamp": ts.isoformat(timespec="seconds"),
        "git_head": head.stdout.strip() if head.returncode == 0 else None,
        "sources": src_report,
        "destination": {"path": paths.rel(dest), "sha256_before": dest_before,
                        "sha256_after": dest_after, "rows_before": len(dest_rows),
                        "rows_after": len(result["rows"])},
        "dedup_count": result["dedup"],
        "conflict_count": len(result["conflicts"]),
        "conflicts": result["conflicts"],
        "sources_deleted": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"applied=True rows_after={len(result['rows'])} sha256_after={dest_after[:16]}")
    print(f"sources_deleted=False manifest={paths.rel(manifest)}")
    print(f"EVIDENCE={paths.rel(manifest)}")
    print("RESULT=PASS")
    return 0, lock


if __name__ == "__main__":
    sys.exit(main())

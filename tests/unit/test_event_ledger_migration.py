"""S-01 §4: the ledger migration, tested by the ways it could destroy evidence.

Merging two append-only files is the one operation in this repository that can lose data no
re-run can recreate. Every test here is a refusal: a duplicate that must not become two events,
a disagreement that must not be silently resolved, a destination that must not be touched when
anything went wrong, and a source that must never be deleted.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import event_ledger_migrate as M                                     # noqa: E402

PYV = ROOT / ".venv" / "bin" / "python"


def ev(event_id, episode="EP-1", run_type="smoke", condition="C0", payload=None):
    return {"event_id": event_id, "episode_id": episode, "run_type": run_type,
            "condition": condition, "event_type": "observation", "payload": payload or {}}


def write(p: pathlib.Path, rows) -> pathlib.Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return p


def run_cli(tmp, sources, dest, apply=False):
    args = [str(PYV), str(ROOT / "scripts/event_ledger_migrate.py"), "--dest", str(dest)]
    for s in sources:
        args += ["--source", str(s)]
    if apply:
        args.append("--apply")
    return subprocess.run(args, capture_output=True, text=True, cwd=ROOT, timeout=180)


# ------------------------------------------------------------------ merge semantics

def test_identical_event_ids_are_deduplicated_not_doubled():
    """A half-migrated destination re-run against the full legacy file: the episode already
    there is recognised event by event, and only the episode that is new gets appended."""
    a = [ev("ev-1", "EP-1"), ev("ev-2", "EP-1")]
    b = [ev("ev-1", "EP-1"), ev("ev-2", "EP-1"), ev("ev-3", "EP-2")]
    r = M.merge(a, [(pathlib.Path("legacy.jsonl"), b)])
    assert [x["event_id"] for x in r["rows"]] == ["ev-1", "ev-2", "ev-3"]
    assert r["dedup"] == 2 and r["fatal"] == [] and r["conflicts"] == []


def test_rerunning_the_same_migration_is_idempotent():
    a = [ev("ev-1", "EP-1"), ev("ev-2", "EP-2")]
    r = M.merge(a, [(pathlib.Path("legacy.jsonl"), list(a))])
    assert [x["event_id"] for x in r["rows"]] == ["ev-1", "ev-2"]
    assert r["dedup"] == 2 and r["conflicts"] == []


def test_same_event_id_with_different_payload_is_fatal():
    """수용기준 15. Two different events cannot share an id; deciding which one is right is
    not a merge tool's decision to make."""
    a = [ev("ev-1", payload={"v": 1})]
    b = [ev("ev-1", payload={"v": 2})]
    r = M.merge(a, [(pathlib.Path("legacy.jsonl"), b)])
    assert r["fatal"] and r["fatal"][0]["event_id"] == "ev-1"


def test_key_order_is_not_a_difference():
    """byte-normalized comparison: the same event written with keys in another order is the
    same event, and treating it as a conflict would block a legitimate migration."""
    a = [{"event_id": "ev-1", "episode_id": "EP", "payload": {"x": 1}}]
    b = [{"payload": {"x": 1}, "episode_id": "EP", "event_id": "ev-1"}]
    r = M.merge(a, [(pathlib.Path("legacy.jsonl"), b)])
    assert r["dedup"] == 1 and r["fatal"] == [] and len(r["rows"]) == 1


def test_one_episode_id_with_different_event_sets_is_not_auto_merged():
    """E-10. Same episode written twice from different runs is a contradiction, not a union."""
    a = [ev("ev-1", episode="EP-x"), ev("ev-2", episode="EP-x")]
    b = [ev("ev-9", episode="EP-x")]
    r = M.merge(a, [(pathlib.Path("legacy.jsonl"), b)])
    assert [x["event_id"] for x in r["rows"]] == ["ev-1", "ev-2"]
    assert len(r["conflicts"]) == 1
    assert r["conflicts"][0]["reason"] == "EPISODE_EVENT_SET_DIFFERS"


def test_an_unparseable_line_fails_the_whole_migration(tmp_path):
    p = tmp_path / "broken.jsonl"
    p.write_text('{"event_id": "ev-1"}\nnot json\n', encoding="utf-8")
    with pytest.raises(ValueError):
        M.read_rows(p)


def test_a_row_without_an_event_id_is_refused(tmp_path):
    p = tmp_path / "noid.jsonl"
    p.write_text('{"episode_id": "EP"}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        M.read_rows(p)


# ------------------------------------------------------------------ the CLI contract

@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_dry_run_changes_nothing(tmp_path):
    """수용기준 14."""
    src = write(tmp_path / "legacy.jsonl", [ev("ev-1", "EP-1"), ev("ev-2", "EP-2")])
    dest = write(tmp_path / "canonical.jsonl", [ev("ev-1", "EP-1")])
    before = dest.read_bytes(), src.read_bytes()

    r = run_cli(tmp_path, [src], dest)
    assert r.returncode == 0, r.stdout
    assert "applied=False" in r.stdout and "RESULT=PASS" in r.stdout
    assert "dedup=1" in r.stdout
    assert (dest.read_bytes(), src.read_bytes()) == before


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_conflicting_event_id_leaves_both_files_byte_identical(tmp_path):
    """수용기준 15."""
    src = write(tmp_path / "legacy.jsonl", [ev("ev-1", payload={"v": 2})])
    dest = write(tmp_path / "canonical.jsonl", [ev("ev-1", payload={"v": 1})])
    before = dest.read_bytes(), src.read_bytes()

    r = run_cli(tmp_path, [src], dest, apply=True)
    assert r.returncode != 0
    assert "FATAL same event_id" in r.stdout and "RESULT=FAIL" in r.stdout
    assert (dest.read_bytes(), src.read_bytes()) == before


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_apply_merges_atomically_and_keeps_the_source(tmp_path):
    """수용기준 16."""
    src = write(tmp_path / "legacy.jsonl", [ev("ev-2", "EP-2"), ev("ev-3", "EP-3")])
    dest = write(tmp_path / "canonical.jsonl", [ev("ev-1", "EP-1"), ev("ev-2", "EP-2")])
    src_before = src.read_bytes()

    r = run_cli(tmp_path, [src], dest, apply=True)
    assert r.returncode == 0, r.stdout
    assert "applied=True" in r.stdout and "sources_deleted=False" in r.stdout

    rows = M.read_rows(dest)
    assert [x["event_id"] for x in rows] == ["ev-1", "ev-2", "ev-3"]
    assert src.read_bytes() == src_before
    assert not list(dest.parent.glob("*.candidate")), "temporary candidate left behind"

    manifests = list((dest.parent / "migrations").glob("migration-*.json"))
    assert len(manifests) == 1
    m = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert m["dedup_count"] == 1 and m["sources_deleted"] is False
    assert m["destination"]["rows_before"] == 2 and m["destination"]["rows_after"] == 3
    assert m["sources"][0]["rows"] == 2 and len(m["sources"][0]["sha256"]) == 64


@pytest.mark.skipif(not PYV.exists(), reason="probe venv absent")
def test_missing_source_is_not_an_error_but_contributes_nothing(tmp_path):
    dest = write(tmp_path / "canonical.jsonl", [ev("ev-1")])
    r = run_cli(tmp_path, [tmp_path / "absent.jsonl"], dest, apply=True)
    assert r.returncode == 0, r.stdout
    assert [x["event_id"] for x in M.read_rows(dest)] == ["ev-1"]

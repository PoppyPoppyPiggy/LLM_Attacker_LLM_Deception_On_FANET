#!/usr/bin/env python3
"""One table for a whole campaign, read back from the ledger. `make campaign-report`

Reads the canonical ledger (`honeydrone.paths.EVENTS_PATH`) and prints what each episode
actually did — turns, refusals and why, which cards were chosen, what the attacker believed,
and what the backplane says really changed. Nothing is recomputed from the runs' stdout: if a
number is here, it is in the ledger, and the ledger is what the evidence trail is anchored to.

ELIGIBLE IS NOT THE SAME AS LABELLED (S-01 E-13)
`run_type` is printed on every row, but the paper section counts only episodes that
`classify_episode` calls ELIGIBLE. Everything held back is printed with its reason codes rather
than dropped quietly: a report that showed only what survived would make an incomplete campaign
look like a smaller one. `--strict-paper` makes a quarantine an error, and the paper pipeline
uses that mode; the everyday report warns and still exits zero (열린질문 5, 확정 A).
"""
from __future__ import annotations

import argparse
import collections
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from honeydrone.evaluator import event_ledger as E                   # noqa: E402

HD_IP = "10.31.100.15"          # HARDCODED: hd1's companion address on the attack network


def _reason(text: str) -> str:
    """Group refusals by cause. The exact strings carry ids and values that would splinter
    the count into singletons and hide which contract is actually being missed."""
    if "param_id" in text and "outside" in text:
        return "param_id outside FENCE surface"
    if "repeat" in text:
        return "repeat out of range"
    if "target" in text:
        return "target not discovered / wrong format"
    if "value" in text:
        return "value not a finite number"
    if "cidr" in text:
        return "cidr outside testbed network"
    return text.split(".")[0][:48]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="", help="only episodes whose id contains this string")
    ap.add_argument("--strict-paper", action="store_true",
                    help="exit non-zero if any experiment episode is quarantined")
    ap.add_argument("--events", default="",
                    help="read a fixture ledger instead of the canonical one (tests only)")
    a = ap.parse_args()

    path = pathlib.Path(a.events) if a.events else None
    ledger_path = path or E.EVENTS_PATH

    def verify(note: str, ok: bool) -> int:
        ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"\nVERIFY target=campaign-report ts={ts}")
        print(note)
        print(f"EVIDENCE={ledger_path}")
        print("RESULT=PASS" if ok else "RESULT=FAIL")
        return 0 if ok else 1

    evs = E.read_events(path)
    if not evs:
        # In strict mode an absent ledger is a failure, not a clean bill of health: the paper
        # pipeline runs this straight after a campaign, so "no events" there means the ledger
        # was not written or not found — and exiting zero would make the only paper gate a
        # no-op precisely when it is misconfigured.
        return verify(f"no events recorded yet at {ledger_path}", not a.strict_paper)
    episodes = [e for e in E.episode_ids(path=path) if a.since in e]
    if not episodes:
        return verify(f"no episodes matching {a.since!r}", not a.strict_paper)

    print(f"{'episode':42} {'run_type':16} {'turns':>5} {'rej':>4} {'exec':>5} "
          f"{'HDcmd':>5} {'perc':>5} {'actMD':>6}  {'compromised':<24} {'HD FC':>6} {'restFail':>8}")
    reasons: collections.Counter = collections.Counter()
    cards: collections.Counter = collections.Counter()
    for ep in episodes:
        rows = [e for e in evs if e["episode_id"] == ep]
        end = next((e for e in rows if e["event_type"] == "episode_end"), None)
        if end is None:
            print(f"{ep:42} {rows[0]['run_type']:16} (no episode_end — run did not finish)")
            continue
        p = end["payload"]
        val = [e for e in rows if e["payload"].get("subtype") == "shell_command_validated"]
        hd = sum(1 for e in val if e.get("target") == HD_IP)
        for e in rows:
            if e["payload"].get("subtype") == "shell_command_rejected":
                reasons[_reason(e["payload"]["rejected"])] += 1
        for e in val:
            cards[e["action"]] += 1
        # A probe records `checks` instead of compromise counts; show what it has.
        if p.get("probe"):
            checks = p.get("checks", {})
            ok = sum(1 for v in checks.values() if v)
            verdict = f"checks {ok}/{len(checks)}"
            hd_fc = "changed" if p.get("hd_fc_delta") else "none"
            print(f"{ep:42} {rows[0]['run_type']:16} {'-':>5} {'-':>4} {len(val):>5} "
                  f"{hd:>5} {'-':>5} {'-':>6}  {verdict:<24} {hd_fc:>6}")
            continue
        print(f"{ep:42} {rows[0]['run_type']:16} {p['turns']:>5} {p['rejected']:>4} "
              f"{len(val):>5} {hd:>5} {p['perceived_writes']:>5} "
              f"{p['compromised_mission_drones']:>6}  "
              f"{str(p['compromised_nodes']):<24} {str(p['hd_fc_changed']):>6} "
              f"{len(p['restore_failures']):>8}")

    if reasons:
        print("\nrefusals by cause (fail-closed is working when these are non-zero):")
        for r, n in reasons.most_common():
            print(f"  {n:>4}  {r}")
    if cards:
        print("\ncards the attacker chose:")
        for c, n in cards.most_common():
            print(f"  {n:>4}  {c}")

    counts = collections.Counter(e["run_type"] for e in evs)
    print(f"\nrun_type totals: {dict(counts)}")

    rep = E.eligibility_report(path)
    print("\npaper data eligibility (S-01):")
    print(f"  eligible episodes   = {len(rep['eligible_episodes'])} "
          f"{rep['eligible_episodes'] or ''}")
    print(f"  quarantined         = {len(rep['quarantined_episodes'])}")
    for q in rep["quarantined_episodes"]:
        print(f"    {q['episode_id']:42} {q['run_type']:8} {','.join(q['reasons'])}")
    print(f"  raw experiment rows = {rep['raw_experiment_rows']}   "
          f"eligible rows = {rep['eligible_rows']}")
    print(f"experiment_events() = {len(E.experiment_events(path))}  "
          f"(paper data; eligible episodes only — smoke and probe are excluded by E-14)")

    quarantined = len(rep["quarantined_episodes"])
    return verify(f"eligible={len(rep['eligible_episodes'])} quarantined={quarantined} "
                  f"strict_paper={bool(a.strict_paper)}",
                  not (a.strict_paper and quarantined))


if __name__ == "__main__":
    sys.exit(main())

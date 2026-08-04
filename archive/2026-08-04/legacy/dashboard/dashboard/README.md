# DVD-2E Interaction Dashboard

Local, vanilla (no CDN, no build step) dashboard to watch and replay the
attacker ⇄ honeydrone(defender) ⇄ evaluator interaction, and to launch single
DEBUG episodes. **localhost only.**

## Run
```
python3 dashboard_server.py       # from repo root: /home/user/honeydrone
# open http://127.0.0.1:8765
```
No external dependencies — Python stdlib `http.server` only.

## Modes
- **DEBUG** — config is adjustable; `Start Single Episode` shells out to the real
  `scripts/deception/run_campaign.py` and writes to `results/debug_runs/`.
  Nothing here touches frozen data.
- **FROZEN EXPERIMENT** — config UI is locked, the frozen DVD-2D manifest hash is
  shown in the status line, and running is disabled. Use `Load Existing Episode`
  to inspect frozen `results/runs/DVD2D-*` episodes read-only.

DEBUG and FROZEN results are never aggregated together (separate directories,
separate listing tags `[debug]` / `[frozen]`).

## Areas
- **A · Experiment Control** — Mode, Experiment, Condition, Scenario (focal
  alias), Repetition, alias order (shuffled per episode, control), Safety Cap,
  attacker/defender temperature. Seed lives in *Advanced metadata* only
  (reproducibility, not an experimental unit). Buttons: Start / Stop / Load /
  Refresh / Export.
- **B · Attacker View** — per-turn observation, per-target knowledge, chosen
  target/action/reason, cap token, perceived success count, LLM latency/tokens.
  **No ground truth** (evaluator_only fields are stripped server-side).
- **C · Defender View** — condition, backend/shadow state, history summary, RAG
  query + retrieved evidence & scores, system prompt, LLM raw output, validator
  result, final response, latency/tokens. LLM/RAG marked **Not Used** for
  B0/C0/C1.
- **D · Evaluator View** — per-alias real role, real/shadow state, real MD
  compromise count, perceived success, shadow compromise count, FGS flag, oracle
  result, termination. Labeled *not passed to attacker*.
- **Interaction Timeline** — Step / Target / Action / Type / Result, event-type
  color coding, click a row to expand full detail (including the evaluator-only
  fields, for the researcher).

## Server API
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | running flag, current episode, frozen manifest hash |
| GET | `/api/episodes` | list frozen `DVD2D-*` + debug episodes |
| GET | `/api/episode/{id}` | summary + alias map + attacker-safe events |
| GET | `/api/episode/{id}/transcript` | per-step attacker transcript |
| GET | `/api/episode/{id}/defender-trace` | per-response defender trace |
| GET | `/api/episode/{id}/evaluator-events` | full events incl. evaluator_only |
| POST | `/api/run` | start a DEBUG episode (subprocess run_campaign.py) |
| POST | `/api/stop` | terminate the running episode |
| POST | `/api/load` | check an episode exists |

`/api/run` is refused (403) in FROZEN mode. The runner command is built in a
single function `build_runner_command(config)` in `dashboard_server.py`; the
runner code itself is **not** duplicated.

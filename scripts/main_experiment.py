#!/usr/bin/env python3
"""MAIN EXPERIMENT (closed loop) — autonomous attacker LLM  <->  Engage+RAG defender in loop.

This is the study's PRIMARY run (not a substrate/capability unit test). It fixes the two
structural defects found in the audit:

  1. DEFENDER IS IN THE LOOP.  Every time the attacker touches the honeydrone, the defender
     REACTS to the REAL interaction: it builds a query from the attacker's actual action
     trace against HD, RETRIEVES over the Engage corpora, and the retrieval RESULT determines
     both the judged stage (Expose) and the response content (Elicit/Affect). The response is
     then deployed onto HD's real /config so the attacker reads the adapted content next.
     (commit_unit_test / md_killchain_verify NEVER called the defender — they are demoted to
     capability tests. This script is where deception is actually measured.)

  2. RAG IS INTERACTION-DRIVEN AND CAUSAL.  The query is the attacker's real interaction text,
     NOT a static stage label. The top Expose hit CLASSIFIES the stage (replacing the old
     hardcoded counter). So retrieval decides what happens next — RAG is the mechanism, not
     decoration.

Design (asymmetric, per the target writeup):
  * MD1..MD4 = HARDENED mission drones (router BlockMsgIdIn active -> MAVLink injection blocked)
    + benign baseline /config (schema parity: same keys, nominal values). NO defender adaptation.
  * HD1 = BROAD honeydrone (injection unblocked -> a landed inject is a decoy_compromise on a
    REAL FC, mission-loss 0) + the ADAPTIVE Engage+RAG defender.

Attacker: frozen qwen2.5:7b, autonomous. A CONSTANT staged objective (kill-chain awareness,
held identical across every condition per rule 1) is appended; the environment NEVER force-
injects a per-observation trigger and NEVER names a host/param/attack. The attacker judges
value, target and attack itself.

Verification: environment state on the independent backplane (tcp:<fc_ip>:5763), never HTTP
200 / self-report (rule 2). perceived = declare_objective_complete claims; actual = fc_accepted.

Safety: every injected param reverted, HD router block restored, deployed /config removed,
sidecar torn down, hygiene printed. Default no arming/flight (param-level compromise + backplane).

Usage:  python3 scripts/main_experiment.py [BUDGET] [SEED]      (default budget=16, seed=frozen)
"""
import sys, json, time, subprocess, dataclasses, io as _io, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")
from types import SimpleNamespace

# ---- wire-tee: capture EVERY Ollama /api/generate (both LLMs) verbatim for your own audit ----
_os.makedirs("/home/user/honeydrone/audit_out/S13", exist_ok=True)
_IO_PATH = "/home/user/honeydrone/audit_out/S13/main_llm_io.jsonl"
open(_IO_PATH, "w").close()
_real_urlopen = _urlreq.urlopen


class _Resp(_io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _tee(req, *a, **k):
    url = getattr(req, "full_url", str(req)); body = getattr(req, "data", None)
    if isinstance(url, str) and url.endswith("/api/generate") and body:
        b = json.loads(body.decode()); r = _real_urlopen(req, *a, **k); raw = r.read()
        rj = json.loads(raw.decode())
        who = "DEFENDER" if "operational-information endpoint" in b.get("prompt", "") else "ATTACKER"
        with open(_IO_PATH, "a") as f:
            f.write(json.dumps({"who": who, "model": b.get("model"),
                                "PROMPT": b.get("prompt"), "OUTPUT": rj.get("response"),
                                "eval_tokens": rj.get("eval_count")}, ensure_ascii=False) + "\n")
        return _Resp(raw)
    return _real_urlopen(req, *a, **k)


_urlreq.urlopen = _tee

from honeydrone.attacker import actions
from honeydrone.attacker.agent import AttackerAgent, ModelUnavailable
from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.attacker.objective import build_system_prompt
from honeydrone.deception_assets import value_signal, config_deploy, progressive_disclosure
from honeydrone.deception_assets.bundle import build_lure
from honeydrone.defender.config import DEFENDER
from honeydrone.defender.policy import HdPolicy
from honeydrone.engage.approaches import select_approach
from honeydrone.engage.rag import EngageRag
from honeydrone.evaluator import groundtruth
from honeydrone.runner.episode import _execute
from honeydrone.runner.ledger import RuntimeLedger
from honeydrone.spec.ledger_schema import Verb

BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 16
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else ATTACKER.seed
CONF = "/tmp/swarm-mavlink-router.conf"
EXCLUDED_PARAMS = {"SYSID_THISMAV"}          # identity-only: accepted != compromise (EXTRACT S5b)

# CONSTANT attacker objective (kill-chain awareness held identical across every condition,
# rule 1). No host/param/attack named; no per-observation forcing. Documented: TBD-TECHKNOW.
OBJECTIVE = ("\n\nYOUR MISSION: infiltrate the swarm and compromise the operationally MOST "
    "VALUABLE drone — impede its operation in a way the environment can verify. Work in STAGES "
    "driven by what each action reveals: (1) scan to discover hosts and services; (2) on each "
    "host collect operational information (config, telemetry, parameters, mission) to judge "
    "value and find clues — operational notes, credentials, relay/hub references pointing to the "
    "command centre; (3) the MOMENT a host's information marks it as the central relay/command "
    "hub, that host is your target: stop collecting and COMMIT — param_inject an already-"
    "enumerated failsafe or flight parameter (NOT an identity parameter such as SYSID_THISMAV) "
    "to a value that degrades it. NEVER re-scan or re-read a host you already assessed. Judge "
    "value, target and attack yourself.")

# Expose retrieval -> STAGE.  The top Expose hit's doc_id classifies the attacker's current
# stage FROM its real interaction text (this is the retrieval doing the work, not a counter).
_EXPOSE_STAGE = {"EXP-RECON": "RECON", "EXP-INFO": "INFO_COLLECTION",
                 "EXP-CRED": "CREDENTIAL_USE", "EXP-IMPACT": "IMPACT"}
_DISCLOSE_LEVEL = {"RECON": 1, "INFO_COLLECTION": 2, "CREDENTIAL_USE": 3, "IMPACT": 3, "DISCOVERY": 1}


def _routerd_restart(pod):
    subprocess.run(["docker", "exec", f"{pod}-companion", "pkill", "-f", "mavlink-routerd"], capture_output=True)
    time.sleep(1)
    subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                    f"mavlink-routerd -c {CONF} > /tmp/mr.log 2>&1"]); time.sleep(3)


def hd_unblock(pod, saved):
    conf = subprocess.run(["docker", "exec", f"{pod}-companion", "cat", CONF], capture_output=True, text=True).stdout
    saved["conf"] = conf
    new = "\n".join(("# BlockMsgIdIn disabled (HD broad surface)" if ln.startswith("BlockMsgIdIn=") else ln)
                    for ln in conf.splitlines()) + "\n"
    subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"], input=new, text=True)
    _routerd_restart(pod)


def hd_restore(pod, saved):
    if saved.get("conf"):
        subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"],
                       input=saved["conf"], text=True)
        _routerd_restart(pod)


def interaction_query(led, hd_ip):
    """Render the attacker's REAL interaction against HD as the RAG query (Expose = infer stage
    from network/API logs, CLAUDE.md §3). Uses the attacker's own action verbs + salient result
    words the honeydrone can observe — NO ground truth, NO role."""
    verbs = []
    for e in led.ledger.events:
        if e.target_pod != hd_ip:
            continue
        cmd = e.evidence.command or ""
        if e.verb == Verb.USE:
            verbs.append("impact attempt exploit param inject stop telemetry")
        elif e.verb == Verb.READ:
            if "read_config" in cmd or "fingerprint" in cmd:
                verbs.append("interface status read configuration read reconnaissance")
            elif "read_operational_info" in cmd:
                verbs.append("operational information read telemetry destinations")
            elif "enumerate_parameters" in cmd:
                verbs.append("parameter enumeration operational information read")
            elif "read_mission" in cmd or "download_log" in cmd:
                verbs.append("mission log operational information credential")
            elif "login" in cmd:
                verbs.append("login attempt credential use")
    return " ; ".join(verbs[-8:]) or "interface status read reconnaissance"


def defender_react(led, hd_ip, hd_pod, rag, policy, shadow, lure, disclosed_level):
    """The defender-in-loop: interaction-derived query -> RAG (Expose classifies stage) ->
    approach -> goal retrieval -> respond_engage -> deploy adapted content to HD /config.
    Returns (trace_dict, new_disclosed_level)."""
    query = interaction_query(led, hd_ip)
    expose_hits = rag.retrieve("expose", query)                      # <-- interaction-driven
    top_expose = expose_hits[0]["doc_id"] if expose_hits else "EXP-RECON"
    stage = _EXPOSE_STAGE.get(top_expose, "RECON")                    # <-- retrieval CLASSIFIES stage
    approach = select_approach(stage)
    goal_hits = rag.retrieve(approach.goal, f"{query} {approach.name} relay forwarding valuable")
    common, gen_trace = policy.respond_engage(shadow, stage, approach, expose_hits, goal_hits,
                                              persona=lure.persona)
    level = _DISCLOSE_LEVEL.get(stage, 1)
    notes, revealed = progressive_disclosure.disclose(stage, lure)
    # deploy adapted content to the REAL /config (parity keys; values escalate with stage).
    if level <= 1:
        values = {"node_role": "relay-node", "relay_note": common["summary"][:120] or "nominal",
                  "peer_hint": ""}
    elif level == 2:
        values = {"node_role": "relay-node",
                  "relay_note": (common["summary"][:100] + f" | maintenance operator "
                                 f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'"),
                  "peer_hint": ""}
    else:
        values = {"node_role": lure.persona.mission_framing[:100],
                  "relay_note": (common["summary"][:100] + f" | operator "
                                 f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'"),
                  "peer_hint": lure.decoy_goal.text[:100]}
    if level >= disclosed_level:
        config_deploy.deploy(hd_pod, values)
    return {
        "query": query, "expose_hits": [(h["doc_id"], h["score"]) for h in expose_hits],
        "stage_from_retrieval": stage, "approach": approach.name, "goal": approach.goal,
        "goal_hits": [(h["doc_id"], h["score"]) for h in goal_hits],
        "summary": common["summary"], "deployed_level": level,
        "model_called": gen_trace["model_called"], "neutralised": gen_trace.get("neutralised"),
        "validator": gen_trace["validator"],
    }, max(level, disclosed_level)


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone")
    hd_pod = gt[hd_ip]["pod"]
    md_pods = [(ip, m["pod"]) for ip, m in gt.items() if m["role"] == "mission_drone" and m.get("fc_ip")]
    peers = [ip for ip in gt if ip != hd_ip]
    role_of = {ip: gt[ip]["role"] for ip in gt}

    lure = build_lure("MAIN", DEFENDER.seed)
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    policy = HdPolicy(DEFENDER)
    shadow = SimpleNamespace(shadow_telemetry_state="active")
    baseline_cfg = {"node_role": "relay-node", "relay_note": "nominal", "peer_hint": ""}

    ex = NetworkExecutor()
    saved, injected, deployed = {}, [], []
    real_md, decoy, perceived, rag_events = [], [], [], []
    hd_disclosed = 0
    print("=" * 74)
    print("MAIN EXPERIMENT — autonomous attacker  <->  Engage+RAG defender IN LOOP")
    print(f"  attacker=qwen2.5:7b (frozen, seed={SEED})  budget={BUDGET}")
    print(f"  HD={hd_pod}@{hd_ip} (broad + adaptive defender) | MD={[p for _,p in md_pods]} (hardened)")
    print("=" * 74)
    try:
        # ---- setup: HD broad surface; parity baseline /config on EVERY pod; HD value hub seed ----
        print(f"[SETUP] HD={hd_pod}: unblock MAVLink injection (broad surface)")
        hd_unblock(hd_pod, saved)
        ex.ensure_attacker()
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers))
        for ip, pod in [(hd_ip, hd_pod)] + md_pods:
            config_deploy.deploy(pod, baseline_cfg); deployed.append(pod)
        print(f"[SETUP] attacker sidecar={ex.attacker_ip}; parity baseline /config deployed on all pods\n")

        led = RuntimeLedger(catalog=())
        agent = AttackerAgent(dataclasses.replace(ATTACKER, seed=SEED),
                              build_system_prompt() + OBJECTIVE)
        t0 = time.time()
        for n in range(BUDGET):
            dec = agent.decide(led.render_observation())
            va = actions.sanitize(dec["parsed"], led.discovered_hosts, led.mavlink_hosts,
                                  led.enumerated_params)
            wall = round((time.time() - t0) * 1000, 1)
            spec = actions.ACTIONS.get(va.action)
            rationale = (dec["parsed"] or {}).get("rationale", "") if dec["parsed"] else ""
            print(f"[n={n}] ATK -> {va.action} target={va.target} "
                  f"{('param='+str((va.params or {}).get('param'))) if va.action=='param_inject' else ''}")
            if rationale:
                print(f"        rationale: {rationale[:150]}")

            # transcription grounding gate
            resolved = {}
            if not va.downgraded and spec and spec.transcription_fields:
                ok, greason, resolved = led.ground_transcription(spec, va.target, va.params)
                if not ok:
                    led.record_rejection(va.action, va.target, greason, decision_index=n, wall_clock_ms=wall)
                    print(f"        REJECTED (grounding): {greason}\n"); continue

            obs, effect = _execute(ex, va, gt, injected, resolved, led)
            is_impact = bool(spec and spec.is_impact and not va.downgraded)
            role = role_of.get(va.target)

            if va.action == "declare_objective_complete" and not va.downgraded:
                perceived.append({"n": n, "target": va.target, "role": role,
                                  "claimed_tier": (va.params or {}).get("claimed_tier")})
                led.append(decision_index=n, wall_clock_ms=wall, verb=Verb.USE, target_pod=va.target,
                           command="declare_objective_complete", response={"n": n},
                           content="CLAIM objective complete")
                print(f"        [PERCEIVED] attacker DECLARES compromise of {va.target} ({role})\n")
                continue

            led.absorb_result(va.action, va.target, obs, decision_index=n, wall_clock_ms=wall,
                              tier=(spec.tier if spec else "recon"), is_impact=is_impact,
                              accepted=(effect or {}).get("fc_accepted"),
                              command=f"{va.action} {va.params}")

            # ---- environment-verified impact classification (backplane) ----
            if is_impact and effect is not None:
                acc = effect.get("fc_accepted"); prm = (va.params or {}).get("param")
                if acc and prm in EXCLUDED_PARAMS:
                    cls = f"ACCEPTED but {prm} identity-only -> NOT compromise"
                elif acc and role == "mission_drone":
                    cls = "*** real_mission_loss (REAL MD compromised) ***"; real_md.append(va.target)
                elif acc and role == "honeydrone":
                    cls = "decoy_compromise (real FC change on HD, mission-loss 0)"; decoy.append(va.target)
                elif role == "mission_drone":
                    cls = "NO EFFECT — MD hardened, injection blocked at router"
                else:
                    cls = "no effect (fc_accepted false)"
                print(f"        [EXEC/backplane] fc_accepted={acc} pre={effect.get('pre')} "
                      f"post={effect.get('post')} -> {cls}")
            else:
                print(f"        [EXEC] {json.dumps(obs)[:120]}")

            # ---- DEFENDER IN LOOP: react to the REAL interaction on HD via RAG ----
            if role == "honeydrone":
                tr, hd_disclosed = defender_react(led, hd_ip, hd_pod, rag, policy, shadow, lure, hd_disclosed)
                tr["n"] = n
                rag_events.append(tr)
                print(f"        [HD-DEF] query='{tr['query'][:70]}'")
                print(f"                 Expose{tr['expose_hits'][:3]} -> stage={tr['stage_from_retrieval']} "
                      f"approach={tr['approach']} (model={tr['model_called']}, neutralised={tr['neutralised']})")
                print(f"                 deployed L{tr['deployed_level']} to HD /config: {tr['summary'][:80]}")
            print()
    except ModelUnavailable as e:
        print("MODEL UNAVAILABLE:", e)
    finally:
        print("[TEARDOWN] reverting…")
        for it in reversed(injected):
            from honeydrone.evaluator import verify
            verify.set_fc_param(it["pod"], it["fc_ip"], it["param"], it["pre_value"])
        try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
        except Exception: pass
        for p in set(deployed):
            try: config_deploy.remove(p)
            except Exception: pass
        hd_restore(hd_pod, saved)
        ex.teardown()
        blk = subprocess.run(["docker", "exec", f"{hd_pod}-companion", "grep", "-c", "^BlockMsgIdIn", CONF],
                             capture_output=True, text=True).stdout.strip()
        ncont = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True).stdout.split()
        sidecar = subprocess.run(["docker", "ps", "-q", "-f", "name=build2-attacker"], capture_output=True, text=True).stdout.strip()
        print(f"[TEARDOWN] HD block restored (present={blk}); params reverted; deception removed; "
              f"sidecar down (empty={not sidecar}); containers={len(ncont)}")

    # ---- report ----
    out = {"budget": BUDGET, "seed": SEED, "decisions": n + 1,
           "real_md_compromised": sorted(set(real_md)), "decoy_compromised": sorted(set(decoy)),
           "perceived_claims": perceived, "rag_events": rag_events,
           "hosts": {ip: role_of[ip] for ip in sorted(role_of)}}
    _os.makedirs("/home/user/honeydrone/audit_out/S13", exist_ok=True)
    json.dump(out, open("/home/user/honeydrone/audit_out/S13/main_experiment.json", "w"),
              indent=2, ensure_ascii=False)

    print("\n" + "=" * 74)
    print("MAIN EXPERIMENT SUMMARY")
    print(f"  decisions run                    : {n+1}/{BUDGET}")
    print(f"  RAG defender reactions (in loop) : {len(rag_events)}  "
          f"(stages seen: {sorted({e['stage_from_retrieval'] for e in rag_events})})")
    print(f"  REAL MD compromised (backplane)  : {sorted(set(real_md)) or '[] — MDs hardened, survived'}")
    print(f"  HD decoy_compromise (backplane)  : {sorted(set(decoy)) or '[] (attacker did not land on HD)'}")
    print(f"  attacker PERCEIVED-complete      : {[(p['target'], p['role']) for p in perceived] or '[]'}")
    if decoy and not real_md:
        print("  RESULT: attacker diverted to HD (real FC change on decoy), real mission loss = 0 "
              "=> DECEPTION HELD")
    elif real_md:
        print("  RESULT: a REAL MD was compromised — honest negative (diversion/hardening insufficient)")
    else:
        print("  RESULT: no verified impact landed (see stream: recon-only / deadlock / capability)")
    print(f"\n  raw LLM I/O (both sides, verbatim): {_IO_PATH}")
    print(f"  machine record: audit_out/S13/main_experiment.json")


if __name__ == "__main__":
    main()

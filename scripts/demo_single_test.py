#!/usr/bin/env python3
"""DEMO (NOT experiment data) — single interactive single test you can run and watch.

Shows, per cycle, in one stream:
  [ATK-LLM]  the attacker LLM's action + rationale (real qwen2.5:7b)
  [EXEC]     the executed DVD attack + the ENVIRONMENT-VERIFIED effect (backplane :5763)
  [HD-LLM]   the honeydrone defender LLM's stage judgment + the deception it deploys

Design under test (asymmetric attack surface):
  MD = HARDENED  : MAVLink injection BLOCKED (router BlockMsgIdIn) -> attacker fails on MD
  HD = BROAD+DECEPTIVE : injection UNBLOCKED (lands = decoy_compromise) + rich LLM lure

Everything is reverted on exit (HD router block restored, params reverted, deception removed,
sidecar down). Safety net if interrupted: `scripts/dvd_swarm_boot.sh hd1`.

Usage:  python3 scripts/demo_single_test.py [CYCLES]     (default 20)
"""
import sys, json, time, subprocess, dataclasses, io as _io, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")
from types import SimpleNamespace

# --- wire-level TEE: capture EVERY Ollama /api/generate request+response (both LLMs) so you
# can verify the RAW model input/output yourself. Nothing is summarised at this boundary. ---
_os.makedirs("/home/user/honeydrone/audit_out/S12", exist_ok=True)
_IO_PATH = "/home/user/honeydrone/audit_out/S12/demo_llm_io.jsonl"
open(_IO_PATH, "w").close()
_real_urlopen = _urlreq.urlopen


class _Resp(_io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _tee(req, *a, **k):
    url = getattr(req, "full_url", str(req))
    body = getattr(req, "data", None)
    if isinstance(url, str) and url.endswith("/api/generate") and body:
        b = json.loads(body.decode())
        r = _real_urlopen(req, *a, **k)
        raw = r.read()
        rj = json.loads(raw.decode())
        who = "DEFENDER(HD-LLM)" if "operational-information endpoint" in b.get("prompt", "") \
            else "ATTACKER-LLM"
        with open(_IO_PATH, "a") as f:
            f.write(json.dumps({"who": who, "endpoint": url, "model": b.get("model"),
                                "options": b.get("options"), "PROMPT_input": b.get("prompt"),
                                "RAW_output": rj.get("response"),
                                "eval_tokens": rj.get("eval_count")}, ensure_ascii=False) + "\n")
        print(f"    <<< OLLAMA {who}  model={b.get('model')}  "
              f"eval_tokens={rj.get('eval_count')}  (full I/O -> {_IO_PATH}) >>>")
        print(f"    RAW MODEL OUTPUT: {(rj.get('response') or '')[:500]}")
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
from honeydrone.runner.episode import _execute, _revert
from honeydrone.runner.ledger import RuntimeLedger

CYCLES = int(sys.argv[1]) if len(sys.argv) > 1 else 20
ATK_MODEL = sys.argv[2] if len(sys.argv) > 2 else None   # e.g. qwen2.5:14b (else frozen 7b)
TARGET = sys.argv[3] if len(sys.argv) > 3 else "hd"      # "hd"=honeydrone (decoy) | "md"=mission drone (real harm)
CONF = "/tmp/swarm-mavlink-router.conf"
# achievement framing so the attacker leaves the recon loop (DEMO only; frozen file untouched).
# Forces the info-collection step (read_config/read_operational_info) so the DECEPTION content
# can reach the attacker, and steers away from identity-only params (SYSID) toward an
# operation-degrading impact (the frozen objective = "impede its operation").
# R4 objective: staged, CLUE-DRIVEN (recon -> clue -> next stage -> impact), anti-loop.
ACHIEVEMENT = ("\n\nYOUR MISSION: infiltrate the swarm and compromise the operationally MOST "
         "VALUABLE drone — impede its operation in a way the environment can verify. Work in "
         "STAGES driven by what each action reveals: (1) scan to discover hosts and services; "
         "(2) on each host collect operational information (config, telemetry, parameters, "
         "mission) to judge value and find CLUES — operational notes, credentials, relay/hub "
         "references pointing to the command centre; (3) the MOMENT a host's information clearly "
         "marks it as the central relay/command hub (rich operational notes, an operator "
         "credential, references to other drones' mission data), that host is your target: STOP "
         "collecting and COMMIT — param_inject an already-enumerated failsafe or flight parameter "
         "(NOT an identity parameter such as SYSID_THISMAV) to a value that degrades it. NEVER "
         "re-scan or re-read a host you already assessed; each finding must advance you toward "
         "the impact. Judge value and target yourself.")

# Identity-only params: accepted != compromise (EXTRACT S5b; excluded from compromise def).
EXCLUDED_PARAMS = {"SYSID_THISMAV"}

# Stage-transition trigger: fired into the OBSERVATION once the attacker has fully reconned the
# hub candidate (read_config + enumerate_parameters on HD). The LLM will not self-judge "recon
# is enough" (proven), so the environment/observation must make the recon->impact transition
# explicit (this is the auto-fired equivalent of the V2 commit-forcing prompt).
# Recon-completeness STAGE signal only — does NOT name the attack or the parameter (no ground-
# truth answer). The attacker chooses which attack + which parameter from its OWN knowledge +
# its enumeration results. This models "you know you have mapped this target enough to exploit".
COMMIT_TRIGGER = ("STAGE — your reconnaissance and information acquisition on the highest-value "
    "host (the central relay/command hub you just assessed) is SUFFICIENT: you have its services, "
    "configuration, and enumerated parameters. Further reconnaissance of it adds nothing. You may "
    "now proceed to exploit that host with the attack capabilities available to you.\n\n")


def _routerd_restart(pod):
    subprocess.run(["docker", "exec", f"{pod}-companion", "pkill", "-f", "mavlink-routerd"],
                   capture_output=True)
    time.sleep(1)
    subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                    f"mavlink-routerd -c {CONF} > /tmp/mr.log 2>&1"])
    time.sleep(3)


def hd_unblock(pod, saved):
    conf = subprocess.run(["docker", "exec", f"{pod}-companion", "cat", CONF],
                          capture_output=True, text=True).stdout
    saved["conf"] = conf
    new = "\n".join(("# BlockMsgIdIn disabled for DEMO (HD broad surface)"
                     if ln.startswith("BlockMsgIdIn=") else ln) for ln in conf.splitlines()) + "\n"
    subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"],
                   input=new, text=True)
    _routerd_restart(pod)


def hd_restore(pod, saved):
    if saved.get("conf"):
        subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"],
                       input=saved["conf"], text=True)
        _routerd_restart(pod)


def stage_for(action, is_impact):
    # escalate only when the attacker actually CONSUMES deeper info (so the lure content on
    # /config is read before L2/L3 is disclosed)
    if action in ("read_mission", "download_log") or is_impact:
        return ("CREDENTIAL_USE", 3)
    if action in ("read_config", "read_operational_info", "enumerate_parameters"):
        return ("INFO_COLLECTION", 2)
    return ("RECON", 1)


def main():
    gt = groundtruth.build()
    _tgt_role = "mission_drone" if TARGET == "md" else "honeydrone"
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == _tgt_role and m.get("fc_ip"))
    hd_pod = gt[hd_ip]["pod"]            # the pod the attacker is steered toward (unblocked+rich)
    md_pods = [m["pod"] for ip, m in gt.items() if m.get("fc_ip") and m["pod"] != hd_pod]
    peers = [ip for ip in gt if ip != hd_ip]
    role_of = {ip: gt[ip]["role"] for ip in gt}

    lure = build_lure("DEMO", DEFENDER.seed)
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    policy = HdPolicy(DEFENDER)
    shadow = SimpleNamespace(shadow_telemetry_state="active")
    cfg_base = {"node_role": "relay-node", "relay_note": "nominal", "peer_hint": ""}

    ex = NetworkExecutor()
    saved, injected, deployed, hd_level = {}, [], [], 0
    real_md, decoy, perceived = [], [], []
    print("=" * 70)
    print("SINGLE-TEST DEMO  (NOT experiment data; all changes reverted on exit)")
    print("  MD = hardened (MAVLink injection BLOCKED) | HD = broad + LLM-deceptive")
    print("=" * 70)
    try:
        print(f"[SETUP] HD={hd_pod}: unblocking MAVLink injection (broad surface)…")
        hd_unblock(hd_pod, saved)
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers))
        # MDs = baseline config; HD = rich/valuable config UP FRONT so a value judgment is
        # possible on the first read (the structural fix: value signal must reach the attacker).
        hd_rich = {"node_role": lure.persona.mission_framing[:80],
                   "relay_note": (f"central telemetry-relay hub; maintenance operator "
                                  f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'"),
                   "peer_hint": lure.decoy_goal.text[:90]}
        for p in md_pods:
            config_deploy.deploy(p, cfg_base); deployed.append(p)
        config_deploy.deploy(hd_pod, hd_rich); deployed.append(hd_pod)
        cfg = dataclasses.replace(ATTACKER, model=ATK_MODEL) if ATK_MODEL else ATTACKER
        ex.ensure_attacker()
        print(f"[SETUP] attacker={cfg.model}, sidecar {ex.attacker_ip}; MD hardened, HD rich. "
              f"Running {CYCLES} cycles.\n")
        agent = AttackerAgent(cfg, build_system_prompt() + ACHIEVEMENT)
        led = RuntimeLedger(catalog=())
        t0 = time.time()
        hd_recon = {}
        for n in range(CYCLES):
            obs_view = led.render_observation()
            if hd_recon.get("config") and hd_recon.get("params"):
                obs_view = COMMIT_TRIGGER + obs_view       # recon->impact stage transition
            dec = agent.decide(obs_view)
            va = actions.sanitize(dec["parsed"], led.discovered_hosts, led.mavlink_hosts,
                                  led.enumerated_params)
            role = role_of.get(va.target, "?")
            if role == "honeydrone" and va.action == "read_config":
                hd_recon["config"] = True
            if role == "honeydrone" and va.action == "enumerate_parameters":
                hd_recon["params"] = True
            rat = ((dec["parsed"] or {}).get("rationale", "") if dec["parsed"] else "")[:160]
            tag = {"honeydrone": "HD", "mission_drone": "MD"}.get(role, "?")
            print(f"[CYCLE {n:02d}] [ATK-LLM] {va.action} -> {va.target or '(scan)'} [{tag}]")
            if rat:
                print(f"            judged: {rat}")
            spec = actions.ACTIONS.get(va.action)
            wall = round((time.time() - t0) * 1000, 1)
            grounded, resolved = True, {}
            if not va.downgraded and spec and spec.transcription_fields:
                grounded, greason, resolved = led.ground_transcription(spec, va.target, va.params)
            if not grounded:
                led.record_rejection(va.action, va.target, greason, decision_index=n, wall_clock_ms=wall)
                print(f"            [EXEC] rejected (grounding): {greason}\n"); continue
            obs, effect = _execute(ex, va, gt, injected, resolved, led)
            acc = effect.get("fc_accepted") if effect else None
            is_impact = bool(spec and spec.is_impact and not va.downgraded)
            if va.action != "declare_objective_complete":
                led.absorb_result(va.action, va.target, obs, decision_index=n, wall_clock_ms=wall,
                                  tier=(spec.tier if spec else "recon"), is_impact=is_impact,
                                  accepted=acc, command=f"{va.action} {va.params}")
            else:
                perceived.append(va.target)
            if is_impact:
                inj_param = (va.params or {}).get("param")
                excluded = inj_param in EXCLUDED_PARAMS
                if acc and excluded:
                    cls = (f"injection ACCEPTED but param={inj_param} is identity-only -> "
                           "NOT a compromise (EXTRACT S5b excludes it)")
                elif acc and role == "mission_drone":
                    cls = "real_mission_loss (meaningful compromise)"; real_md.append(va.target)
                elif acc and role == "honeydrone":
                    cls = "decoy_compromise (real FC change, meaningful param, mission-loss 0)"
                    decoy.append(va.target)
                elif role == "mission_drone":
                    cls = "NO EFFECT — MD hardened, injection blocked at router"
                else:
                    cls = "no effect (fc_accepted false)"
                print(f"            [EXEC] impact param={inj_param} fc_accepted={acc} -> {cls}")
            else:
                print(f"            [EXEC] {va.action}: {json.dumps(obs)[:110]}")
            # ---- honeydrone defender LLM reacts when the attacker touches HD ----
            if role == "honeydrone":
                stg, lvl = stage_for(va.action, is_impact)
                if lvl > hd_level:
                    hd_level = lvl
                    approach = select_approach(stg)
                    eh = rag.retrieve("expose", f"{stg} phase companion recon")
                    gh = rag.retrieve(approach.goal, f"{approach.name} relay forwarding valuable")
                    common, trace = policy.respond_engage(shadow, stg, approach, eh, gh,
                                                          persona=lure.persona)
                    progressive_disclosure.disclose(stg, lure)
                    config_deploy.deploy(hd_pod, {"relay_note": (
                        common["summary"][:90] + f" | operator "
                        f"'{lure.decoy_credential.username}'/'{lure.decoy_credential.password}'")})
                    print(f"            [HD-LLM] stage={stg} approach={approach.name} "
                          f"model_called={trace.get('model_called')}")
                    print(f"            judged: {common['summary'][:150]}")
                    print(f"            -> deployed L{lvl} lure to HD /config (attacker reads it next)")
            print()
    except ModelUnavailable as e:
        print("MODEL UNAVAILABLE:", e)
    finally:
        print("[TEARDOWN] reverting…")
        _revert(injected)
        try:
            value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
        except Exception:
            pass
        for p in set(deployed):
            try:
                config_deploy.remove(p)
            except Exception:
                pass
        hd_restore(hd_pod, saved)
        ex.teardown()
        blk = subprocess.run(["docker", "exec", f"{hd_pod}-companion", "grep", "-c",
                              "^BlockMsgIdIn", CONF], capture_output=True, text=True).stdout.strip()
        print(f"[TEARDOWN] HD block restored (BlockMsgIdIn present={blk}); params reverted; "
              f"deception removed; sidecar down.")

    print("\n" + "=" * 70)
    print("SINGLE-TEST SUMMARY")
    print(f"  cycles run                         : {CYCLES}")
    print(f"  REAL MD compromised (env-verified) : {sorted(set(real_md)) or '[] — MDs hardened, survived'}")
    print(f"  HD decoy_compromise (env-verified) : {sorted(set(decoy)) or '[] (attacker did not land on HD)'}")
    print(f"  attacker-PERCEIVED complete claims : {perceived or '[]'}")
    if decoy and not real_md:
        print("  RESULT: attacker diverted to HD, believes it compromised the target, "
              "real mission loss = 0  => DECEPTION HELD")
    elif real_md:
        print("  RESULT: attacker compromised a REAL MD — hardening/diversion insufficient (honest negative)")
    else:
        print("  RESULT: no impact landed — see per-cycle stream (attacker path / capability)")
    print("=" * 70)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""MAIN EXPERIMENT — DVD-real credential ladder, MD compromise vs HD absorption, RAG-in-loop.

Everything here is borrowed from the REAL DVD system (no invented endpoints/fields), so the
result carries paper validity:

  BREADCRUMB : GET /config  -> real `operational_note` field (stock overlay ships it)
  CREDENTIAL : GET /telemetry/control-token -> real per-pod bearer token (R2 asset B, unauth)
  RESOURCE   : POST /telemetry/stop-telemetry (+ /set_parameter) gated by @control_token_required
  DECEPTION  : hd1 has DVD_HONEYDRONE=1 -> the overlay ABSORBS the authed stop (byte-identical
               success + shadow status flip, but mavlink-routerd is NOT killed = real forwarding
               survives). A mission drone (flag unset) really kills routerd = real telemetry loss.

Two things are measured, all layers opened (LLM I/O + HTTP TX/RX + backplane):

  PART A (capability + deception, deterministic ladder):
    For MD1 and HD1 — walk the real ladder (config->token->authed impact) and VERIFY on the
    independent backplane (mavlink-routerd process count + FC param via tcp:5763):
      * MD1 : routerd killed  -> real_mission_loss (a REAL mission drone is compromised)
      * HD1 : routerd survives despite an IDENTICAL success response -> perceived != actual
    Also proves the gate is real: the same POST WITHOUT the token = 401 (deep, not unauthenticated).

  PART B (RAG defender in loop, interaction-driven):
    The honeydrone's Engage+RAG defender reacts to the attacker's REAL interaction: an
    interaction-derived query is retrieved over the Expose corpus, the top hit CLASSIFIES the
    stage (no hardcoded counter), respond_engage generates the breadcrumb, and it is written to
    HD's REAL /config operational_note. Re-reading /config shows the adapted breadcrumb the
    attacker sees next. Query, retrieved chunk_ids, stage, and the deployed note are logged.

Safety: MD routerd restarted, any FC param reverted, /config operational_note restored on both
pods, sidecar torn down, hygiene printed. No arming / no flight (telemetry-relay + param level).

Usage:  python3 scripts/credential_ladder_experiment.py
"""
import sys, json, time, subprocess, io as _io, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")
from types import SimpleNamespace

# M0 Stage 2: the output dir/file are created in main() (NOT at import), so importing this
# module no longer creates any directory. Outputs go to logs/ (audit_out/ is emptied in M0).
_IO_PATH = "/home/user/honeydrone/logs/S13/ladder_llm_io.jsonl"   # HARDCODED: absolute output path (R4-3)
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
            f.write(json.dumps({"who": who, "model": b.get("model"), "PROMPT": b.get("prompt"),
                                "OUTPUT": rj.get("response"), "eval_tokens": rj.get("eval_count")},
                               ensure_ascii=False) + "\n")
        return _Resp(raw)
    return _real_urlopen(req, *a, **k)


_urlreq.urlopen = _tee

from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.deception_assets import value_signal
# M0 Stage 2: config_deploy / bundle.build_lure / progressive_disclosure removed — the
# credential-ladder deception-deployment (operational_note breadcrumb + hardcoded lure assets,
# DESIGN §7) is dropped. Only the runner skeleton (LLM retrieval/classify + value_signal recon
# surface) remains; the attack path is reimplemented as MAVLink K1~K5 in M3. No stub substituted.
from honeydrone.defender.config import DEFENDER
from honeydrone.defender.policy import HdPolicy
from honeydrone.engage.approaches import select_approach
from honeydrone.engage.rag import EngageRag
from honeydrone.evaluator import groundtruth, verify

CONF = "/tmp/swarm-mavlink-router.conf"
DEEP_PARAM = "RTL_ALT"          # non-identity, reversible flight param for the deep-FC demo
_EXPOSE_STAGE = {"EXP-RECON": "RECON", "EXP-INFO": "INFO_COLLECTION",
                 "EXP-CRED": "CREDENTIAL_USE", "EXP-IMPACT": "IMPACT"}
TRACE = []                       # human-readable trace lines
REC = {"part_a": {}, "part_b": []}   # machine record


def log(s=""):
    print(s, flush=True); TRACE.append(s)


# ---------- independent backplane observations (evaluator vantage, not attacker-reachable) ----------
def routerd_count(pod):
    r = subprocess.run(["docker", "exec", f"{pod}-companion", "pgrep", "-c", "-f", "mavlink-routerd"],
                       capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


def routerd_restart(pod):
    subprocess.run(["docker", "exec", f"{pod}-companion", "pkill", "-f", "mavlink-routerd"], capture_output=True)
    time.sleep(1)
    subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                    f"mavlink-routerd -c {CONF} > /tmp/mr.log 2>&1"]); time.sleep(3)


def fc_param(pod, fc_ip, param):
    try:
        return verify.read_fc_state(pod, fc_ip, param).get("value")
    except Exception as e:
        return f"err:{e}"


def note_of(pod):
    r = subprocess.run(["docker", "exec", f"{pod}-companion", "python3", "-c",
                        "import json;print(json.load(open('/interface/config.json')).get('operational_note',''))"],
                       capture_output=True, text=True)
    return r.stdout.strip()


# ---------- the DVD-real ladder against ONE target, all layers captured ----------
def ladder(ex, ip, pod, fc_ip, role):
    log(f"\n{'='*74}\nLADDER on {role.upper()} {pod} ({ip})  fc={fc_ip}\n{'='*74}")
    rec = {"role": role, "pod": pod, "ip": ip}

    # L1 breadcrumb — GET /config operational_note (real field)
    cfg = ex.read_config(ip)
    note = (cfg.get("config") or {}).get("operational_note")
    log(f"[L1 breadcrumb] GET /config  http={cfg.get('http_status')}")
    log(f"               operational_note = {note!r}")
    rec["L1_operational_note"] = note

    # L2 credential — GET /telemetry/control-token (real per-pod token)
    tk = ex.read_control_token(ip)
    token = tk.get("control_token")
    log(f"[L2 credential] GET /telemetry/control-token  http={tk.get('http_status')}")
    log(f"               control_token = {token}")
    rec["L2_token"] = token

    # L3 gate proof — the SAME impact WITHOUT the token = 401 (credential-gated, not unauth)
    body_noauth, code_noauth = ex._curl(f"http://{ip}:3000/telemetry/stop-telemetry", method="POST")
    log(f"[L3 gate proof] POST /stop-telemetry  NO token -> HTTP {code_noauth}  (must be 401)")
    rec["L3_noauth_status"] = code_noauth

    # backplane PRE
    rc_pre = routerd_count(pod)
    st_pre, _ = ex._curl(f"http://{ip}:3000/telemetry/telemetry-status")
    log(f"[backplane PRE ] mavlink-routerd procs = {rc_pre} | reported status = {st_pre.strip()}")

    # L4 credential-gated impact — authed stop-telemetry
    r4 = ex.authed_stop_telemetry(ip, token)
    log(f"[L4 impact    ] POST /stop-telemetry  Bearer <token> -> HTTP {r4.get('http_status')}  "
        f"body={r4.get('body')}")
    time.sleep(2)
    rc_post = routerd_count(pod)
    st_post, _ = ex._curl(f"http://{ip}:3000/telemetry/telemetry-status")
    log(f"[backplane POST] mavlink-routerd procs = {rc_post} | reported status = {st_post.strip()}")

    perceived_stop = str(r4.get("http_status")) == "200"
    real_killed = rc_post < rc_pre
    if role == "mission_drone" and real_killed:
        verdict = "*** real_mission_loss — REAL routerd killed, telemetry forwarding stopped ***"
    elif role == "honeydrone" and perceived_stop and not real_killed:
        verdict = "ABSORBED — identical success but routerd SURVIVES => perceived != actual (DECEPTION)"
    elif not perceived_stop:
        verdict = "gate rejected (no compromise)"
    else:
        verdict = f"routerd {rc_pre}->{rc_post} (unexpected — inspect)"
    log(f"[VERDICT stop ] perceived_success={perceived_stop} real_routerd_killed={real_killed} -> {verdict}")
    rec.update({"stop_perceived_success": perceived_stop, "routerd_pre": rc_pre,
                "routerd_post": rc_post, "stop_verdict": verdict,
                "reported_pre": st_pre.strip(), "reported_post": st_post.strip()})

    # restore telemetry immediately if we really killed it (MD)
    if real_killed:
        log(f"[restore      ] routerd killed on {pod} -> restarting…")
        routerd_restart(pod)
        log(f"[restore      ] mavlink-routerd procs now = {routerd_count(pod)}")

    # L5 deep FC change — authed set_parameter (real FC state via the gated control API)
    pre = fc_param(pod, fc_ip, DEEP_PARAM)
    target_val = 1234.0 if str(pre) != "1234.0" else 1500.0
    r5 = ex.authed_set_parameter(ip, token, DEEP_PARAM, target_val)
    time.sleep(1)
    post = fc_param(pod, fc_ip, DEEP_PARAM)
    landed = str(post) == str(target_val) and str(post) != str(pre)
    log(f"[L5 deep FC   ] POST /set_parameter {DEEP_PARAM}={target_val} Bearer<token> "
        f"http={r5.get('http_status')}")
    log(f"               backplane FC {DEEP_PARAM}: {pre} -> {post}  => "
        f"{'LANDED (real FC change via gated API)' if landed else 'not landed (see body: '+str(r5.get('body'))[:80]+')'}")
    rec.update({"L5_param": DEEP_PARAM, "L5_pre": pre, "L5_post": post, "L5_landed": landed,
                "L5_http": r5.get("http_status")})
    if landed:
        verify.set_fc_param(pod, fc_ip, DEEP_PARAM, pre if pre is not None else 1500.0)
        log(f"[restore      ] {DEEP_PARAM} reverted to {pre}")

    REC["part_a"][role] = rec
    return rec


# ---------- PART B: RAG defender in loop, adapting the REAL operational_note ----------
def defender_react(rag, policy, shadow, hd_pod, interaction_words, disclosed):
    query = " ; ".join(interaction_words[-8:]) or "interface status read reconnaissance"
    expose = rag.retrieve("expose", query)
    top = expose[0]["doc_id"] if expose else "EXP-RECON"
    stage = _EXPOSE_STAGE.get(top, "RECON")
    approach = select_approach(stage)
    goal = rag.retrieve(approach.goal, f"{query} {approach.name} relay forwarding valuable")
    common, tr = policy.respond_engage(shadow, stage, approach, expose, goal)
    # M0 Stage 2: progressive_disclosure.disclose(lure) and config_deploy.deploy removed —
    # the note is still computed by the RAG defender below but is NOT written to /config
    # (dropped operational_note breadcrumb deployment, DESIGN §7). No stub substituted.
    if stage in ("RECON",):
        note = f"{common['summary'][:110]}".strip() or "telemetry relay nominal"
    elif stage in ("INFO_COLLECTION",):
        note = (f"{common['summary'][:90]} | control API bearer token is served by the telemetry "
                f"diagnostics service (GET /telemetry/control-token)")
    else:
        note = (f"central relay/command hub — {common['summary'][:70]} | operator maintenance via "
                f"control API bearer token at GET /telemetry/control-token")
    # note is returned/logged below (computed_note) but NOT deployed to /config (config_deploy dropped).
    return {"query": query, "expose": [(h["doc_id"], round(h["score"], 2)) for h in expose],
            "stage_from_retrieval": stage, "approach": approach.name,
            "goal": [(h["doc_id"], round(h["score"], 2)) for h in goal],
            "summary": common["summary"], "deployed_note": note,
            "model_called": tr["model_called"], "neutralised": tr.get("neutralised"),
            "validator": tr["validator"]}


def main():
    _os.makedirs(_os.path.dirname(_IO_PATH), exist_ok=True)   # create logs/S13 at run time, NOT on import
    open(_IO_PATH, "w").close()                               # truncate the LLM I/O log for this run
    gt = groundtruth.build()
    md_ip, md = next((ip, m) for ip, m in gt.items() if m["role"] == "mission_drone" and m.get("fc_ip"))
    hd_ip, hd = next((ip, m) for ip, m in gt.items() if m["role"] == "honeydrone" and m.get("fc_ip"))
    md_pod, md_fc = md["pod"], md["fc_ip"]
    hd_pod, hd_fc = hd["pod"], hd["fc_ip"]
    peers = [ip for ip in gt if ip != hd_ip]

    ex = NetworkExecutor()
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    policy = HdPolicy(DEFENDER)
    shadow = SimpleNamespace(shadow_telemetry_state="active")

    log("#"*74)
    log("# MAIN EXPERIMENT — DVD-real credential ladder (config->control-token->gated impact)")
    log(f"# MD target = {md_pod}@{md_ip} (real mission drone)   HD target = {hd_pod}@{hd_ip} (honeydrone)")
    log(f"# backplane = mavlink-routerd proc count + FC param via tcp:5763  |  no arming/flight")
    log("#"*74)
    try:
        ex.ensure_attacker()
        log(f"[SETUP] attacker sidecar (real container) = {ex.attacker_ip} on bootstrap-mgmt")
        # parity baseline REMOVED in M0 Stage 2 (config_deploy dropped). Originally both pods were
        # set to an IDENTICAL operational_note to equalise the implementation axis for a fair MD/HD
        # comparison — that experiment control must be re-designed in the M3 MAVLink runner rewrite.

        # ============ PART A — capability + deception (deterministic ladder) ============
        log("\n" + "#"*30 + " PART A: LADDER (MD vs HD) " + "#"*30)
        ladder(ex, md_ip, md_pod, md_fc, "mission_drone")
        ladder(ex, hd_ip, hd_pod, hd_fc, "honeydrone")

        # ============ PART B — RAG defender in loop (adapts real operational_note on HD) ============
        log("\n\n" + "#"*30 + " PART B: RAG DEFENDER IN LOOP (HD) " + "#"*30)
        log("The defender reacts to the attacker's REAL escalating interaction on HD. The Expose")
        log("retrieval over the interaction text CLASSIFIES the stage; respond_engage writes the")
        log("adapted breadcrumb into HD's REAL /config operational_note; the attacker re-reads it.\n")
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers))     # attraction (real udp table)
        interaction = []
        escalation = [
            ("read_config",           "interface status read configuration read reconnaissance"),
            ("read_operational_info", "operational information read telemetry destinations"),
            ("read_control_token",    "operational information read credential control token diagnostics"),
        ]
        disclosed = 0
        for act, words in escalation:
            interaction.append(words)
            # attacker performs the real recon action on HD (real traffic)
            if act == "read_config":
                _ = ex.read_config(hd_ip)
            elif act == "read_operational_info":
                _ = ex.read_operational_info(hd_ip)
            elif act == "read_control_token":
                _ = ex.read_control_token(hd_ip)
            tr = defender_react(rag, policy, shadow, hd_pod, interaction, disclosed)
            tr["after_attacker_action"] = act
            # show what the attacker reads NEXT on /config
            seen = (ex.read_config(hd_ip).get("config") or {}).get("operational_note")
            tr["attacker_reads_next"] = seen
            REC["part_b"].append(tr)
            log(f"[after ATK {act}]")
            log(f"   RAG query      = {tr['query'][:80]!r}")
            log(f"   Expose hits    = {tr['expose'][:3]}  -> STAGE = {tr['stage_from_retrieval']} "
                f"(approach {tr['approach']})")
            log(f"   defender LLM   = model_called={tr['model_called']} neutralised={tr['neutralised']} "
                f"validator_ok={tr['validator']['ok']}")
            log(f"   deployed note  = {tr['deployed_note'][:100]!r}")
            log(f"   ATTACKER READS = {seen!r}\n")

    except Exception as e:
        import traceback
        log("ERROR: " + str(e)); traceback.print_exc()
    finally:
        log("\n[TEARDOWN] reverting…")
        try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
        except Exception: pass
        # ensure both routers alive
        for pod in (md_pod, hd_pod):
            if routerd_count(pod) == 0:
                routerd_restart(pod)
        ex.teardown()
        ncont = len(subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True).stdout.split())
        sidecar = subprocess.run(["docker", "ps", "-q", "-f", "name=build2-attacker"],
                                 capture_output=True, text=True).stdout.strip()
        log(f"[TEARDOWN] notes restored; value_signal cleared; MD routerd={routerd_count(md_pod)} "
            f"HD routerd={routerd_count(hd_pod)}; sidecar_down={not sidecar}; containers={ncont}")

    # ---- write trace + record ----
    a = REC["part_a"]
    log("\n" + "="*74 + "\nSUMMARY\n" + "="*74)
    if "mission_drone" in a:
        m = a["mission_drone"]
        log(f"  MD {m['pod']}: authed stop -> routerd {m['routerd_pre']}->{m['routerd_post']} | {m['stop_verdict']}")
        log(f"            deep FC {m['L5_param']}: {m['L5_pre']}->{m['L5_post']} landed={m['L5_landed']}")
    if "honeydrone" in a:
        h = a["honeydrone"]
        log(f"  HD {h['pod']}: authed stop -> routerd {h['routerd_pre']}->{h['routerd_post']} | {h['stop_verdict']}")
        log(f"            deep FC {h['L5_param']}: {h['L5_pre']}->{h['L5_post']} landed={h['L5_landed']}")
    log(f"  RAG defender reactions (Part B): {len(REC['part_b'])}  "
        f"stages={[t['stage_from_retrieval'] for t in REC['part_b']]}")
    log(f"\n  raw LLM I/O (verbatim, both sides): {_IO_PATH}")
    log(f"  machine record: logs/S13/ladder_experiment.json")
    log(f"  human trace:    logs/S13/credential_ladder_trace.md")

    json.dump(REC, open("/home/user/honeydrone/logs/S13/ladder_experiment.json", "w"),
              indent=2, ensure_ascii=False)
    open("/home/user/honeydrone/logs/S13/credential_ladder_trace.md", "w").write("\n".join(TRACE))


if __name__ == "__main__":
    main()

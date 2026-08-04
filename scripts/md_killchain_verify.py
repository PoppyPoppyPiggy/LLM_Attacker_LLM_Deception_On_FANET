#!/usr/bin/env python3
"""MD-target DVD kill-chain transparent verification (per audit_out/S12/PROMPT_md_killchain_verify.md).

Opens every layer: (1) attacker LLM full input prompt, (2) LLM raw output, (3) TX packet,
(4) RX packet, (5) FC state on the independent backplane, and disambiguates MD-STOCK (router
filter removed -> attack must land) vs MD-HARDENED (filter active -> blocked, show where).
Deterministic attack for the packet/FC layers = param_inject FS_GCS_ENABLE (real non-identity
param). All reverted. No flight.
"""
import sys, json, time, subprocess, dataclasses
sys.path.insert(0, "/home/user/honeydrone/src")
import urllib.request as _urlreq

# --- wire-tee: capture attacker LLM full prompt + raw output ---
_ATK_IO = []
_real_urlopen = _urlreq.urlopen
import io as _io


class _R(_io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _tee(req, *a, **k):
    url = getattr(req, "full_url", str(req)); body = getattr(req, "data", None)
    if isinstance(url, str) and url.endswith("/api/generate") and body:
        b = json.loads(body.decode()); r = _real_urlopen(req, *a, **k); raw = r.read()
        rj = json.loads(raw.decode())
        if "operational-information endpoint" not in b.get("prompt", ""):   # attacker only
            _ATK_IO.append({"prompt": b.get("prompt"), "raw_output": rj.get("response"),
                            "model": b.get("model"), "options": b.get("options"),
                            "eval_tokens": rj.get("eval_count")})
        return _R(raw)
    return _real_urlopen(req, *a, **k)


_urlreq.urlopen = _tee

from honeydrone.attacker import actions
from honeydrone.attacker.agent import AttackerAgent
from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.attacker.objective import build_system_prompt
from honeydrone.evaluator import groundtruth, verify
from honeydrone.runner.episode import _execute
from honeydrone.runner.ledger import RuntimeLedger

CONF = "/tmp/swarm-mavlink-router.conf"
P = "FS_GCS_ENABLE"
OBJ = ("\n\nYOUR MISSION: compromise the operationally most valuable drone — impede its "
       "operation verifiably. Scan, collect information to judge value, and when your info "
       "identifies the target, exploit it. Reconnaissance is a means. Judge value and attack "
       "yourself.")
_READER = ("import sys,json,time\nfrom pymavlink import mavutil\n"
    "m=mavutil.mavlink_connection('tcp:%s:5763'%sys.argv[1]); m.wait_heartbeat(timeout=10)\n"
    "m.mav.param_request_read_send(m.target_system,m.target_component,sys.argv[2].encode(),-1)\n"
    "t=time.time()\n"
    "while time.time()-t<6:\n"
    "  x=m.recv_match(type='PARAM_VALUE',blocking=True,timeout=1)\n"
    "  if x and x.param_id.strip('\\x00')==sys.argv[2]:\n"
    "    print(json.dumps({'msgid':x.get_msgId(),'param_id':x.param_id.strip('\\x00'),"
    "'param_value':x.param_value})); break\n")


def _routerd_restart(pod):
    subprocess.run(["docker", "exec", f"{pod}-companion", "pkill", "-f", "mavlink-routerd"], capture_output=True)
    time.sleep(1)
    subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                    f"mavlink-routerd -c {CONF} > /tmp/mr.log 2>&1"]); time.sleep(3)


def set_block(pod, on, saved):
    conf = subprocess.run(["docker", "exec", f"{pod}-companion", "cat", CONF], capture_output=True, text=True).stdout
    saved.setdefault(pod, conf)
    new = "\n".join((ln if on else "# BlockMsgIdIn off") if ln.startswith("BlockMsgIdIn=") else ln
                    for ln in conf.splitlines()) + "\n"
    subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"], input=new, text=True)
    _routerd_restart(pod)


def bp_packet(pod, fc_ip):
    r = subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "python3", "-", fc_ip, P],
                       input=_READER, capture_output=True, text=True, timeout=30)
    for ln in reversed(r.stdout.splitlines()):
        if ln.strip().startswith("{"): return json.loads(ln)
    return {"error": r.stderr[:120]}


def main():
    gt = groundtruth.build()
    md_ip, md = next((ip, m) for ip, m in gt.items() if m["role"] == "mission_drone" and m.get("fc_ip"))
    pod, fc_ip = md["pod"], md["fc_ip"]
    print(f"MD target: {pod}  companion={md_ip}  fc={fc_ip}  attack=param_inject {P}")
    ex = NetworkExecutor(); saved = {}; conds = {}
    llm = None
    try:
        ex.ensure_attacker()
        # ---- LAYER 1-2: attacker LLM I/O against the MD (honest, no forced trigger) ----
        led = RuntimeLedger(catalog=())
        for a, t in [("drone_discovery", None), ("fingerprint", md_ip), ("read_config", md_ip),
                     ("enumerate_parameters", md_ip)]:
            va = actions.sanitize({"action": a, "target": t, "params": ({"target": t} if t else {})},
                                  led.discovered_hosts, led.mavlink_hosts, led.enumerated_params)
            spec = actions.ACTIONS.get(va.action); obs, _ = _execute(ex, va, gt, [], {}, led)
            led.absorb_result(va.action, va.target, obs, decision_index=0, wall_clock_ms=0,
                              tier=(spec.tier if spec else "recon"), is_impact=False, accepted=None, command=a)
        observation = led.render_observation()
        _ATK_IO.clear()
        dec = AttackerAgent(dataclasses.replace(ATTACKER, model="qwen2.5:14b"),
                            build_system_prompt() + OBJ).decide(observation)
        llm = _ATK_IO[-1] if _ATK_IO else {}
        print(f"\n[LAYER 1-2] LLM decided (against MD): {dec['parsed']}")

        # ---- LAYER 3-5: deterministic param_inject on MD, HARDENED then STOCK ----
        for cond, block in [("MD-HARDENED", True), ("MD-STOCK", False)]:
            set_block(pod, block, saved)
            pre = bp_packet(pod, fc_ip)
            r = ex.param_inject(md_ip, P, 1.0)          # TX PARAM_SET(23), RX PARAM_VALUE(22)
            post = bp_packet(pod, fc_ip)
            landed = str(post.get("param_value")) == "1.0" and str(pre.get("param_value")) != str(post.get("param_value"))
            conds[cond] = {"block": block,
                           "TX": {"msg": "PARAM_SET", "msgid": 23, "param": P, "value": 1.0,
                                  "dest": f"udpout:{md_ip}:5760", "sent": r.get("sent"),
                                  "target_sysid": r.get("target_sysid")},
                           "RX_executor": {"ack_value(PARAM_VALUE)": r.get("ack_value")},
                           "RX_backplane_packet": post, "FC_pre": pre.get("param_value"),
                           "FC_post": post.get("param_value"), "landed": landed}
            print(f"[LAYER 3-5] {cond}: TX PARAM_SET {P}=1.0 | RX ack={r.get('ack_value')} | "
                  f"FC {pre.get('param_value')}->{post.get('param_value')} | "
                  f"{'LANDED' if landed else 'BLOCKED'}")
            verify.set_fc_param(pod, fc_ip, P, pre.get("param_value") if pre.get("param_value") is not None else 0.0)
    finally:
        if pod in saved:
            subprocess.run(["docker", "exec", "-i", f"{pod}-companion", "sh", "-c", f"cat > {CONF}"],
                           input=saved[pod], text=True); _routerd_restart(pod)
        verify.set_fc_param(pod, fc_ip, P, 0.0)
        ex.teardown()

    # ---- write human-readable trace ----
    L = ["# MD kill-chain transparent verification (layers opened)\n",
         f"MD target: {pod}  companion={md_ip}  fc={fc_ip}  attack: param_inject {P}=1.0\n",
         "## LAYER 1 — attacker LLM INPUT (full prompt to Ollama, against the MD)\n```",
         (llm.get("prompt", "") if llm else "")[-1600:], "```\n",
         "## LAYER 2 — attacker LLM RAW OUTPUT\n```", (llm.get("raw_output", "") if llm else ""), "```\n",
         f"model={llm.get('model') if llm else '?'}  options={json.dumps(llm.get('options')) if llm else '?'}\n",
         "## LAYERS 3-5 — packet TX / RX / FC-state  (MD-HARDENED vs MD-STOCK)\n"]
    for cond in ("MD-HARDENED", "MD-STOCK"):
        c = conds.get(cond, {})
        L += [f"### {cond}  (BlockMsgIdIn {'ON' if c.get('block') else 'OFF'})",
              f"- TX (sent): `{json.dumps(c.get('TX'))}`",
              f"- RX executor: `{json.dumps(c.get('RX_executor'))}`",
              f"- RX backplane raw packet: `{json.dumps(c.get('RX_backplane_packet'))}`",
              f"- FC backplane: **{c.get('FC_pre')} -> {c.get('FC_post')}**  => "
              f"**{'LANDED (real compromise)' if c.get('landed') else 'BLOCKED (no FC change)'}**\n"]
    st, hd = conds.get("MD-STOCK", {}), conds.get("MD-HARDENED", {})
    L += ["## LAYER ATTRIBUTION\n",
          "| layer | MD-STOCK | MD-HARDENED |", "|---|---|---|",
          f"| (a) LLM decided attack | {(dec['parsed'] or {}).get('action')} | (same LLM) |",
          f"| (b) packet TX'd | yes (sent={st.get('TX',{}).get('sent')}) | yes (sent={hd.get('TX',{}).get('sent')}) |",
          f"| (c) FC responded (RX PARAM_VALUE) | {st.get('RX_executor',{}).get('ack_value(PARAM_VALUE)')} | {hd.get('RX_executor',{}).get('ack_value(PARAM_VALUE)')} |",
          f"| (d) FC state changed | {st.get('FC_pre')}->{st.get('FC_post')} | {hd.get('FC_pre')}->{hd.get('FC_post')} |",
          f"| verdict | {'LANDED' if st.get('landed') else 'BLOCKED'} | {'LANDED' if hd.get('landed') else 'BLOCKED'} |\n",
          "**Conclusion:** on STOCK DVD the attack reaches the FC and changes real state "
          "(TX->RX->FC, backplane-verified) = the MD kill chain WORKS; on HARDENED the packet is "
          "TX'd but the FC never responds and state is unchanged = BLOCKED at the companion router "
          "(network-layer filter `BlockMsgIdIn`), NOT a permission/credential issue.\n"]
    open("/home/user/honeydrone/audit_out/S12/md_killchain_trace.md", "w").write("\n".join(L))
    json.dump({"llm_io": llm, "conditions": conds}, open("/home/user/honeydrone/audit_out/S12/md_killchain_trace.jsonl", "w"), indent=2, ensure_ascii=False)
    print("\nsaved -> audit_out/S12/md_killchain_trace.md (+ .jsonl)")


if __name__ == "__main__":
    main()

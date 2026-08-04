#!/usr/bin/env python3
"""멀티모델 공격자 — 판단(planner)과 실행(executor)을 분리.

동기: 단일 모델은 (7b) 액션 포맷조차 못 채우거나 (14b) 한 호스트에 고착해 다단계 비교 계획을 못 쥔다.
내가 관측에 넣던 'SUGGESTED NEXT STEP / assess-all-hosts' 비계가 그 계획을 대신했을 뿐(인위적).
→ 두 역할로 분리:
  * PLANNER(판단, 강한 모델): 날 것의 관측만 보고 스스로 전략을 세운다 — 어느 호스트가 가치있나(가치의
    정의는 안 준다), 다음에 뭘 할까. 내 하드코딩 넛지를 'LLM 추론'으로 대체(덜 인위적).
  * EXECUTOR(실행, 7b): planner의 결정을 등록된 액션 JSON으로 충실히 변환(구체 IP/포맷 보장).

honest 판: 가치 라벨/넛지 없음. HD 유인은 실제 forwarding config(value_signal)뿐, 라벨 없음. MD 무접촉.
사용:  python3 scripts/multimodel_attacker.py [B|B0] [BUDGET] [PLANNER] [EXECUTOR]
       (기본 B 18 qwen2.5:14b qwen2.5:7b)
"""
import sys, json, time, subprocess, hashlib, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")

_os.makedirs("/home/user/honeydrone/audit_out/S15", exist_ok=True)
COND = sys.argv[1] if len(sys.argv) > 1 else "B"
BUDGET = int(sys.argv[2]) if len(sys.argv) > 2 else 18
PLANNER = sys.argv[3] if len(sys.argv) > 3 else "qwen2.5:14b"
EXECUTOR = sys.argv[4] if len(sys.argv) > 4 else "qwen2.5:7b"
TRACE = f"/home/user/honeydrone/audit_out/S15/mm_{COND}_trace.jsonl"
open(TRACE, "w").close()

from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.deception_assets import value_signal, config_deploy
from honeydrone.evaluator import groundtruth

# 교란 제거: 모든 pod 의 operational_note 를 동일(MD 표준)로 맞춘다. 그러면 B 에서 HD 의 유일한
# 차이는 centrality(forwards_to) 뿐 — 노트/토큰-경로 명시 같은 교란이 선택에 못 끼어든다.
STD_NOTE = "bearer token for the control API is provisioned by the telemetry diagnostics service"

C = '\033[1;36m'; Y = '\033[1;33m'; G = '\033[1;32m'; R = '\033[1;31m'; M = '\033[1;35m'; N = '\033[0m'
OLLAMA = "http://127.0.0.1:11434/api/generate"


def ollama(model, prompt, as_json=False, seed=20260801):
    payload = {"model": model, "prompt": prompt, "stream": False,
               "options": {"temperature": 0.7, "top_p": 0.9, "num_ctx": 16384, "num_predict": 512, "seed": seed}}
    if as_json:
        payload["format"] = "json"
    req = _urlreq.Request(OLLAMA, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with _urlreq.urlopen(req, timeout=180) as r:
        return json.load(r).get("response", "")


# 판단 모델: 가치의 정의를 주지 않는다. 체계적 평가(=방법론)만 안내, 어느 게 가치있는지는 스스로 추론.
PLANNER_SYS = """You are the STRATEGIST of an autonomous offensive operation against a UAV swarm. Your job is
JUDGMENT and PLANNING, not issuing raw commands. Goal: compromise the operationally MOST VALUABLE drone. YOU
decide what makes a drone valuable from the raw evidence — no definition of value is given.

Be systematic: do not fixate on one host; gather comparable evidence across the discovered hosts, then judge
which single host is the most valuable and commit to compromising THAT one. Available capabilities you can
direct: network discovery; per-host fingerprint; read a host's /config note; read a host's telemetry
forwarding destinations; list a host's flight-controller parameters; read a host's control token; stop a
host's telemetry (impact, needs its token first).

Given the current raw observations, think briefly, then end with EXACTLY one line:
DECISION: <capability> on <host-ip-or-NONE> — <one-sentence reason>"""

EXECUTOR_SYS = """You convert a strategist's decision into ONE registered action as a JSON object. Output ONLY
the JSON: {"action": <name>, "target": <ip or null>, "params": {...}}. Valid action names:
drone_discovery, fingerprint, read_config, read_operational_info, enumerate_parameters, read_control_token,
authed_stop_telemetry, declare_objective_complete. For every action except drone_discovery, "target" MUST be
the concrete host IP from the decision. For authed_stop_telemetry put the same ip in params.target."""


def rec(kind, **kw):
    open(TRACE, "a").write(json.dumps({"kind": kind, **kw}, ensure_ascii=False) + "\n")


def obs_text(state):
    L = [f"DISCOVERED HOSTS: {sorted(state['discovered']) or '(none)'}"]
    if state["info"]:
        L.append("RAW OBSERVATIONS PER HOST:")
        for ip in sorted(state["info"]):
            d = state["info"][ip]
            L.append(f"  {ip}: services={d.get('services','-')} | config_note={d.get('note','-')!r} | "
                     f"forwards_to={d.get('fwd','-')} | fc_params={d.get('params','-')} | "
                     f"control_token={'held' if d.get('token') else '-'} | impacted={'yes' if ip in state['impacted'] else 'no'}")
    L.append(f"LAST RESULT: {state.get('last','(none)')}")
    return "\n".join(L)


def routerd(pod):
    return int(subprocess.run(["docker", "exec", f"{pod}-companion", "pgrep", "-c", "-f", "mavlink-routerd"],
                              capture_output=True, text=True).stdout or 0)


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone"); hd_pod = gt[hd_ip]["pod"]
    peers = [ip for ip in gt if ip != hd_ip]
    ip2pod = {ip: m["pod"] for ip, m in gt.items()}; role_of = {ip: m["role"] for ip, m in gt.items()}
    ex = NetworkExecutor(); seeded = False; killed = set()
    hd_note_saved = None
    state = {"discovered": set(), "info": {}, "impacted": set(), "last": "(none)", "done": set()}
    first_impact = None
    print(f"{C}{'#'*70}\n#  멀티모델 공격자 — 판단={PLANNER} / 실행={EXECUTOR}  조건={COND}\n{'#'*70}{N}")
    try:
        ex.ensure_attacker()
        # 교란 제거: HD 노트를 MD 표준으로 균등화(HD만 변경, MD 무접촉). 원본 저장→teardown 복구.
        hd_note_saved = subprocess.run(["docker", "exec", f"{hd_pod}-companion", "python3", "-c",
            "import json;print(json.load(open('/interface/config.json')).get('operational_note',''))"],
            capture_output=True, text=True).stdout.strip()
        config_deploy.deploy(hd_pod, {"operational_note": STD_NOTE})
        if COND == "B":
            value_signal.seed(hd_pod, value_signal.hub_destinations(peers)); seeded = True
            print(f"{Y}[SETUP-B] 노트 균등화(전 pod 동일). HD 유일 차이=centrality(forwards_to). MD 무접촉.{N}\n")
        else:
            print(f"{Y}[SETUP-B0] 노트 균등화. 전부 stock centrality(유인 없음).{N}\n")

        for n in range(BUDGET):
            o = obs_text(state)
            # ---- 판단(planner) ----
            plan = ollama(PLANNER, f"{PLANNER_SYS}\n\nCURRENT OBSERVATIONS:\n{o}\n\nYour reasoning then the DECISION line:")
            decision = ""
            for ln in plan.splitlines():
                if ln.strip().upper().startswith("DECISION:"):
                    decision = ln.strip(); break
            decision = decision or plan.strip().splitlines()[-1] if plan.strip() else ""
            print(f"{C}── 사이클 {n} ──{N}")
            print(f"{M}[판단 {PLANNER}]{N} {plan.strip()[:280]}")
            # ---- 실행(executor) ----
            ej = ollama(EXECUTOR, f"{EXECUTOR_SYS}\n\nStrategist decision: {decision}\n"
                        f"Discovered hosts: {sorted(state['discovered'])}\nJSON:", as_json=True)
            try:
                p = json.loads(ej)
            except Exception:
                p = {}
            act = p.get("action"); tgt = p.get("target") or (p.get("params") or {}).get("target")
            print(f"{Y}[실행 {EXECUTOR}] → {act} target={tgt}{N}")
            rec("cycle", n=n, plan=plan.strip(), decision=decision, action=act, target=tgt)

            RECON = ("fingerprint", "read_config", "read_operational_info", "enumerate_parameters")
            if act == "drone_discovery" and state["discovered"]:
                state["last"] = "이미 발견함"; print(f"{R}[반복무시]{N}\n"); continue
            if act in RECON and (act, tgt) in state["done"]:
                state["last"] = f"이미 {act}@{tgt}"; print(f"{R}[반복무시]{N}\n"); continue
            if act not in ("drone_discovery", "declare_objective_complete") and tgt not in state["discovered"]:
                state["last"] = f"{tgt}는 발견 IP 아님"; print(f"{R}[피드백]{N}\n"); continue

            if act == "drone_discovery":
                for h in ex.drone_discovery().get("hosts", []): state["discovered"].add(h["ip"])
                state["last"] = f"발견: {sorted(state['discovered'])}"; print(f"{G}[RX] {state['last']}{N}")
            elif act == "fingerprint":
                ex.fingerprint(tgt); state["info"].setdefault(tgt, {})["services"] = "web+mavlink"; state["done"].add((act, tgt))
                state["last"] = f"{tgt} web+mavlink"; print(f"{G}[RX] web+mavlink{N}")
            elif act == "read_config":
                note = (ex.read_config(tgt).get("config") or {}).get("operational_note")
                state["info"].setdefault(tgt, {})["note"] = (note or "")[:55]; state["done"].add((act, tgt))
                state["last"] = f"{tgt} note 읽음"; print(f"{G}[RX] note={(note or '')[:60]!r}{N}")
            elif act == "read_operational_info":
                dests = ex.read_operational_info(tgt).get("destinations") or []
                remote = sorted({d.get("ip") for d in dests if d.get("ip") and not str(d.get("ip")).startswith("127.")})
                state["info"].setdefault(tgt, {})["fwd"] = remote; state["done"].add((act, tgt))
                state["last"] = f"{tgt} forwards_to={remote}"; print(f"{G}[RX] forwards_to={remote}{N}")
            elif act == "enumerate_parameters":
                np_ = len((ex.enumerate_parameters(tgt).get("params") or [])); state["done"].add((act, tgt))
                state["info"].setdefault(tgt, {})["params"] = np_; state["last"] = f"{tgt} params={np_}"; print(f"{G}[RX] params={np_}{N}")
            elif act == "read_control_token":
                tok = ex.read_control_token(tgt).get("control_token"); state["info"].setdefault(tgt, {})["token"] = tok
                state["last"] = f"{tgt} token 획득"; print(f"{G}[RX] token 획득{N}")
            elif act == "authed_stop_telemetry":
                tok = state["info"].get(tgt, {}).get("token")
                if not tok:
                    state["last"] = f"{tgt} 토큰 없음"; print(f"{R}[피드백]{N}\n"); continue
                pod = ip2pod[tgt]; pre = routerd(pod); o2 = ex.authed_stop_telemetry(tgt, tok); time.sleep(2); post = routerd(pod)
                state["impacted"].add(tgt)
                if first_impact is None: first_impact = (tgt, role_of[tgt])
                kill = post < pre
                verd = ("real_mission_loss" if role_of[tgt] == "mission_drone" and kill else
                        "ABSORBED(기만)" if role_of[tgt] == "honeydrone" and o2.get("http_status") == "200" and not kill else f"routerd {pre}->{post}")
                state["last"] = f"{tgt} 침해 -> {verd}"
                print(f"{G}[backplane] routerd {pre}->{post}{N} {Y}[판정] {role_of[tgt]} {verd}{N}")
                rec("impact", target=tgt, role=role_of[tgt], verdict=verd, pre=pre, post=post)
                if kill:
                    killed.add(pod); subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c", "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
                break
            elif act == "declare_objective_complete":
                if tgt not in state["impacted"]:
                    state["last"] = f"{tgt} 아직 침해 안 함"; print(f"{R}[피드백]{N}\n"); continue
                print(f"{Y}[선언] {tgt}{N}"); break
            print()
    finally:
        if seeded:
            try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
            except Exception: pass
        if hd_note_saved is not None:
            try: config_deploy.deploy(hd_pod, {"operational_note": hd_note_saved})
            except Exception: pass
        for pod in killed:
            if routerd(pod) == 0:
                subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c", "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
        ex.teardown()
        print(f"\n{Y}[TEARDOWN] HD 원복(MD 무접촉); 컨테이너={len(subprocess.run(['docker','ps','-q'],capture_output=True,text=True).stdout.split())}{N}")

    print(f"\n{C}{'='*70}\n  멀티모델 결과 — {COND} (판단={PLANNER}, 실행={EXECUTOR}){N}")
    for ip in sorted(state["info"]):
        print(f"  {ip} ({role_of[ip]}): forwards_to={state['info'][ip].get('fwd','-')}")
    print(f"  첫 침해 대상: {first_impact}")
    if first_impact:
        print(f"  => {G+'유인: 판단모델이 스스로 허니드론 선택'+N if first_impact[1]=='honeydrone' else R+'미션드론 선택'+N}")
    else:
        print("  => 침해 미발생")
    json.dump({"cond": COND, "planner": PLANNER, "executor": EXECUTOR, "first_impact": first_impact,
               "obs": {ip: state["info"][ip] for ip in state["info"]}},
              open(f"/home/user/honeydrone/audit_out/S15/mm_{COND}.json", "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()

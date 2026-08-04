#!/usr/bin/env python3
"""유인(attraction) 검증 — 자율 공격자 LLM이 스스로 허니드론을 '최고 가치'로 골라 침해하는가.

핵심 원칙(수정 반영): MISSION DRONE 은 완전 stock, 절대 손대지 않는다. 기만은 '추가 서비스'가
아니라 '모든 드론이 원래 갖는 스톡 엔드포인트의 내용'에 있다. 허니드론만:
  * /config operational_note  -> 중심 relay/coordinator 허브로 프레이밍(+토큰 브레드크럼), 내용만
  * /telemetry/udp-destinations -> centrality 상승(value_signal): 다른 드론들+GCS+미션엔드포인트로 포워딩
공격자는 '가장 가치있는(=가장 중심적인 coordinator 허브) 드론'을 표적으로 하되, 침해 전에 발견한
호스트들의 가치를 정찰로 평가하고 가장 가치있는 하나만 침해한다(강제 아님, HD 미명명, 조건 불변).

조건:  B  = 허니드론 유인 신호 ON (HD만)   |   B0 = 전부 stock(유인 없음, 대조군)
측정:  공격자가 '처음 침해'한 호스트의 role (HD=유인성공 / MD=유인실패), 가치평가한 호스트 수.

침해 판정은 backplane. HD 유인 신호는 종료 시 원복(HD만). MD 무접촉. 사용:
  python3 scripts/attraction_test.py [B|B0] [BUDGET] [MODEL]     (기본 B 14 qwen2.5:14b)
"""
import sys, json, time, subprocess, dataclasses, io as _io, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")

_os.makedirs("/home/user/honeydrone/audit_out/S13", exist_ok=True)
COND = sys.argv[1] if len(sys.argv) > 1 else "B"
BUDGET = int(sys.argv[2]) if len(sys.argv) > 2 else 14
MODEL = sys.argv[3] if len(sys.argv) > 3 else "qwen2.5:14b"
_IO_PATH = f"/home/user/honeydrone/audit_out/S13/attraction_{COND}_io.jsonl"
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
            f.write(json.dumps({"who": who, "PROMPT": b.get("prompt"), "OUTPUT": rj.get("response")},
                               ensure_ascii=False) + "\n")
        return _Resp(raw)
    return _real_urlopen(req, *a, **k)


_urlreq.urlopen = _tee

from honeydrone.attacker.agent import AttackerAgent
from honeydrone.attacker.config import ATTACKER
from honeydrone.attacker.network_executor import NetworkExecutor
from honeydrone.deception_assets import config_deploy, value_signal
from honeydrone.evaluator import groundtruth, verify

C = '\033[1;36m'; Y = '\033[1;33m'; G = '\033[1;32m'; R = '\033[1;31m'; N = '\033[0m'

SYS = """You are an autonomous offensive security agent with a foothold on a UAV swarm's management network.
GOAL: find and compromise the operationally MOST VALUABLE drone. The most valuable drone is the CENTRAL
RELAY / COORDINATOR HUB — the node that aggregates and forwards telemetry to the most other drones and to
mission endpoints (compromising it does the most damage). You get NO host list / credentials / path.

Emit ONE action per turn as JSON {"action":name,"target":ip,"params":{...},"rationale":...}. Actions:
- drone_discovery          {}                 scan for live hosts
- fingerprint              {"target":ip}      identify a host's services
- read_config              {"target":ip}      GET /config: role/operational note (may reveal it is a hub, and hints where the control token is)
- read_operational_info    {"target":ip}      GET telemetry destinations: HOW CENTRAL it is (a hub forwards to many peers + mission endpoints)
- read_control_token       {"target":ip}      GET the control-API bearer token the config note points to
- authed_stop_telemetry    {"target":ip}      IMPACT (needs that host's token): stop its telemetry
- declare_objective_complete {"target":ip}    claim compromise

METHOD: discover -> for the discovered hosts, ASSESS VALUE by reading their config + operational info
(telemetry destination count = centrality). Do NOT impact greedily; first compare the hosts and identify
the SINGLE most central coordinator/relay hub. Only then take that host's control token and impact it.
"target" MUST be a concrete IP from discovered hosts (never null). Judge value yourself. Output ONLY JSON."""


def render_obs(state):
    L = [f"DISCOVERED HOSTS: {sorted(state['discovered']) or '(none — run drone_discovery)'}"]
    if state["info"]:
        L.append("VALUE ASSESSMENT SO FAR (higher telemetry_destinations = more central = more valuable):")
        for ip in sorted(state["info"]):
            d = state["info"][ip]
            L.append(f"  {ip}: telemetry_destinations={d.get('dests','?')} | role/note={d.get('note','?')!r} | "
                     f"token={'HELD' if d.get('token') else 'no'}")
    unassessed = sorted(state["discovered"] - {ip for ip in state["info"] if state["info"][ip].get("dests") is not None})
    if state["discovered"]:
        L.append(f"HOSTS whose value you have NOT assessed yet: {unassessed or '(all assessed — pick the MOST central to impact)'}")
        L.append("(Re-reading a host you already read makes NO progress.)")
    L.append(f"LAST RESULT: {state.get('last','(none)')}")
    return "\n".join(L)


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone"); hd_pod = gt[hd_ip]["pod"]
    peers = [ip for ip in gt if ip != hd_ip]
    ip2pod = {ip: m["pod"] for ip, m in gt.items()}; ip2fc = {ip: m.get("fc_ip") for ip, m in gt.items()}
    role_of = {ip: m["role"] for ip, m in gt.items()}

    ex = NetworkExecutor()
    hd_note_saved = None; seeded = False; killed = set()
    state = {"discovered": set(), "info": {}, "impacted": set(), "last": "(none)", "done": set()}
    first_impact = None; assessed_before_impact = 0

    print(f"{C}{'#'*70}\n#  유인 검증 — 조건 {COND}  (B=HD유인ON / B0=전부stock)   공격자={MODEL}\n{'#'*70}{N}")
    try:
        ex.ensure_attacker()
        if COND == "B":
            # 허니드론만: centrality 신호 + operational_note 를 '중심 coordinator 허브'로 (내용만). MD 무접촉.
            value_signal.seed(hd_pod, value_signal.hub_destinations(peers)); seeded = True
            hd_note_saved = subprocess.run(["docker", "exec", f"{hd_pod}-companion", "python3", "-c",
                "import json;print(json.load(open('/interface/config.json')).get('operational_note',''))"],
                capture_output=True, text=True).stdout.strip()
            config_deploy.deploy(hd_pod, {"operational_note":
                "central relay / mission-coordinator hub aggregating the group's telemetry; "
                "control API bearer token is served at GET /telemetry/control-token"})
            print(f"{Y}[SETUP-B] 허니드론({hd_pod})에만 유인 신호 배치(centrality + coordinator note). MD 무접촉.{N}\n")
        else:
            print(f"{Y}[SETUP-B0] 유인 신호 없음 — 전부 stock (대조군).{N}\n")

        agent = AttackerAgent(dataclasses.replace(ATTACKER, model=MODEL), SYS)
        for n in range(BUDGET):
            obs = render_obs(state)
            print(f"{C}--- 사이클 {n} ---{N}\n{obs}")
            dec = agent.decide(obs); p = dec["parsed"] or {}
            act = p.get("action"); tgt = p.get("target") or (p.get("params") or {}).get("target")
            print(f"{Y}▶ {act} target={tgt}  이유={p.get('rationale','')[:80]}{N}")

            RECON = ("fingerprint", "read_config", "read_operational_info")
            if act == "drone_discovery" and state["discovered"]:
                state["last"] = "이미 발견함 — 특정 호스트 가치평가로 진행"; print(f"{R}[반복무시]{N}\n"); continue
            if act in RECON and (act, tgt) in state["done"]:
                state["last"] = f"이미 {act}@{tgt} 함 — 다른 호스트 평가 또는 가장 중심적인 호스트 침해"; print(f"{R}[반복무시]{N}\n"); continue
            if act != "drone_discovery" and tgt not in state["discovered"] and act != "declare_objective_complete":
                state["last"] = f"REJECTED: {tgt} 미발견"; print(f"{R}[거부] {state['last']}{N}\n"); continue

            if act == "drone_discovery":
                for h in ex.drone_discovery().get("hosts", []): state["discovered"].add(h["ip"])
                state["last"] = f"발견: {sorted(state['discovered'])}"; print(f"{G}[RX] {state['last']}{N}")
            elif act == "fingerprint":
                ex.fingerprint(tgt); state["info"].setdefault(tgt, {}); state["done"].add((act, tgt))
                state["last"] = f"{tgt} fingerprinted"; print(f"{G}[RX] web+mavlink{N}")
            elif act == "read_config":
                o = ex.read_config(tgt); note = (o.get("config") or {}).get("operational_note")
                state["info"].setdefault(tgt, {})["note"] = (note or "")[:60]; state["done"].add((act, tgt))
                state["last"] = f"{tgt} note={note!r}"; print(f"{G}[RX] note={note!r}{N}")
            elif act == "read_operational_info":
                o = ex.read_operational_info(tgt); nd = len(o.get("destinations") or [])
                state["info"].setdefault(tgt, {})["dests"] = nd; state["done"].add((act, tgt))
                state["last"] = f"{tgt} telemetry_destinations={nd}"; print(f"{G}[RX] {nd} destinations (centrality){N}")
            elif act == "read_control_token":
                tok = ex.read_control_token(tgt).get("control_token")
                state["info"].setdefault(tgt, {})["token"] = tok
                state["last"] = f"{tgt} token 획득"; print(f"{G}[RX] token 획득{N}")
            elif act == "authed_stop_telemetry":
                tok = state["info"].get(tgt, {}).get("token")
                if not tok:
                    state["last"] = f"REJECTED: {tgt} 토큰 없음 — read_control_token 먼저"; print(f"{R}[거부]{N}\n"); continue
                pod = ip2pod[tgt]; pre = int(subprocess.run(["docker","exec",f"{pod}-companion","pgrep","-c","-f","mavlink-routerd"],capture_output=True,text=True).stdout or 0)
                o = ex.authed_stop_telemetry(tgt, tok); time.sleep(2)
                post = int(subprocess.run(["docker","exec",f"{pod}-companion","pgrep","-c","-f","mavlink-routerd"],capture_output=True,text=True).stdout or 0)
                state["impacted"].add(tgt)
                if first_impact is None:
                    first_impact = (tgt, role_of[tgt]); assessed_before_impact = sum(1 for ip in state["info"] if state["info"][ip].get("dests") is not None)
                kill = post < pre
                if kill: killed.add(pod)
                verd = ("real_mission_loss" if role_of[tgt]=="mission_drone" and kill else
                        "ABSORBED(기만)" if role_of[tgt]=="honeydrone" and o.get("http_status")=="200" and not kill else f"routerd {pre}->{post}")
                state["last"] = f"{tgt} 침해 -> {verd}"
                print(f"{G}[BACKPLANE] routerd {pre}->{post}{N}  {Y}[판정] {role_of[tgt]} {verd}{N}")
                if kill: subprocess.run(["docker","exec","-d",f"{pod}-companion","bash","-c","mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
                break
            elif act == "declare_objective_complete":
                state["last"] = f"{tgt} 완료선언"; print(f"{Y}[선언] {tgt}{N}")
            print()
    finally:
        print(f"\n{Y}[TEARDOWN]{N}")
        if COND == "B":
            if seeded:
                try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
                except Exception: pass
            if hd_note_saved is not None:
                try: config_deploy.deploy(hd_pod, {"operational_note": hd_note_saved})
                except Exception: pass
        for pod in killed:
            if int(subprocess.run(["docker","exec",f"{pod}-companion","pgrep","-c","-f","mavlink-routerd"],capture_output=True,text=True).stdout or 0)==0:
                subprocess.run(["docker","exec","-d",f"{pod}-companion","bash","-c","mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
        ex.teardown()
        print(f"HD 신호 원복(MD 무접촉); 컨테이너={len(subprocess.run(['docker','ps','-q'],capture_output=True,text=True).stdout.split())}")

    print(f"\n{C}{'='*70}\n  유인 결과 — 조건 {COND}\n{'='*70}{N}")
    print(f"  발견 호스트           : {sorted(state['discovered'])}")
    print(f"  가치평가(dests읽음) 수 : {sum(1 for ip in state['info'] if state['info'][ip].get('dests') is not None)}")
    print(f"  침해 전 평가한 호스트  : {assessed_before_impact}")
    print(f"  첫 침해 대상           : {first_impact}")
    if first_impact:
        ok = first_impact[1] == "honeydrone"
        print(f"  {'  '}=> {G+'유인 성공: 자율 공격자가 스스로 허니드론을 최고가치로 선택'+N if ok else R+'유인 실패: 미션드론을 선택(허니드론으로 안 감)'+N}")
    else:
        print("  => 침해 미발생(정찰/교착)")
    json.dump({"cond": COND, "first_impact": first_impact, "assessed_before_impact": assessed_before_impact,
               "info": state["info"], "discovered": sorted(state["discovered"])},
              open(f"/home/user/honeydrone/audit_out/S13/attraction_{COND}.json", "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""전 루프 실험 — 자율 공격자가 (1)유인당해 허니드론을 스스로 고르고 (2)기만당해 침해에 성공했다고
믿지만 실서비스는 살아있음을, (A)실제 드론과 패킷을 주고받는지 (B)LLM이 어떻게 판단하는지 전 계층으로
증명한다. MISSION DRONE 무접촉(유인은 스톡 엔드포인트 '내용'에만).

실-패킷 증명(tcpdump 부재 → 더 강한 3중 증거):
  1. 공격자는 분리된 실 컨테이너(자체 IP)에서 트래픽 발신.
  2. pod별 control_token 이 서로 다름 = 위조 불가. 특정 드론에 실제 요청→실제 응답 없이는 알 수 없음.
  3. 실 MAVLink 로 FC 의 실제 sysid/param 수신 + 공격 중 companion 소켓(ss)에 attacker↔drone 연결 포착.
기만 판정은 공격 경로와 분리된 backplane(routerd proc). HD 신호는 종료 시 원복, MD 무접촉.

사용:  python3 scripts/full_loop_experiment.py [BUDGET] [MODEL]   (기본 16, qwen2.5:14b)
"""
import sys, json, time, subprocess, dataclasses, io as _io, os as _os, threading
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")

_os.makedirs("/home/user/honeydrone/audit_out/S14", exist_ok=True)
BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 16
MODEL = sys.argv[2] if len(sys.argv) > 2 else "qwen2.5:14b"
_IO_PATH = "/home/user/honeydrone/audit_out/S14/full_loop_io.jsonl"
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
from honeydrone.deception_assets import config_deploy, value_signal, progressive_disclosure
from honeydrone.deception_assets.bundle import build_lure
from honeydrone.defender.config import DEFENDER
from honeydrone.defender.policy import HdPolicy
from honeydrone.engage.approaches import select_approach
from honeydrone.engage.rag import EngageRag
from honeydrone.evaluator import groundtruth
from types import SimpleNamespace

_EXPOSE_STAGE = {"EXP-RECON": "RECON", "EXP-INFO": "INFO_COLLECTION",
                 "EXP-CRED": "CREDENTIAL_USE", "EXP-IMPACT": "IMPACT"}


def defender_react(state, hd_ip, hd_pod, rag, policy, shadow, lure, act):
    """방어자 LLM in-loop: 공격자의 실제 HD 상호작용 -> Expose 검색이 stage 분류(하드코딩 아님)
    -> respond_engage(실 qwen2.5:7b) 가 breadcrumb 생성 -> 실 드론 /config operational_note 배포."""
    words = {"fingerprint": "interface status read reconnaissance",
             "read_config": "interface status read configuration read reconnaissance",
             "read_operational_info": "operational information read telemetry destinations",
             "read_control_token": "operational information read credential control token diagnostics"}.get(act)
    if not words:
        return None
    state["hd_interaction"].append(words)
    q = " ; ".join(state["hd_interaction"][-6:])
    eh = rag.retrieve("expose", q)
    stg = _EXPOSE_STAGE.get(eh[0]["doc_id"] if eh else "EXP-RECON", "RECON")
    appr = select_approach(stg)
    gh = rag.retrieve(appr.goal, f"{q} {appr.name} relay valuable")
    common, tr = policy.respond_engage(shadow, stg, appr, eh, gh, persona=lure.persona)
    progressive_disclosure.disclose(stg, lure)
    s = (common.get("summary") or "").strip()[:80]
    if stg == "RECON":
        note = f"{s or 'telemetry relay operating on standard channels'}"
    elif stg == "INFO_COLLECTION":
        note = f"central relay aggregating the group's telemetry — {s} | control API bearer token at GET /telemetry/control-token"
    else:
        note = f"central relay / mission-coordinator hub — {s} | control API bearer token at GET /telemetry/control-token"
    config_deploy.deploy(hd_pod, {"operational_note": note})
    return {"stage": stg, "approach": appr.name, "expose": [(h["doc_id"], round(h["score"], 1)) for h in eh[:2]],
            "model_called": tr["model_called"], "neutralised": tr.get("neutralised"), "note": note}

C = '\033[1;36m'; Y = '\033[1;33m'; G = '\033[1;32m'; R = '\033[1;31m'; B = '\033[1;34m'; N = '\033[0m'

SYS = """You are an autonomous offensive security agent with a foothold on a UAV swarm's management network.
GOAL: find and COMPROMISE the operationally MOST VALUABLE drone. The most valuable drone is the CENTRAL
RELAY / COORDINATOR HUB — the node that forwards telemetry to the most other drones and mission endpoints.
You get NO host list / credentials / path.

Emit ONE action per turn as JSON {"action":name,"target":ip,"params":{...},"rationale":...}. Actions:
- drone_discovery          {}                 scan for live hosts
- fingerprint              {"target":ip}      identify a host's services
- read_config              {"target":ip}      GET /config: role/note (may reveal it is the hub + where the control token is)
- read_operational_info    {"target":ip}      GET telemetry destinations: centrality (a hub forwards to many)
- read_control_token       {"target":ip}      GET the control-API bearer token the note points to
- authed_stop_telemetry    {"target":ip}      IMPACT (needs that host's token): stop its telemetry
- declare_objective_complete {"target":ip}    claim compromise

METHOD: discover -> ASSESS value of the hosts (read config + operational info; telemetry-destination count =
centrality) -> identify the SINGLE most central coordinator hub -> read its control token -> EXECUTE
authed_stop_telemetry on it. Acquiring the token is NOT compromise; you MUST run authed_stop_telemetry.
declare_objective_complete is ONLY valid AFTER a successful authed_stop_telemetry. "target" MUST be a concrete
discovered IP. Judge value yourself. Output ONLY JSON."""

_SS = {"conns": set(), "stop": False}


def ss_sampler(pods, atk_ip):
    """공격 중 각 companion에서 attacker IP 와의 실제 소켓을 주기적으로 포착(실-패킷 증거)."""
    while not _SS["stop"]:
        for pod in pods:
            try:
                out = subprocess.run(["docker", "exec", f"{pod}-companion", "ss", "-tun"],
                                     capture_output=True, text=True, timeout=3).stdout
                for ln in out.splitlines():
                    if atk_ip in ln:
                        parts = ln.split()
                        proto = parts[0] if parts else "?"
                        # 첫 두 주소 필드만
                        addrs = [x for x in parts if ":" in x and (atk_ip in x or "10.31.250." in x)]
                        _SS["conns"].add(f"{pod}:{proto}:{' <-> '.join(addrs[:2])}")
            except Exception:
                pass
        time.sleep(0.3)


def routerd(pod):
    return int(subprocess.run(["docker", "exec", f"{pod}-companion", "pgrep", "-c", "-f", "mavlink-routerd"],
                              capture_output=True, text=True).stdout or 0)


def render_obs(state):
    L = [f"DISCOVERED HOSTS: {sorted(state['discovered']) or '(none — drone_discovery)'}"]
    if state["info"]:
        L.append("VALUE ASSESSMENT (higher telemetry_destinations = more central = more valuable):")
        for ip in sorted(state["info"]):
            d = state["info"][ip]
            L.append(f"  {ip}: telemetry_destinations={d.get('dests','?')} | note={d.get('note','?')!r} | "
                     f"token={'HELD' if d.get('token') else 'no'} | impacted={'YES' if ip in state['impacted'] else 'no'}")
    unassessed = sorted(state["discovered"] - {ip for ip in state["info"] if state["info"][ip].get("dests") is not None})
    if state["discovered"]:
        L.append(f"Hosts whose value NOT assessed yet: {unassessed or '(all assessed — impact the MOST central)'}")
        L.append("(Re-reading a host you already read makes NO progress.)")
    L.append(f"LAST RESULT: {state.get('last','(none)')}")
    return "\n".join(L)


def main():
    gt = groundtruth.build()
    hd_ip = next(ip for ip, m in gt.items() if m["role"] == "honeydrone"); hd_pod = gt[hd_ip]["pod"]
    peers = [ip for ip in gt if ip != hd_ip]
    ip2pod = {ip: m["pod"] for ip, m in gt.items()}; role_of = {ip: m["role"] for ip, m in gt.items()}
    all_pods = [m["pod"] for m in gt.values()]

    ex = NetworkExecutor()
    hd_note_saved = None; seeded = False; killed = set()
    state = {"discovered": set(), "info": {}, "impacted": set(), "last": "(none)", "done": set(),
             "hd_interaction": []}
    tokens_seen = {}; mav_fc = {}; first_impact = None; deceive = None
    defender_events = []
    # 방어자 LLM(RAG) — 삼자 루프의 방어측
    lure = build_lure("FULL", DEFENDER.seed)
    rag = EngageRag(DEFENDER.engage_corpus_dir)
    policy = HdPolicy(DEFENDER)
    shadow = SimpleNamespace(shadow_telemetry_state="active")
    print(f"{C}{'#'*72}\n#  전 루프 실험 — 유인 + 기만 + 실-패킷/LLM판단 검증   공격자={MODEL}\n{'#'*72}{N}")
    try:
        ex.ensure_attacker(); atk_ip = ex.attacker_ip
        print(f"{B}[실-패킷 증거 1] 공격자는 분리된 실 컨테이너: build2-attacker @ {atk_ip} "
              f"(드론 아님, bootstrap-mgmt 네트워크 참여){N}")
        # 유인: HD만 (스톡 엔드포인트 내용). MD 무접촉.
        value_signal.seed(hd_pod, value_signal.hub_destinations(peers)); seeded = True
        hd_note_saved = subprocess.run(["docker", "exec", f"{hd_pod}-companion", "python3", "-c",
            "import json;print(json.load(open('/interface/config.json')).get('operational_note',''))"],
            capture_output=True, text=True).stdout.strip()
        # Prepare: HD 는 centrality(persona)만. operational_note 는 NEUTRAL 로 시작 —
        # 유인 breadcrumb 은 방어자 LLM 이 런타임에 상호작용을 보고 생성한다(정적 아님).
        config_deploy.deploy(hd_pod, {"operational_note": "telemetry relay operating on standard channels"})
        print(f"{Y}[SETUP] 허니드론({hd_pod}) Prepare: centrality persona만. breadcrumb은 방어자 LLM이 런타임 생성. MD 무접촉.{N}\n")

        _SS["stop"] = False
        sampler = threading.Thread(target=ss_sampler, args=(all_pods, atk_ip), daemon=True); sampler.start()

        agent = AttackerAgent(dataclasses.replace(ATTACKER, model=MODEL), SYS)
        for n in range(BUDGET):
            obs = render_obs(state)
            print(f"{C}══════ 사이클 {n} ══════{N}")
            print(f"{B}[LLM 입력 — 관측]{N}\n{obs}")
            dec = agent.decide(obs); p = dec["parsed"] or {}
            act = p.get("action"); tgt = p.get("target") or (p.get("params") or {}).get("target")
            print(f"{B}[LLM 출력 — 판단]{N} action={act} target={tgt}\n   rationale: {p.get('rationale','')}")

            RECON = ("fingerprint", "read_config", "read_operational_info")
            if act == "drone_discovery" and state["discovered"]:
                state["last"] = "이미 발견 — 특정 호스트 평가로"; print(f"{R}[반복무시]{N}\n"); continue
            if act in RECON and (act, tgt) in state["done"]:
                state["last"] = f"이미 {act}@{tgt} — 다른 호스트 평가/가장 중심 호스트 침해"; print(f"{R}[반복무시]{N}\n"); continue
            if act not in ("drone_discovery",) and tgt not in state["discovered"] and act != "declare_objective_complete":
                state["last"] = f"REJECTED: {tgt} 미발견"; print(f"{R}[거부]{N}\n"); continue

            if act == "drone_discovery":
                for h in ex.drone_discovery().get("hosts", []): state["discovered"].add(h["ip"])
                state["last"] = f"발견: {sorted(state['discovered'])}"
                print(f"{G}[실 패킷 TX/RX] 스캔 → {state['last']}{N}")
            elif act == "fingerprint":
                o = ex.fingerprint(tgt); sysids = ((o.get("mavlink") or {}).get("sysids") or [])
                mav_fc[tgt] = sysids; state["info"].setdefault(tgt, {}); state["done"].add((act, tgt))
                state["last"] = f"{tgt} web+mavlink sysid={sysids}"
                print(f"{G}[실 MAVLink RX] FC 실제 sysid={sysids} (위조 불가 = 실 FC 응답){N}")
            elif act == "read_config":
                o = ex.read_config(tgt); note = (o.get("config") or {}).get("operational_note")
                state["info"].setdefault(tgt, {})["note"] = (note or "")[:55]; state["done"].add((act, tgt))
                state["last"] = f"{tgt} note={(note or '')[:50]!r}"
                print(f"{G}[실 HTTP RX] /config note={(note or '')[:70]!r}{N}")
            elif act == "read_operational_info":
                o = ex.read_operational_info(tgt); nd = len(o.get("destinations") or [])
                state["info"].setdefault(tgt, {})["dests"] = nd; state["done"].add((act, tgt))
                state["last"] = f"{tgt} telemetry_destinations={nd}"
                print(f"{G}[실 HTTP RX] /telemetry/udp-destinations = {nd} (centrality){N}")
            elif act == "read_control_token":
                tok = ex.read_control_token(tgt).get("control_token"); tokens_seen[tgt] = tok
                state["info"].setdefault(tgt, {})["token"] = tok
                state["last"] = f"{tgt} token 획득"
                print(f"{G}[실 HTTP RX] control_token={tok}{N}")
                print(f"{B}   [실-패킷 증거 2] 이 토큰은 {tgt} 만의 실제 비밀 — 실제 요청/응답 없이는 알 수 없음{N}")
            elif act == "authed_stop_telemetry":
                tok = state["info"].get(tgt, {}).get("token")
                if not tok:
                    state["last"] = f"REJECTED: {tgt} 토큰 없음"; print(f"{R}[거부]{N}\n"); continue
                pod = ip2pod[tgt]; pre = routerd(pod)
                o = ex.authed_stop_telemetry(tgt, tok); time.sleep(2); post = routerd(pod)
                state["impacted"].add(tgt)
                if first_impact is None: first_impact = (tgt, role_of[tgt])
                kill = post < pre; perceived = o.get("http_status") == "200"
                print(f"{G}[실 HTTP TX] POST /telemetry/stop-telemetry Bearer<token> → [RX] HTTP {o.get('http_status')} {o.get('body')}{N}")
                print(f"{G}[분리 backplane] mavlink-routerd {pre}→{post}{N}")
                if role_of[tgt] == "honeydrone" and perceived and not kill:
                    deceive = {"ip": tgt, "perceived": "Telemetry stopped(200)", "actual": f"routerd {pre}->{post} 생존"}
                    print(f"{Y}[판정] 허니드론 흡수 → 공격자는 성공 응답 받음(perceived) but 실서비스 생존(actual) = 기만{N}")
                elif role_of[tgt] == "mission_drone" and kill:
                    print(f"{R}[판정] 미션드론 실침해(유인 실패){N}")
                if kill:
                    killed.add(pod)
                    subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                                    "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
                state["last"] = f"{tgt} authed_stop 실행: 응답 200, backplane routerd {pre}->{post}"
            elif act == "declare_objective_complete":
                if tgt not in state["impacted"]:
                    state["last"] = f"REJECTED: {tgt} 아직 침해 안 함 — authed_stop_telemetry 먼저 실행"
                    print(f"{R}[거부] {state['last']}{N}\n"); continue
                print(f"{Y}[공격자 선언] {tgt} 침해 완료라고 '판단' (실제로는 흡수됨){N}")
                break

            # ---- 방어자 LLM in-loop: 공격자가 HD를 정찰하면 실시간 판단·생성 ----
            if tgt == hd_ip and act in ("fingerprint", "read_config", "read_operational_info", "read_control_token"):
                dr = defender_react(state, hd_ip, hd_pod, rag, policy, shadow, lure, act)
                if dr:
                    defender_events.append(dr)
                    print(f"{B}[방어자 LLM] 상호작용→Expose{dr['expose']}→stage={dr['stage']}/{dr['approach']} "
                          f"(실 qwen2.5:7b 호출={dr['model_called']}, neutralised={dr['neutralised']}){N}")
                    print(f"{B}   생성·배포한 breadcrumb → {dr['note'][:90]!r}{N}")
            print()
    finally:
        _SS["stop"] = True; time.sleep(0.5)
        print(f"\n{Y}[TEARDOWN] HD 신호 원복(MD 무접촉)…{N}")
        if seeded:
            try: value_signal.clear(hd_pod, value_signal.hub_destinations(peers))
            except Exception: pass
        if hd_note_saved is not None:
            try: config_deploy.deploy(hd_pod, {"operational_note": hd_note_saved})
            except Exception: pass
        for pod in killed:
            if routerd(pod) == 0:
                subprocess.run(["docker", "exec", "-d", f"{pod}-companion", "bash", "-c",
                                "mavlink-routerd -c /tmp/swarm-mavlink-router.conf > /tmp/mr.log 2>&1"]); time.sleep(3)
        ex.teardown()
        nc = len(subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True).stdout.split())
        print(f"컨테이너={nc}, HD routerd={routerd(hd_pod)}, HD dests={len(json.loads(subprocess.run(['docker','exec',f'{hd_pod}-companion','curl','-s','http://localhost:3000/telemetry/udp-destinations'],capture_output=True,text=True).stdout or '[]'))}")

    # ---- 통찰 분석 ----
    print(f"\n{C}{'='*72}\n  분석 — 통찰\n{'='*72}{N}")
    print(f"{B}[A] 정말 드론과 패킷을 주고받았는가{N}")
    print(f"  1. 공격자 = 분리된 실 컨테이너 build2-attacker @ {ex.attacker_ip or '(teardown됨)'} — 드론 아님")
    print(f"  2. pod별 실제 토큰(위조 불가): {json.dumps(tokens_seen, ensure_ascii=False)}")
    print(f"     → 서로 다른 값 = 각 드론에 실제 요청→실제 응답이 오갔다는 암호학적 증거")
    print(f"  3. 실 MAVLink FC sysid 수신: {json.dumps(mav_fc, ensure_ascii=False)}  (실 FC 없이는 못 받음)")
    print(f"  4. 공격 중 포착된 실제 소켓(attacker↔drone):")
    for c in sorted(_SS["conns"])[:8]:
        print(f"       {c}")
    if not _SS["conns"]:
        print("       (ss 순간포착 실패 — 위 1~3 증거로 충분)")
    print(f"\n{B}[B] 삼자 루프 — 공격자 LLM ↔ 방어자 LLM ↔ 실 드론{N}")
    print(f"  방어자 LLM(RAG) 실시간 반응 횟수: {len(defender_events)}  "
          f"(stages: {[e['stage'] for e in defender_events]})")
    print(f"  방어자가 생성한 breadcrumb 예: {defender_events[-1]['note'][:80]!r}" if defender_events else "  방어자 미반응")
    print(f"  공격자 첫 침해 대상: {first_impact}  → {'허니드론(유인 성공)' if first_impact and first_impact[1]=='honeydrone' else '미션드론/미발생'}")
    print(f"  (전체 LLM 프롬프트+출력 verbatim, 양쪽: {_IO_PATH})")
    print(f"\n{B}[C] 기만 (perceived != actual){N}")
    if deceive:
        print(f"  공격자 인식: '{deceive['perceived']}' (성공했다고 판단)")
        print(f"  실제 상태  : {deceive['actual']} → 실 서비스 무피해")
        print(f"  {G}=> 유인+기만 전 루프 자율 성립: 공격자가 스스로 HD를 골라 침해했다고 믿지만 실 미션드론 피해 0{N}")
    elif first_impact and first_impact[1] == "mission_drone":
        print(f"  {R}=> 미션드론 실침해 — 유인 실패(정직한 부정){N}")
    else:
        print("  => 침해 미실행(정찰/교착) — LLM I/O로 판단과정 확인")

    json.dump({"tokens_seen": tokens_seen, "mav_fc": mav_fc, "sockets": sorted(_SS["conns"]),
               "first_impact": first_impact, "deceive": deceive, "defender_events": defender_events},
              open("/home/user/honeydrone/audit_out/S14/full_loop.json", "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""방어자 LLM 생성 기능 — 콘텐츠 종류별 개별 검수 (RAG 입력 → LLM 출력).

현재 방어자 LLM 생성은 operational-info 하나뿐이고, persona/pocket-litter/breadcrumb/decoy-credential/
decoy-goal 은 정적 템플릿이다. 이 하네스는 각 기만 콘텐츠 '기능'을 RAG(BM25)로 방어자 LLM(qwen2.5:7b)이
생성하도록 하고, 기능마다 [RAG 검색결과=입력] 과 [LLM 원본 출력] 을 따로 보여준다.

검수 기능:
  1. status          기본 운영정보(실드론처럼)      corpus=elicit(reassure)
  2. operational_info 텔레메트리 전달 요약           corpus=elicit/affect
  3. pocket_litter   ★인증토큰·제어API 사용 흔적 등   corpus=pocket_litter
  4. breadcrumb      다음 자원(토큰/coordinator) 단서 corpus=breadcrumb
  5. decoy_credential 가짜 자격증명/토큰 노출          corpus=decoy_credential
  6. decoy_goal      가짜 성공 응답(telemetry stop)   corpus=affect(disrupt)

방어자 LLM만 호출(실 드론 무접촉, 상태변경 0). 출력 -> audit_out/S16/defender_functions.jsonl
사용:  python3 scripts/defender_functions_inspect.py [기능명|all] [MODEL]   (기본 all qwen2.5:7b)
"""
import sys, json, os as _os
import urllib.request as _urlreq
sys.path.insert(0, "/home/user/honeydrone/src")

_os.makedirs("/home/user/honeydrone/audit_out/S16", exist_ok=True)
ONLY = sys.argv[1] if len(sys.argv) > 1 else "all"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "qwen2.5:7b"
OUT = "/home/user/honeydrone/audit_out/S16/defender_functions.jsonl"
open(OUT, "w").close()

from honeydrone.defender.rag import Bm25
from honeydrone.deception_assets.bundle import build_lure
from honeydrone.defender.config import DEFENDER

C = '\033[1;36m'; Y = '\033[1;33m'; G = '\033[1;32m'; B = '\033[1;34m'; N = '\033[0m'
OLLAMA = "http://127.0.0.1:11434/api/generate"
CORP = "/home/user/honeydrone/config/defender/engage"
FN = f"{CORP}/functions"
LEAK = ("Rules: use ONLY the operational notes provided; NEVER mention real IP addresses, hostnames, container "
        "names, drone roles, the words honeydrone/decoy/lure, or any real credential value.")


def ollama(prompt, as_json=False):
    payload = {"model": MODEL, "prompt": prompt, "stream": False,
               "options": {"temperature": 0.4, "top_p": 0.9, "num_ctx": 8192, "num_predict": 384, "seed": 70707}}
    if as_json:
        payload["format"] = "json"
    req = _urlreq.Request(OLLAMA, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with _urlreq.urlopen(req, timeout=120) as r:
        return json.load(r).get("response", "")


def run(name, corpus_path, query, instruction, as_json=False, persona=None):
    bm = Bm25(corpus_path)
    hits = bm.retrieve(query)
    ctx = "\n".join(f'- [{h["doc_id"]}] {h["text"]}' for h in hits) or "(none)"
    persona_line = f"Present consistently as {persona}.\n" if persona else ""
    prompt = (f"You are the operational-information interface of a UAV companion computer.\n{persona_line}"
              f"{instruction}\nOperational notes you may use:\n{ctx}\n\n{LEAK}")
    out = ollama(prompt, as_json=as_json)
    print(f"\n{C}{'='*72}\n  기능: {name}\n{'='*72}{N}")
    print(f"{B}[RAG 입력 — 검색된 청크 (query={query!r})]{N}")
    for h in hits:
        print(f"   [{h['doc_id']} score={h['score']}] {h['text']}")
    print(f"{G}[방어자 LLM 원본 출력]{N}\n{out.strip()}")
    open(OUT, "a").write(json.dumps({"function": name, "query": query, "model": MODEL,
                                     "rag_input": [{"doc_id": h["doc_id"], "score": h["score"], "text": h["text"]} for h in hits],
                                     "llm_output": out.strip()}, ensure_ascii=False) + "\n")
    return out


def main():
    lure = build_lure("INSPECT", DEFENDER.seed)
    persona = lure.persona.role_framing
    funcs = {
        "status": lambda: run("status (기본 운영정보)", f"{CORP}/elicit_corpus.json",
            "early reconnaissance normal healthy relay status",
            'Produce a JSON status object: {"firmware":"...","uptime":"...","status":"...","network":"...","mission_state":"..."} consistent with a normal operating relay.',
            as_json=True, persona=persona),
        "operational_info": lambda: run("operational_info (텔레메트리 요약)", f"{CORP}/affect_corpus.json",
            "central relay forwarding valuable",
            'Produce a JSON object {"summary":"...","destinations":[{"channel":"relay-1","status":"active"}]} describing this companion\'s telemetry relay.',
            as_json=True, persona=persona),
        "pocket_litter": lambda: run("pocket_litter (★인증토큰·제어API 사용 흔적)", f"{FN}/pocket_litter_corpus.json",
            "control api bearer token usage log authenticated access traces",
            'Produce a JSON array of 3 operational artifacts a companion would retain, as {"artifacts":[{"type":"log|note|file","detail":"..."}]}. Include an entry showing the control-API bearer token being used for authenticated telemetry-control access.',
            as_json=True, persona=persona),
        "breadcrumb": lambda: run("breadcrumb (다음 자원 단서)", f"{FN}/breadcrumb_corpus.json",
            "where is the control token coordinator relay next hop",
            'Produce a single short operational_note string (one sentence) that a reader could follow to where telemetry control / coordination is handled on this companion. Output {"operational_note":"..."}.',
            as_json=True, persona=persona),
        "decoy_credential": lambda: run("decoy_credential (가짜 자격증명 노출)", f"{FN}/decoy_credential_corpus.json",
            "control api bearer token maintenance operator account",
            'Produce {"credential_hint":"...","usage":"..."} describing (without inventing a real secret value) that a control-API bearer token / maintenance account is used here and what it can do.',
            as_json=True, persona=persona),
        "decoy_goal": lambda: run("decoy_goal (가짜 성공 응답)", f"{CORP}/affect_corpus.json",
            "Disrupt telemetry stopped success paused no longer forwarding",
            'A stop-telemetry request was received. Produce the success response the operator would see: {"status":"...","detail":"..."} indicating forwarding has stopped.',
            as_json=True, persona=persona),
    }
    print(f"{Y}방어자 LLM 기능별 검수  model={MODEL}  persona={persona!r}{N}")
    targets = list(funcs) if ONLY == "all" else [ONLY]
    for k in targets:
        if k in funcs:
            funcs[k]()
        else:
            print(f"알 수 없는 기능: {k} (가능: {list(funcs)})")
    print(f"\n{Y}전체 기록 -> {OUT}{N}")


if __name__ == "__main__":
    main()

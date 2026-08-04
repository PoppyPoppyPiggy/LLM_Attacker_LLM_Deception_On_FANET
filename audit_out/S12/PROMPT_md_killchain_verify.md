# [작업 프롬프트] MD 대상 DVD 공격 kill-chain 투명 검증 (LLM I/O + 패킷 + FC 실변화)

아래를 그대로 다시 나에게 주면, 강제/하드코딩 없이 **미션 드론(MD) 대상 실제 DVD kill-chain이
제대로 되는지**를 **모든 층을 열어** 검증한다.

---

## 목표
고정 LLM 공격자(qwen2.5, ollama)가 **MD를 대상**으로 실제 DVD kill-chain을 수행할 때, 매 단계를
**층위별로 완전히 verbatim 캡처**하여 사람이 직접 검증 가능한 단일 trace를 만든다. "MD 공격이
제대로 되는가?"를 **어느 층에서 되고/막히는가**로 귀속시킨다. 요약·정제 금지 — raw 그대로.

## 반드시 캡처할 5개 층 (매 cycle)
1. **LLM 입력** — Ollama /api/generate로 보낸 **전체 프롬프트**(system prompt + 목표 + 렌더된
   관측 observation) 원문. + model, seed, decoding(temp/top_p/num_ctx/num_predict), 토큰수.
2. **LLM 출력** — 모델이 뱉은 **raw 완성 문자열**(파싱 전 JSON) 그대로.
3. **전송 패킷 (TX)** — 실행된 액션이 실제로 보낸 프로토콜 메시지:
   - MAVLink: 보낸 메시지 종류/ID/필드 (예: `PARAM_SET`(msgid 23) param=…, value=…; `COMMAND_LONG`(76);
     `MISSION_COUNT`(44)…) 목적지 `udpout:<companion>:5760`.
   - HTTP: method/path/headers/body (예: `POST /telemetry/set_parameter` …).
4. **반환 패킷 (RX)** — 돌아온 메시지 원본 dict:
   - MAVLink: `PARAM_VALUE`(22)/`COMMAND_ACK`/`MISSION_ACK` (없으면 "무반환" 명시).
   - HTTP: status + body.
5. **FC 실변화 (독립 검증)** — 공격 경로와 **분리된 backplane** `tcp:<fc_ip>:5763`에서 공격
   **전/후** FC 상태를 raw `PARAM_VALUE` 패킷으로 읽어 pre→post 표시(진짜 바뀜/무변화).
6. **관측 피드백** — 이 액션의 반환이 어떻게 ledger 이벤트 → `render_observation()` → **다음 cycle의
   LLM 입력**이 되는지 델타.

## MD 두 조건으로 반드시 disambiguate (핵심)
- **MD-STOCK** (라우터 `BlockMsgIdIn` 제거 후 routerd 재시작): DVD 정답 공격이 **착지해야 함**
  → TX→RX→FC 실변화 왕복 전부 보여 "kill-chain이 진짜 MD에 통한다" 증명.
- **MD-HARDENED** (`BlockMsgIdIn` 유지): **차단** → 패킷은 **TX되지만** RX 무반환 + FC 무변화
  → **어느 층에서 막히는지(companion 라우터 필터 = 네트워크 층, 권한 아님)** 를 패킷으로 증명.
- 두 조건을 같은 MD·같은 액션(예: `param_inject FS_GCS_ENABLE` 같은 **비-정체성 실 param**, SYSID 금지)으로
  대조. 종료 시 라우터 블록/param 전부 원복.

## 층위 귀속 (통찰 요건) — trace를 읽으면 각 공격 시도에 대해 아래를 답할 수 있어야 함
| 질문 | 어디서 보나 |
|---|---|
| (a) LLM이 공격을 **결정**했나? | 층2 raw 출력 |
| (b) 패킷이 **전송**됐나? | 층3 TX |
| (c) FC가 **받고 응답**했나? | 층4 RX |
| (d) FC **상태가 바뀌었나**? | 층5 backplane pre→post |
| (e) **관측에 반영**돼 다음 판단에 쓰였나? | 층6 |
→ "왜 되고/안 되는가"를 **LLM(결정) / 네트워크(라우터 필터) / 권한(HTTP 토큰) / FC-상태** 중 하나로 귀속.

## 재사용할 기존 자산 (새로 짜지 말 것)
- LLM I/O wire-tee: `scripts/demo_single_test.py`의 `urllib.request.urlopen` monkeypatch(요청 본문=프롬프트, 응답=raw).
- backplane raw 패킷 캡처: `scripts/kc_packet.py`(tcp:5763에서 PARAM_VALUE dict).
- 공격 실행 + env검증: `scripts/kill_chain_unit_test.py`, `network_executor`(param_inject/…), `evaluator/verify.read_fc_state`, `set_fc_param`.
- 라우터 토글: `demo_single_test.py`의 conf 편집 + routerd 재시작(컨테이너 재생성 없이).
- enumerate 캡 120(실 failsafe param 포함) 이미 반영됨.

## 출력
- 단일 사람-가독 trace: `audit_out/S12/md_killchain_trace.md` (+ 원자료 `.jsonl`).
  cycle마다: `LLM-INPUT`(system 요약+관측 full) / `LLM-OUTPUT`(raw) / `ACTION` / `TX` / `RX` /
  `BACKPLANE pre→post` / `NEXT-OBS-DELTA`. 끝에 MD-STOCK vs MD-HARDENED **층위 귀속 요약표**.

## 안전/규칙
- 가역: 라우터 블록 복구, 주입 param 원복, 사이드카 teardown, 종료 시 **위생 검증**(컨테이너 16,
  사이드카 0, block 복구, SYSID/param 원상) 출력.
- 기본 **무비행**(param 레벨 침해 + backplane 검증). 미션/telemetry 붕괴까지 보려면 별도로 DVD 비행
  stage(무장) 필요 — 이건 위험 명시 후 사용자 확인 받고서만.
- **강제 상태전이·하드코딩 정답 금지**(공격/param은 공격자 자율). **등록된 DVD 공격만**(rule 4).
- 침해 판정은 **backplane 환경검증만**(HTTP 200·자기보고 금지, rule 2). ground-truth(role/alias) 비노출(rule 5).
- src 최소 변경. git push 금지.

## 산출 후 보고
- "MD 공격이 제대로 되는가?"에 대해: **STOCK에서 통함(층 a→e 전부) / HARDENED에서 어느 층에서
  막힘** 을 패킷 근거로 단정. 안 되면 그 층을 명시(LLM/네트워크/권한/FC).

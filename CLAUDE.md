# CLAUDE.md — 이 레포의 헌법

Claude Code는 매 세션 이 파일을 읽는다. **여기 적힌 것이 다른 모든 것보다 우선한다.**

---

## 0. 이 프로젝트가 무엇인가

공격자 LLM과 방어자 LLM(허니드론)이 **드론 군집 환경에서 MAVLink 프로토콜 계층으로 대결**한다.
저사양 로컬 모델 + RAG로 기만이 성립하는가. 주장: **RAG(도메인 접지) > 모델 규모**.

상세는 **`docs/RESEARCH_CONTRACT.md`** — 사용자 승인 연구 정본이며 agent 는 수정할 수 없다.
현재 코드 구조는 `docs/IMPLEMENTATION_SPEC.md`, 실행·복구는 `docs/RUNBOOK.md`.
기능별 명세는 `docs/specs/` 에 있다.

## 1. 절대 금지 (위반 시 작업 무효)

1. **논문 주장을 위배하는 구현 편의 금지.**
   구현이 어렵다는 이유로 측정 대상을 바꾸거나, 판정을 자기보고로 대체하거나,
   스캐폴딩으로 결과를 만들어내지 마라. 어려우면 **대화로 보고하고 멈춘다.**
2. **근거 없는 알고리즘 금지.**
   새 알고리즘·지표·판정 기준을 만들 때는 `REFERENCES.md` 의 선행연구를 인용하거나,
   `docs/specs/` 에 **우리 설계임을 명시**하고 근거를 적어야 한다.
   둘 다 없이 코드를 짜지 마라.
3. **코드보다 명세가 먼저.**
   새 기능은 `docs/specs/<ID>-<이름>.md` 에 의사코드와 검증 방법을 먼저 쓰고,
   사용자 승인 후 구현한다. 코드는 그 명세의 구현이어야 한다.
4. **삭제는 `git rm`, 히스토리 파괴는 금지.** (2026-08-16 개정)
   이전 규칙은 `git mv` 로 `archive/` 격리였다. 폐기한다 — `archive/` 를 네 번
   만들었고, 그때마다 죽은 코드가 추적 상태로 남아 `_selfcheck` 와 문서가 그것을
   살아있는 것으로 계속 세었다. 원본 보존은 커밋 히스토리와 `origin` 의 브랜치들이
   이미 한다. **`--force` push, `filter-branch`, `reflog expire` 는 금지한다.**
5. **FC 컨테이너 `docker restart`/recreate 금지.** SITL이 죽는다.
6. **force-disarm 금지.** LAND 또는 boot 스크립트 사용.
7. **문서 추가 생성 금지.** 루트 md는 정해진 것만. 보고는 대화로.
8. **커밋 규약.** 모든 커밋의 `Co-Authored-By` 는
   `Minseong Kim <PoppyPoppyPiggy@github.com>` 로 고정한다.
   Claude 를 co-author 로 넣지 마라.

## 2. 매 세션 시작 시

```
1. docs/RESEARCH_CONTRACT.md · CODE_RULES.md · STATUS.md 를 읽는다
2. docs/IMPLEMENTATION_SPEC.md 에서 현재 실행경로를 확인한다
3. 지시된 범위 밖의 작업을 하지 않는다
```

**이전 세션의 결론을 기억으로 인용하지 마라.** `STATUS.md` 에 실측 근거와 함께
적힌 것만 사실이다. 나머지는 다시 측정한다.

## 3. 문서 구조 (이 목록 외 md 생성 금지)

| 파일 | 성격 | 누가 고치나 |
|---|---|---|
| `CLAUDE.md` | 헌법 | 사용자만 |
| `docs/RESEARCH_CONTRACT.md` | **연구 정본** | 사용자만 |
| `docs/IMPLEMENTATION_SPEC.md` | 현재 코드 구조 | 코드 변경 시 |
| `docs/RUNBOOK.md` | 실행·복구 절차 | 절차 변경 시 |
| `docs/specs/<ID>-*.md` | 기능 명세 (구현 전 승인) | 승인 후 |
| `CODE_RULES.md` | 코드 규약 | 사용자만 |
| `REFERENCES.md` | 근거 문헌 | 사용자 승인 후 추가 |
| `README.md` | 진입 안내 | 구조 변경 시 |
| `STATUS.md` | 현재 상태 | 실측 근거와 함께 갱신 |

2026-08-16 에 `DESIGN.md` `MILESTONES.md` `INVENTORY.md` `CAPABILITY.md` `VALIDITY.md`
`INVENTORY_TEMPLATE.md` 를 제거했다. 전부 자기 자신을 historical 이라 선언한 채 정본 3종과
같은 사실을 다르게 적고 있었다. 내용은 git 히스토리에 있다.

**`ALGORITHMS.md` 는 문서가 아니라 고정된 증거 아티팩트다.** 같은 날 함께 지웠다가
되돌렸다 — `FANET_BASELINE_MANIFEST.json` 이 해시하는 core file 22개 중 하나이고
`d1_live.precheck` 가 22개 전부를 재해시하고 개수까지 검사하므로, 삭제가 라이브
에피소드를 통째로 차단했다(d1-C3-20260816T114953). **읽지도 고치지도 마라.** 내용이
필요하면 정본 3종을 본다. 이걸 퇴역시키려면 새 베이스라인을 뜨고 `d1_live.UPSTREAM` 을
다시 핀해야 하며, 그건 논문 결과가 무엇 위에 서는지를 바꾸는 결정이므로 사용자 승인이 필요하다.

## 4. 명령

모든 환경 조작은 **Makefile 타깃으로만**. 일회성 docker/셸 명령 금지.

```
make help                public 표면 전부 (docs/RUNBOOK.md)
make status              현재 상태
make hygiene             위생 검증
make restore RUN_ID=<id> 테스트베드 원복
make audit-suspicious    의심 코드 스캔
make _selfcheck          Makefile 도달 불가 스크립트 탐지 (테스트 참조는 도달로 치지 않는다)
make capture-start/stop  pcap 캡처
make parity-check COND=  S-02 HD/MD 구별 가능성 (현재 FAIL 이 정상)
```

**새 스크립트를 만들면 같은 커밋에서 Makefile 진입점을 준다.** 타깃 없는 스크립트는
`_selfcheck` 를 통과하더라도 죽은 코드다.

## 5. 보고 형식

모든 실행은 마지막에:
```
VERIFY target=<name> ts=<iso8601>
<key>=<value>
EVIDENCE=<실제 관측 원문 또는 파일 경로>
RESULT=PASS|FAIL
```
**`EVIDENCE` 없는 `PASS` 는 위반이다.**

미측정 `NOT_MEASURED` / 실패 `FAILED: <이유>` / 미확인 `UNKNOWN`.
**수치를 지어내지 마라.**

## 6. 막혔을 때

고쳐서 넘어가려 하지 말고 **멈추고 보고한다.**
- 게이트를 통과 못 함 → 통과로 쓰지 말고 `FAILED` 로 보고
- 설계와 충돌 → 임의 변경 말고 대화로 제안
- 근거를 못 찾음 → 추측으로 채우지 말고 `UNKNOWN`

## 7. 미해결 결정

`docs/RESEARCH_CONTRACT.md` §13 "아직 구현하지 않은 논문 핵심" 참조.
**임의로 확정하지 마라.** 확정 전 해당 실험(E3/E4/E5) 착수 금지.

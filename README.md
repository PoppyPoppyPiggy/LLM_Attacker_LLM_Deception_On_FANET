# LLM Attacker vs LLM Deception on a FANET

공격자 LLM 과 방어자 LLM(허니드론)이 **드론 군집의 MAVLink 프로토콜 계층**에서 대결한다.
저사양 로컬 모델 + RAG 로 기만이 성립하는가. 주장: **RAG(도메인 접지) > 모델 규모**.

테스트베드: GCS 1 + Mission Drone 4 + HoneyDrone 1, 각 노드는 FC + Companion.
FANET 은 `mac80211_hwsim` + `wmediumd` + `OLSR` 위의 실제 무선 평면이고, 공격·기만
트래픽은 그 위 MAVLink 경로를 실제로 통과한다.

## 문서

| 문서 | 성격 | 누가 고치나 |
|---|---|---|
| [`docs/RESEARCH_CONTRACT.md`](docs/RESEARCH_CONTRACT.md) | **연구 정본.** 시스템·공격자·방어자·조건·RQ·범위 | **사용자만** |
| [`docs/IMPLEMENTATION_SPEC.md`](docs/IMPLEMENTATION_SPEC.md) | 현재 코드 구조 | 코드가 바뀌면 |
| [`docs/RUNBOOK.md`](docs/RUNBOOK.md) | 실행·복구 명령 | 절차가 바뀌면 |
| [`CODE_RULES.md`](CODE_RULES.md) | 코드 규약 | 사용자만 |
| [`REFERENCES.md`](REFERENCES.md) | 근거 문헌 | 사용자 승인 후 |
| [`CLAUDE.md`](CLAUDE.md) | agent 작업 규칙 | 사용자만 |

| [`STATUS.md`](STATUS.md) | 현재 상태 — 실측 근거와 함께만 | 측정 후 |
| [`docs/specs/`](docs/specs) | 기능별 명세 (S-01·S-01A·S-02·D-00) | 구현 전 |

`DESIGN.md` · `MILESTONES.md` · `INVENTORY.md` · `CAPABILITY.md` · `VALIDITY.md` 는
2026-08-16 에 제거했다. 다섯 개 모두 자기 자신을 historical 이라 선언한 채 정본과 다른
사실을 적고 있었다. 내용이 필요하면 git 히스토리에 그대로 있다.

`ALGORITHMS.md` 는 **문서가 아니라 FANET 베이스라인이 해시하는 증거 아티팩트다.**
읽거나 고치지 마라 — `STATUS.md` §9 참조.

## 시작

```bash
make help                       # public 표면 전부
make status
make fanet-bootstrap RUN_ID=<id>
```

실험 결과는 Markdown 으로 생성하지 않는다 — JSON · JSONL · manifest · pcap · tlog 뿐이다.

## 지금 확보된 것

`orchestrator-assigned single-HD mechanism test`. 방어자가 실제 공격자 행동과 Engage 근거로
기존 기만 자산을 골라 실제 MAVLink surface 에 올렸고, 공격자가 2-hop FANET 에서 그것을
관측해 다음 판단에 사용했다(N=1). 자율 표적선택 · C0~C3 live 비교 · 군집 임무 생존성은
**아직 확보되지 않았다**(`RESEARCH_CONTRACT.md` §8).

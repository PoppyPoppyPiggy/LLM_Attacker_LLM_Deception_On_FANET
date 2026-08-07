# VALIDITY — 테스트베드 타당성 기준과 현황

**목적**: "왜 이 테스트베드의 결과를 믿을 수 있는가"에 문헌 기준으로 답한다.
타당성 기준을 임의로 만들지 않고, 보안 테스트베드 문헌의 표준 속성을 그대로 쓴다.

이 문서는 논문의 **Testbed Validity** 절과 **Threats to Validity** 절의 재료다.

⚠️ 이 문서 추가로 루트 md가 11개가 된다. `CLAUDE.md` 문서 목록과 `MILESTONES.md` G0-3을
갱신할 것.

---

# 1. 문헌 기준 (임의 정의 금지)

## 1-1. 테스트베드 속성

**Gotham Testbed** (arXiv 2207.13981) — IoT 보안 테스트베드, 재현성 중심
문헌 요구사항을 5속성으로 분류: **fidelity · heterogeneity · scalability ·
reproducibility · measurability**
- fidelity: 구성요소의 하드웨어·소프트웨어를 충분한 수준으로 재현
- measurability: 테스트베드에서 유의미한 데이터를 추출하는 능력과 용이성

**BYOT-CPS** (arXiv 2605.23059) — 하이브리드 CPS 테스트베드
6요구: **fidelity · heterogeneity · scalability · reproducibility · extensibility ·
independence**
- **node fidelity**: 행위적 추상화가 아니라 **진짜 OS·펌웨어·서비스**를 쓸 것
- 순수 시뮬레이션은 펌웨어 고유 행위·벤더 구현 취약점을 재현하지 못한다

**Design Considerations for Credible Security Testbeds** (arXiv 1911.01471) — ICS 체계적 연구
fidelity(최우선) → scalability/extensibility → flexibility → repeatability → modularity →
measurability → cost-effectiveness → **safe execution/isolation** → diversity → usability
- fidelity = 보안 시뮬레이션 예측과 실세계 관측의 상관 정도
- **이 특성들을 최대한 입증하는 것이 결과 수용의 신뢰를 만든다**

**NetSecBed** (arXiv 2604.04121) — 컨테이너 네이티브, 우리와 가장 가까움
컨테이너 네이티브 구조 + **통합 pcap/로그 수집** + **observability by design**
→ 반복 실험, 통제된 비교 평가, 높은 external validity

**ICSSIM** (Computers in Industry, 2023) — Docker 기반 재현성
동일 복제 셋업에서 동일 결과. Docker가 재현 가능한 테스트베드의 기반.

## 1-2. 실험 타당성 3분류 (Perry et al. / Wohlin et al.)

| 종류 | 정의 |
|---|---|
| **Construct validity** | 측정하려는 개념을 실제로 측정하는가 (방법론 오류) |
| **Internal validity** | 독립변수와 결과의 인과관계가 제대로 확립되는가 |
| **External validity** | 결과를 일반화할 수 있는가 |

---

# 2. 우리 테스트베드 채점

각 속성에 **현재 증거** / **한계** / **보강 항목**을 적는다.
증거는 실측 근거가 있는 것만. 없으면 `NOT_VERIFIED`.

## 2-1. Fidelity — 강함

| 층위 | 증거 | 상태 |
|---|---|---|
| Node fidelity | 진짜 ArduPilot SITL, 진짜 companion 서비스, upstream DVD 핀(`d757a31`) + `UPSTREAM_SHA256SUMS` + `PATCH_MANIFEST.yaml` | 확보 |
| Protocol fidelity | 진짜 MAVLink 프레임, 평문(REFERENCES A-2), 진짜 mavlink-router | 확보 |
| Network fidelity | **실제 IP 홉** (논리적 포워딩 아님). 2홉 실측 TTL 63, 반례(엣지 `ip_forward=0` → 내부 TIMEOUT)로 경유 증명 | M1 확보 |
| Compromise fidelity | 침해 판정이 자기보고가 아니라 backplane 실측 | 확보 |

**L3 따름정리 — FC↔companion 은 네트워크가 아니다 (2026-08-07 실측)**

upstream DVD 의 MAVLink 경로를 코드로 따라가면:
```
arducopter --serial0--> /dev/ttyACM0(pty) --socat--> /sockets/socket.sock  ← 유닉스 소켓
                                                     (docker 공유 볼륨)
                                          --socat--> /dev/ttyUSB0(pty)
                                        mavlink-routerd --> TCP :5760   ← 네트워크 시작점
```

**(a) 논문 서술 정확성**: 네트워크에 나타나는 MAVLink 는 companion 이후뿐이다. 따라서 M8 의
PDR·지연·link-broken 은 **companion↔companion / companion↔GCS 구간의 지표**이며,
"드론 간 통신"이라고 쓰면 FC 구간을 포함하는 것처럼 읽혀 **부정확하다.** FANET 은
컴패니언 컴퓨터들의 네트워크다. 무선 라디오도 FC 가 아니라 companion 에 붙는다.

**(b) fidelity 강점**: FC 격리가 **설정이 아니라 구조**다. 우리가 막은 것이 아니라 FC 의
MAVLink 가 애초에 어떤 네트워크 인터페이스에도 나타나지 않는다. 그리고 실기체에서도
FC↔companion 은 UART 시리얼이지 무선이 아니므로, 이 구조는 한계가 아니라 **node fidelity 가
높다는 근거**다(BYOT-CPS: 행위적 추상화가 아니라 진짜 OS·펌웨어·서비스).

> 본 테스트베드에서 무선 링크 동역학이 적용되는 구간은 컴패니언 컴퓨터 간 경로이며,
> 비행 제어기와 컴패니언 사이는 실기체와 동일하게 시리얼 링크로 유지된다. 따라서 네트워크
> 지표는 실제 UAV 에서 무선으로 구현되는 구간에 대해서만 산출된다.

**한계 (논문에 명시)**
- RF/무선 계층 없음. 물리 채널 모델 없음
- lite 모드 — Gazebo 없이 ArduPilot 내장 비행역학
- 비행 이동은 본 연구 범위 밖 (미션은 적재·열거 대상)

**강점 서술 (논문용)**
> 순수 시뮬레이션 테스트베드와 달리, 본 테스트베드는 실제 오토파일럿 소프트웨어와
> 실제 MAVLink 프로토콜 스택 위에서 동작하며, 공격의 성립 여부를 공격 경로와 분리된
> 채널에서 검증한다. 다중홉 또한 논리적 포워딩이 아닌 실제 IP 홉으로 구성되어,
> 홉 경유가 반례(엣지 포워딩 차단 시 도달 불가)로 증명된다.

## 2-2. Measurability — 강함 (우리 차별점)

| 항목 | 증거 |
|---|---|
| 검증 채널 분리 | backplane이 공격 경로와 분리 (`NO_ROUTE` 실측). **ground truth를 out-of-band로 측정** |
| 기계가독 검증 | 모든 실행이 `VERIFY` 블록 + `EVIDENCE` 출력 (CODE_RULES R3) |
| 패킷 수집 | pcap 탭 (M1 A-03) — NetSecBed의 "통합 pcap 수집" 선례 |
| 로그 | `logs/` 단일 경로, 타임스탬프, tee |

**이게 왜 강한가**: 대부분의 기만 연구는 공격자 응답(자기보고)이나 방어자 로그로 성패를
판정한다. 우리는 **공격자가 도달할 수 없는 채널에서 실제 상태를 확인**하므로
construct validity가 구조적으로 확보된다.

## 2-3. Reproducibility — 중간, 보강 필요

| 항목 | 증거 | 상태 |
|---|---|---|
| 컨테이너 기반 | Docker (ICSSIM 선례) | 확보 |
| upstream 고정 | 핀 + SHA256SUMS + 패치 매니페스트 | 확보 |
| 토폴로지 재현 | `config/topology.yaml` 단일 소스 + `net_baseline.json` + snapshot/restore | M1 확보 |
| pcap 캡처 이미지 | `dockerfiles/capture.Dockerfile` (`make capture-image`) — docker-commit 아닌 재현 빌드. (빌드 잔재 컨테이너 `alpine-tcpdump-build-1785915465` 는 가드로 rm 불가 — 기록만) | M1 확보 |
| 단일 진입점 | 모든 실행이 Makefile 타깃 (R2) | 확보 |
| 반복 실행 | 판정 전 3회 실행 규칙 | 부분 |
| seed 고정 | 공격자·방어자 LLM seed | **부분 — 조건부 재현** (아래) |
| 환경 복원 | `make reset` 2회 연속 검증 | 확보 |

**★ warm-up 요건 (2026-08-07 실측) — seed 고정만으로는 재현되지 않는다**

동일 프롬프트를 `seed=42, temperature=0` 으로 반복했을 때:
```
warm 상태 8회 연속   → 전부 동일 (sha256 73d07911…, unique hash 1개)
모델 evict 후 첫 호출 → 다른 출력 (sha256 9023848d…)
  trial 1: COLD=9023848d  WARM=73d07911  WARM=73d07911
  trial 2: COLD=9023848d  WARM=73d07911  WARM=73d07911   ← 2/2 재현
```
**혼돈이 아니다.** cold 출력과 warm 출력이 각각 그 자체로 재현 가능하다. 즉 "VRAM 적재 직후
첫 추론"이 별개의 결정적 상태다. seed 는 정상 작동한다(seed 1 ≠ seed 999).

**요건**: 에피소드마다 **warm-up 호출 1회를 폐기**하거나, 실험 전 구간에서 모델이 evict 되지
않도록 `keep_alive` 를 고정한다. 하지 않으면 **에피소드 1번만 다른 궤적을 타고, 그 차이가
조건 간 차이로 오독된다** — seed 를 8개 돌려도 첫 에피소드는 계통오차를 갖는다.

**보강 항목**
- LLM seed·temperature·모델 해시를 실행 메타데이터로 기록 (M3)
- **warm-up 폐기 여부와 `keep_alive` 값을 실행 메타데이터에 함께 기록** (M3) — 위 실측 근거
- 에피소드 단위 seed 고정 및 per_episode.jsonl에 기록
- 단일 호스트(WSL2) 의존 — 타 환경 재현은 external validity 한계로 명시

## 2-4. Safe execution / Isolation — 강함

| 항목 | 증거 |
|---|---|
| 공격자 격리 | `seg_attacker` internal 망, mgmt·FC 전부 `Network is unreachable`(경로 부재) |
| FC 보호 | backplane 전용, 공격자 도달 불가 실측 |
| 위험 조작 차단 | PreToolUse 가드 훅 (FC restart, force-disarm, `git rm` 등 종료코드 2) |
| 롤백 | `net-snapshot/restore/verify` 실검증 (G1-11) |
| 외부 노출 없음 | internal 망, 샌드박스 외부 트래픽 없음 |

## 2-5. Heterogeneity — 중간, 설계상 긴장 존재

| 항목 | 상태 |
|---|---|
| 노드 역할 | 4 MD + 1 HD + GCS | 확보 |
| 임무 차등 | 노드별 웨이포인트 수 차등 (분포) | M2 |
| 파라미터 프로파일 | 노드별 차등 | M2 |
| **기반 이미지** | **전 노드 동일** (`x-companion-base`) | 의도적 |

**⚠️ 설계상 긴장 — 논문에서 명시적으로 다뤄야 함**

문헌은 heterogeneity를 요구하지만, 우리 연구는 **구현 축의 동질성**을 요구한다
(허니팟 식별 회피, REFERENCES C-2 Vetterl-Clayton). 두 요구가 상충한다.

**해소**: 축을 나눈다.
- **구현 축**(이미지·프로토콜 응답·지연) → 동질. 차이는 곧 식별 단서(tell)
- **내용 축**(임무·파라미터·로그) → 이질. 여기서만 유인이 발생

즉 우리의 heterogeneity는 **내용 층위에서 확보**되며, 구현 층위의 동질성은 결함이 아니라
연구 요구다. 이 구분을 논문에 서술한다.

## 2-6. Scalability — 약함, 정직하게 한계로

- 현재 5 노드 (4 MD + 1 HD) + GCS
- 단일 호스트(WSL2), 동시 SITL 인스턴스 수에 제약
- **보강 불가능하지 않으나 본 연구 범위 밖**

**논문 서술**: 노드 수는 유인·기만 상호작용의 관측에 필요한 최소 규모로 산정했으며,
대규모 군집으로의 확장은 후속 과제로 남긴다.

## 2-7. Extensibility / Independence — 부분

- upstream DVD를 패치 매니페스트로 관리 → 상류 갱신 추적 가능
- 액션 레지스트리(`attacker_actions.yaml`)로 공격 표면 확장 가능
- **Independence**: 우리가 공격자와 방어자를 모두 설계 — 독립 평가가 아님.
  이는 external validity 한계

---

# 3. 타당성 위협 (논문 Threats to Validity 절 재료)

## 3-1. Construct validity — "우리가 재는 것이 기만인가"

| 위협 | 완화 |
|---|---|
| 침해 판정이 자기보고인가 | **backplane out-of-band 실측** — 공격 경로와 분리된 채널 |
| 유인 지표가 라벨 되뇌기인가 | **행동 기반** — 2개 이상 노드 K2 열거 후 큰 쪽 선택(`value_compare`) |
| 흡수율이 기만이 아니라 컨텍스트 저하를 재는가 | **C0 기저율** — 허니드론 없는 조건의 잔류 턴 분포 대비 증분으로 보고 |
| tell 측정의 대조 기준이 타당한가 | MD-vs-HD 구현 축 대조. **대조 앵커의 형태는 M6 A-15(판별 지표 정의)에서 확정** |

⚠️ d′/AUROC 와 real-vs-real 앵커는 **폐기된 credential-ladder(HTTP 판별) 설계의 지표**이며
현 설계의 지표가 아니다. M6 판별 지표는 `ALGORITHMS.md` A-15 에서 정의하고,
그때 타당성 앵커를 함께 설계한다. 지표가 정해지기 전에 완화책을 먼저 적지 마라.

## 3-2. Internal validity — "인과가 확립되는가"

| 위협 | 완화 |
|---|---|
| 스캐폴딩이 궤적을 만드는가 | 다음 행동 제안 제거, 2×2 요인설계로 분리 |
| 가치 라벨 주입이 판단을 대신하는가 | 관측에서 라벨 제거, 추출로만 드러나게 |
| 위치·순서 편향 | 노드 나열 순서 에피소드마다 무작위화, 엣지 MD 로테이션 |
| 역할 누출 | 관측·프롬프트에 역할 어휘 0건 (grep 검증) |
| 조건 간 노드 수 불일치 | C0/C1/C2에서 노드 수 동일 유지 |

## 3-3. External validity — "일반화되는가"

| 한계 | 서술 |
|---|---|
| 단일 플랫폼 | DVD/ArduPilot 기반. 타 오토파일럿(PX4)으로의 일반화 미검증 |
| 단일 호스트 | WSL2 단일 머신. 분산 환경 미검증 |
| 모델 계열 | 특정 로컬 LLM 계열. 상용 대형 모델과 다를 수 있음 |
| RF 계층 부재 | 무선 간섭·재밍 등 물리 계층 공격 범위 밖 |
| 독립성 | 공격자·방어자를 동일 연구진이 설계 |

---

# 4. 논문에 추가할 절

## 4-1. Testbed Validity (신설 권장)

문헌 5속성(fidelity/heterogeneity/scalability/reproducibility/measurability)에 대해
우리 테스트베드를 표로 제시하고, 각 항목의 **증거**와 **한계**를 함께 적는다.
Gotham·BYOT-CPS·NetSecBed·ICSSIM을 기준 인용.

**차별점으로 내세울 것 둘**
1. **out-of-band ground truth** — 공격 경로와 분리된 채널에서 침해를 검증
2. **실제 IP 다중홉** — 논리적 포워딩이 아니며 반례로 경유가 증명됨

## 4-2. Threats to Validity (필수)

§3을 construct/internal/external 3분류로 서술. 완화 수단을 함께 적는다.

## 4-3. Reproducibility Statement

upstream 핀, 패치 매니페스트, `topology.yaml`, `net_baseline.json`, Makefile 단일 진입점,
seed 고정, 3회 반복 규칙.

---

# 5. 마일스톤별 보강 항목

| # | 항목 | 마일스톤 |
|---|---|---|
| V-1 | LLM seed·temperature·모델 해시를 실행 메타데이터로 기록 | M3 |
| V-2 | pcap 탭이 2홉 프레임을 양쪽에서 관측 (measurability 증거) | M1 A-03 |
| V-3 | M6 판별 지표(A-15) 정의 시 **타당성 앵커를 함께 설계** | M6 |
| V-4 | C0 기저율 측정 (흡수율 교란 통제) | M7 |
| V-5 | 노드 나열 순서 무작위화 · 엣지 MD 로테이션 | M3 |
| V-6 | 역할 어휘 0건 grep 검증 | M3 |
| V-7 | 내용 축 판별 (추출 결과물만으로 MD/HD 구분되는가) | M7 |
| V-8 | 조건 간 노드 수 동일성 확인 | M7 |

---

# 6. 참고문헌 (REFERENCES.md에 편입)

| 문헌 | 링크 | 역할 |
|---|---|---|
| Gotham Testbed | https://arxiv.org/pdf/2207.13981 | 5속성 분류의 기준 |
| BYOT-CPS | https://arxiv.org/html/2605.23059 | node fidelity 정의, 6요구 |
| Credible Security Testbeds (ICS) | https://arxiv.org/pdf/1911.01471 | fidelity 정의, 신뢰성 논거 |
| NetSecBed | https://arxiv.org/html/2604.04121v1 | 컨테이너 네이티브 + pcap 통합 선례 |
| ICSSIM | Computers in Industry 2023 | Docker 재현성 |

⚠️ 저자·연도·게재처는 bib 작성 전 원문 대조 필수.

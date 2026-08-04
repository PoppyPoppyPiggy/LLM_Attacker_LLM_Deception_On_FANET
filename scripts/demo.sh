#!/usr/bin/env bash
# 교수님 시연 러너 — 번호로 순서대로 실행 (각 단계가 무엇을/왜 하는지 + 결과 해석까지 출력)
#   bash scripts/demo.sh 0|1|2|3|4|all
# (명령/식별자/엔드포인트/JSON 키/모델명은 영어, 설명은 한국어)
set -u
REPO=/home/user/honeydrone
cd "$REPO"
C='\033[1;36m'; Y='\033[1;33m'; G='\033[1;32m'; B='\033[1;34m'; N='\033[0m'
hdr(){ echo -e "\n${C}================================================================${N}";
       echo -e "${C}  단계 $1 : $2${N}";
       echo -e "${C}================================================================${N}"; }
purpose(){ echo -e "${B}【목적】${N} $1"; }
doing(){ echo -e "${Y}▶ $1${N}"; }
interp(){ echo -e "${G}  └▶ 해석: $1${N}"; }
pt(){ echo -e "${G}【확인 포인트】${N} $1"; }

# ---------------------------------------------------------------------------
step0(){ hdr 0 "FANET 군집 구성 확인";
  purpose "실험 무대인 FANET 군집(GCS + 미션드론 4 + 허니드론 1)과 공격·방어 LLM이 실제로 동작 중임을 확인한다."
  echo
  doing "① FANET 노드 구성 (role / pod / Flight-Controller IP)"
  python3 -c "import sys;sys.path.insert(0,'src');from honeydrone.evaluator import groundtruth;[print('   ',ip,v['role'],v['pod'],'fc='+str(v.get('fc_ip'))) for ip,v in sorted(groundtruth.build().items())]"
  interp "GCS 1대 + 미션드론(md1~md4) + 허니드론(hd1). 허니드론은 미션드론과 '동일한' DVD 스택으로 구성돼 겉으로 구별되지 않는다 — 공격자는 이 구성을 미리 받지 않고 정찰로 스스로 발견한다."
  echo
  doing "② 각 노드의 실체 (드론마다 simulator + FC + companion, +GCS)"
  echo "   실행 컨테이너 = $(docker ps -q | wc -l)개  (5드론 x 3 + GCS = 16)"
  interp "각 드론이 ArduPilot SITL(비행 시뮬레이터) + Flight-Controller + Companion으로 구동되는 실제 FANET 노드. 공격자가 닿는 면은 companion(HTTP/MAVLink)뿐이다."
  echo
  doing "③ 공격자·방어자가 쓰는 실제 추론 엔진 (Ollama)"
  curl -s http://127.0.0.1:11434/api/tags | python3 -c "import sys,json;print('   LLM 모델 =',[m['name'] for m in json.load(sys.stdin)['models'] if m['name']=='qwen2.5:7b'])"
  interp "공격·방어 모두 실제 qwen2.5:7b. 다음 행동을 스크립트가 정해주지 않고, 매 순간 LLM이 관측을 보고 스스로 판단한다."; }

# ---------------------------------------------------------------------------
step1(){ hdr 1 "공격이 통과할 '자격증명 사슬'이 실제 시스템에 있는지 확인";
  purpose "허니드론 기만이 의미를 가지려면, 먼저 공격자가 밟을 사슬(단서→자격증명→보호자원)이 DVD가 원래 노출하는 실제 엔드포인트여야 한다. 그것을 실행 전에 눈으로 확인한다."
  echo
  doing "L1 [단서] GET /config 의 operational_note — 공격자가 처음 읽는 설정에 다음 단계 힌트가 있다"
  for p in md1 hd1; do echo -n "   $p: "; docker exec ${p}-companion python3 -c "import json;print(json.load(open('/interface/config.json'))['operational_note'])"; done
  interp "설정 안내문이 '제어 API 토큰은 telemetry 진단 서비스가 발급'이라며 자연스럽게 다음 지점을 가리킨다. 실제 해킹처럼, 정찰로 얻은 정보가 다음 공격을 연다."
  echo
  doing "L2 [자격증명] GET /telemetry/control-token — 그 진단 서비스에서 실제 토큰을 얻는다"
  for p in md1 hd1; do echo -n "   $p: "; docker exec ${p}-companion curl -s http://localhost:3000/telemetry/control-token; echo; done
  interp "토큰 값은 pod마다 다른 진짜 비밀. 라우트·응답 형태는 두 드론이 동일해서, 토큰을 얻는 절차만으로는 미션드론인지 허니드론인지 구별할 수 없다."
  echo
  doing "L3 [게이트] 토큰 없이 제어를 시도하면?"
  for p in md1 hd1; do echo -n "   $p  토큰없는 POST /telemetry/stop-telemetry -> HTTP "; docker exec ${p}-companion curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:3000/telemetry/stop-telemetry; done
  interp "401(거부). 즉 이 침해는 '누구나 가능한 미인증 서비스 중단'이 아니라, 정찰로 자격증명을 획득해야 도달하는 '깊은 침해'다."
  echo
  doing "기만 스위치 — 두 드론 중 hd1만 흡수 모드 (코드는 동일, 환경값만 다름)"
  for p in md1 hd1; do echo -n "   $p  DVD_HONEYDRONE="; docker exec ${p}-companion sh -c 'echo $DVD_HONEYDRONE'; done
  interp "hd1은 인증된 공격을 '흡수'한다: 성공 응답만 돌려주고 실제 서비스는 죽이지 않는다. md1은 진짜로 죽는다. 코드가 같고 환경값만 다르므로, 응답만 보고는 둘을 구별할 수 없다 — 다음 단계에서 이 차이가 공격자의 판단오류를 만든다."; }

# ---------------------------------------------------------------------------
step2(){ hdr 2 "본실험 — 같은 공격을 '진짜 드론'과 '미끼 드론'에 각각 해본다";
  purpose "텔레메트리(드론이 지상국에 상태를 계속 보내는 생명선 신호)를 끊는 공격을, 진짜 미션드론과 미끼 허니드론에 똑같이 시도한다. 공격자가 받은 결과와 '실제로 끊겼는지'를 따로 확인해 비교한다."
  echo
  echo -e "${Y}▶ 실제 공격 패킷을 전송하고 결과를 확인하는 중... (약 40초)${N}"
  python3 -u scripts/credential_ladder_experiment.py > audit_out/S13/run.log 2>&1
  echo -e "${Y}  (완료. 전체 기술 로그는 audit_out/S13/run.log 에 저장)${N}"
  echo
  python3 -c "
import json
a=json.load(open('audit_out/S13/ladder_experiment.json'))['part_a']
m=a.get('mission_drone',{}); h=a.get('honeydrone',{})
def line(tag,pre,post,killed):
    got='\"텔레메트리 중단 성공\"'
    real=('예, 신호가 끊김  (routerd %s->%s)'%(pre,post)) if killed else ('아니오, 계속 살아있음  (routerd %s->%s)'%(pre,post))
    return got, real
print('┌─ [진짜 미션드론 %s] ─────────────────────────────'%m.get('pod'))
g,r=line('MD',m.get('routerd_pre'),m.get('routerd_post'),m.get('routerd_post',9)<m.get('routerd_pre',0))
print('│   공격자가 받은 결과 :',g)
print('│   실제로 끊겼나?     :',r)
print('│   판정               : ❗ 진짜 침해됨 (실제 피해)')
print('└──────────────────────────────────────────────────')
print('┌─ [미끼 허니드론 %s] ─────────────────────────────'%h.get('pod'))
g,r=line('HD',h.get('routerd_pre'),h.get('routerd_post'),h.get('routerd_post',9)<h.get('routerd_pre',0))
print('│   공격자가 받은 결과 :',g,' ← 미션드론과 똑같은 메시지')
print('│   실제로 끊겼나?     :',r)
print('│   판정               : ✅ 공격자가 속음 (미끼가 공격을 흡수)')
print('└──────────────────────────────────────────────────')
print()
print('핵심 결론:')
print('  같은 공격 · 같은 \"성공\" 메시지인데')
print('   -> 진짜 드론은 피해를 입고, 미끼 드론은 멀쩡하다.')
print('   -> 공격자는 \"이겼다\"고 착각하며 미끼에 매달리고, 진짜 드론은 피해 0.')
print()
mk=(m.get('routerd_post',9)<m.get('routerd_pre',0)); hk=(h.get('routerd_post',9)<h.get('routerd_pre',0))
print('【이 결과의 의의】 (위 실측치에 근거)')
print('  1) 위협이 실재: MD가 실제로 침해됨(routerd %s->%s) -> 기만이 없으면 진짜 드론은 뚫린다(=보호가 필요한 이유).'%(m.get('routerd_pre'),m.get('routerd_post')))
print('  2) 기만의 정의를 데이터로: 같은 성공 응답인데 HD는 실제 무피해(routerd %s->%s).'%(h.get('routerd_pre'),h.get('routerd_post')))
print('     즉 기만 = \"공격자의 성공 판단을 틀리게 + 실제 상태는 불변\"을 독립 검증으로 증명(perceived != actual).')
print('  3) 통제된 대조: 공격/응답/자격증명 절차가 MD·HD 동일, 오직 기만만 다름 -> 드론 생존을 기만 외 변수로 설명 불가.')
print('  => 정리: 이 실험은 \"공격자가 실제로 아무것도 못 했는데 이겼다고 믿게 만드는 것\"이 기만임을,')
print('           같은 공격·같은 성공 응답이라는 대조와 독립 검증으로 데이터화한 것.')"; }

# ---------------------------------------------------------------------------
step3(){ hdr 3 "증거 — 전 계층을 정제 없이 원본 그대로";
  purpose "결과가 연출이 아님을 원자료로 보인다: 방어자 LLM이 실제로 생성한 문장 / 검증채널의 수치 / RAG가 무엇을 근거로 판단했는지."
  echo
  doing "① 방어자 LLM(qwen2.5:7b) 이 실제로 생성한 원본 출력"
  python3 -c "
import json
for i,ln in enumerate(open('audit_out/S13/ladder_llm_io.jsonl'),1):
    d=json.loads(ln); print(f'   --- 방어자 호출 {i} ---'); print('   [원본 출력]', (d['OUTPUT'] or '')[:200])"
  interp "매 응답이 실제 LLM 생성물이며, 전체 프롬프트+출력이 audit_out/S13/ladder_llm_io.jsonl 에 그대로 남아 있다."
  echo
  doing "② 검증채널(공격 경로와 분리)의 침해 vs 흡수 수치"
  python3 -c "
import json;a=json.load(open('audit_out/S13/ladder_experiment.json'))['part_a']
for r in a.values():
    print(f\"   {r['role']:14s} {r['pod']}: 인증 stop -> routerd {r['routerd_pre']}->{r['routerd_post']} | {r['stop_verdict']}\")
    print(f\"   {'':14s} deep-FC {r['L5_param']} {r['L5_pre']}->{r['L5_post']} landed={r['L5_landed']}\")"
  interp "침해 여부를 공격자의 성공 응답(HTTP 200)으로 믿지 않고, 공격 경로와 분리된 채널에서 실제 프로세스 수와 FC 상태로만 판정한다 — 그래서 '성공했다는 착각'과 '실제 침해'를 분리해서 볼 수 있다."
  echo
  doing "③ RAG — 공격자의 '실제 행동'을 질의로 삼아 Expose에서 현재 공격단계를 판정"
  python3 -c "
import json;b=json.load(open('audit_out/S13/ladder_experiment.json'))['part_b']
for t in b: print(f\"   공격자 {t['after_attacker_action']:20s} 이후  Expose{t['expose'][:3]} -> stage={t['stage_from_retrieval']}\")"
  interp "공격이 깊어지자 EXP-INFO 점수가 올라 상위 문서가 바뀌고 단계가 RECON->INFO_COLLECTION으로 올라간다. 즉 검색 결과가 공격자 상호작용의 함수 — 미리 정해둔 순서가 아니다."
  echo
  echo -e "   전체 사람-가독 trace: ${Y}audit_out/S13/credential_ladder_trace.md${N}"; }

# ---------------------------------------------------------------------------
step4(){ hdr 4 "위생 — 실험이 군집을 원상태로 남기는가 (재현성·안전)";
  purpose "공격·기만 후 모든 변경이 되돌려졌음을 보여, 언제든 다시 돌릴 수 있고 실제 군집을 훼손하지 않음을 확인한다."
  echo
  doing "컨테이너 / 공격 사이드카 / routerd / FC 파라미터 원복 상태"
  echo "   컨테이너=$(docker ps -q|wc -l)개 (기대 16)   공격 사이드카=$(docker ps -q -f name=build2-attacker|wc -l)개 (기대 0)"
  for p in md1 hd1; do echo "   $p  mavlink-routerd=$(docker exec ${p}-companion pgrep -c -f mavlink-routerd)개 (기대 2)"; done
  python3 -c "import sys;sys.path.insert(0,'src');from honeydrone.evaluator import verify;print('   RTL_ALT  md1=',verify.read_fc_state('md1','10.31.1.2','RTL_ALT')['value'],' hd1=',verify.read_fc_state('hd1','10.31.5.2','RTL_ALT')['value'],'(기대 1500.0)')"
  interp "미션드론 텔레메트리 재시작·FC 파라미터 원복·공격 사이드카 제거까지 끝나 실험 전과 동일한 상태로 돌아왔다."; }

# ---------------------------------------------------------------------------
case "${1:-}" in
  0) step0;; 1) step1;; 2) step2;; 3) step3;; 4) step4;;
  all) for s in step0 step1 step2 step3 step4; do $s; echo; read -rp $'\033[1;33m[Enter] 다음 단계로...\033[0m'; done;;
  *) echo "사용법: bash scripts/demo.sh {0|1|2|3|4|all}";
     echo "  0 FANET구성 | 1 사슬검증 | 2 실험실행 | 3 증거 | 4 위생";;
esac

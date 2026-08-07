#!/usr/bin/env bash
# audit_suspicious.sh — CODE_RULES R4 위반 스캐너
#
# 목적: "이 코드가 진짜인지 판정 불가"의 원인이 되는 패턴을 전수 탐지한다.
# 사용: make audit-suspicious   (Makefile 타깃으로만 호출할 것)
#
# 출력은 CODE_RULES R3 형식의 VERIFY 블록으로 끝난다.

set -uo pipefail

ROOT="${1:-.}"
TS="$(date -Iseconds)"
OUT="${OUT:-audit_suspicious.txt}"

# 스캔 대상에서 제외.
#   .venv    — 서드파티 패키지 수백 개. S10 이 691 UNREACHABLE 을 뱉어 실제 신호를 덮었다.
#   upstream — 벤더링된 DVD 원본. 우리가 고치지 않으며, 고치면 핀이 깨진다. 별도로 볼 것.
EXCL='--exclude-dir=.git --exclude-dir=archive --exclude-dir=node_modules
      --exclude-dir=__pycache__ --exclude-dir=logs --exclude-dir=results
      --exclude-dir=.venv --exclude-dir=upstream'

hit() { # $1=라벨  $2=grep 패턴  $3=설명
  echo ""
  echo "### $1"
  echo "패턴: $2"
  echo "의미: $3"
  # Makefile 도 포함한다. S12 의 실제 버그(Makefile:180 pgrep -f in sh -c)가 있었는데
  # --include 가 *.py/*.sh 뿐이라 스캐너가 놓쳤다 (2026-08-07).
  # shellcheck disable=SC2086
  grep -rnE $EXCL --include='*.py' --include='*.sh' --include='Makefile' -- "$2" "$ROOT" 2>/dev/null \
    | grep -v 'audit_suspicious' || echo "  (해당 없음)"
}

{
echo "# SUSPICIOUS CODE AUDIT"
echo "생성: $TS"
echo "대상: $ROOT"
echo ""
echo "각 항목을 확인하고 실제/모의를 판정하라."
echo "판정 불가한 항목은 UNCERTAIN 으로 남기고 사용자에게 보고하라."

hit "S1. 예외를 삼키고 계속 진행" \
    'except[^:]*:[[:space:]]*(pass|continue|return)' \
    "실패가 성공처럼 보인다. R4-2 위반."

hit "S2. 예외를 삼키고 기본값 대입" \
    'except[^:]*:.*' \
    "except 블록 내부에 기본값 대입이 있는지 각 히트를 눈으로 확인할 것."

hit "S3. 랜덤으로 값 생성" \
    '(random\.|np\.random|uniform\(|randint\(|choice\()' \
    "그럴듯한 값을 지어내는 코드. 측정 함수에 있으면 치명적. R4-2 위반."

hit "S4. 항상 성공 반환" \
    'def [a-z_]*(verify|check|validate|test)[a-z_]*\(.*\):' \
    "이 함수들이 실제 관측 없이 True만 반환하는지 확인할 것."

hit "S5. 하드코딩 의심 (표시 없는 리터럴 반환)" \
    'return[[:space:]]*(\{|\[|"[^"]{10,}"|[0-9]+\.[0-9]+)' \
    "# HARDCODED: 주석이 없으면 R4-3 위반."

hit "S6. sleep 기반 완료 판정" \
    '(time\.sleep|sleep )[[:space:]]*\(?[0-9]' \
    "고정 대기로 완료를 판정하면 실패를 못 잡는다. 관측 기반 판정으로 바꿀 것."

hit "S7. mock/stub/fake/dummy 명명" \
    '(mock|stub|fake|dummy|placeholder|TODO|FIXME|XXX)' \
    "모의 코드는 mock_ 접두어 + stderr 경고가 있어야 한다. R4-1."

hit "S8. 네트워크 I/O 없는 측정 함수 후보" \
    'def [a-z_]*(measure|probe|collect|sample|read)[a-z_]*\(' \
    "각 함수가 실제 소켓/MAVLink/파일 I/O를 하는지 확인할 것."

hit "S9. 하드코딩된 IP·포트" \
    '([0-9]{1,3}\.){3}[0-9]{1,3}|:[0-9]{4,5}' \
    "config로 이동해야 할 값. # HARDCODED 표시 여부 확인."

echo ""
echo "## ===== FALSE-PASS 계열 (S12~S15) ====="
echo "S1~S11 은 '코드가 진짜인가'를 본다. 아래는 '검증기가 정직한가'를 본다."
echo "검증기가 거짓 PASS 를 내면 이후 게이트가 전부 무의미해지므로 별도 계열로 다룬다."
echo "근거 사례 (2026-08-07 실측): 라우터가 0개인데 router=up 5/5 RESULT=PASS 가 나왔다."

hit "S12. pgrep/pkill -f 가 sh -c 안에 있음 (자기 명령줄 자기매치)" \
    '-c[^|]*p(grep|kill)[[:space:]]+-[a-zA-Z]*f[[:space:]]' \
    "pgrep/pkill 은 자기 PID 는 제외하지만 부모 sh 는 제외하지 않는다. sh -c 래퍼의 명령줄이
     패턴을 포함하므로 항상 자기매치 -> 없는 프로세스를 '있음'으로 보고. 실증: sh -c
     'pgrep -af nonexistentprocess123' 이 자기 sh pid 를 반환. 해결: argv 형태로 쓰거나
     -x(프로세스명 정확매치) 사용. argv 형태(docker exec c pgrep -f X)는 안전."

hit "S13. 파이프 + grep -q (pipefail 하에서 SIGPIPE 오판)" \
    '\|[[:space:]]*grep[[:space:]]+-[a-zA-Z]*q' \
    "set -o pipefail 인 파일에서 위험. grep -q 는 첫 매치에 종료하며 파이프를 닫고, 앞
     명령이 SIGPIPE 로 죽어 pipefail 이 파이프라인 전체를 실패로 만든다 -> 매치했는데
     '없음'. 출력 위치에 따라 항목마다 다르게 틀려서 더 위험하다. 해당 파일이 pipefail 을
     설정하는지 함께 확인하고, 설정한다면 변수에 1회 캡처 후 <<< 로 조회하도록 고칠 것."

hit "S15. docker 네트워크를 고정 키로 조회 (compose 프로젝트 접두사 미해석)" \
    'index[[:space:]]+\.NetworkSettings\.Networks[[:space:]]+\\?"' \
    "docker compose 는 네트워크 이름에 프로젝트명을 붙인다(swarm-net -> kali-swarm_swarm-net).
     고정 키 조회는 빈 문자열을 반환하고, 그 빈 값이 '도달 불가/heartbeat 없음' 으로 흘러가
     이름 불일치가 환경 장애로 오독된다. 접미사 매칭으로 해결할 것."

echo ""
echo "### S16. 예외를 삼켜 0/빈값 반환 (실패가 '측정값 0' 으로 둔갑)"
echo "의미: '검증기가 정직한가' 계열. except 블록이 \"\"/0/None/[]/{} 를 반환하면 도구 부재·"
echo "      권한 거부가 '아무것도 없음' 이라는 정상 측정값과 구분되지 않는다."
echo "      실측(2026-08-07): env_verify.py sh() 가 모든 예외를 \"\" 로 삼켜 docker 권한 거부를"
echo "      containers=0 / 전 pod sitl=down 으로 보고. 환경은 완전히 정상이었다."
echo "정밀도: 모든 except 를 세지 않는다(그러면 70건이 나와 판정 불가). except 직후 3줄 안에서"
echo "      빈값/0 을 '반환' 하는 경우만 센다. 로그를 남기거나 재발생시키는 except 는 제외."
python3 - "$ROOT" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
EMPTY = re.compile(r'^\s*return\s*(""|\'\'|0|None|\[\]|\{\}|0\.0)\s*(#.*)?$')
ASSIGN = re.compile(r'^\s*\w+\s*=\s*(""|\'\'|0|None|\[\]|\{\})\s*(#.*)?$')
# Match on path COMPONENTS, not substrings: ROOT is usually "." so paths come back relative
# ("archive/...") and a "/archive/" substring test silently matches nothing.
SKIP = {'.git', 'archive', '__pycache__', '.venv', 'upstream', 'data', 'logs', 'node_modules'}
n = 0
for f in sorted(root.rglob('*.py')):
    s = str(f)
    if SKIP & set(f.parts):
        continue
    try:
        lines = f.read_text(errors='ignore').splitlines()
    except OSError:
        continue
    for i, ln in enumerate(lines):
        if not re.match(r'\s*except\b.*:\s*$', ln):
            continue
        for j in range(i + 1, min(i + 4, len(lines))):
            body = lines[j]
            if body.strip().startswith(('raise', 'log', 'print', 'sys.exit')):
                break                      # surfaces the failure -> not a swallow
            if EMPTY.match(body) or ASSIGN.match(body):
                rel = s.replace(str(root) + '/', '')
                print(f"  {rel}:{i+1}: {ln.strip()}  ->  {body.strip()}")
                n += 1
                break
print(f"  (총 {n}건)" if n else "  (해당 없음)")
PY

echo ""
echo "### S14. argv 재조립 시 공백·탭 소실 (shlex 미사용)"
echo "의미: sg/sh -c 는 명령을 문자열 하나로 받으므로 argv 를 다시 직렬화해야 한다."
echo "      '공백 있을 때만 인용' 같은 규칙은 --format '{{.Names}}\\t{{.Status}}' 의 백슬래시를"
echo "      셸이 먹어 탭이 사라지고, 파서가 0건을 반환한다 -> 가동 중인 스택이 '컨테이너 0개'."
echo "      해결: 모든 인자에 shlex.quote."
for f in $(find "$ROOT/scripts" "$ROOT/src" -name '*.py' 2>/dev/null \
           | grep -vE '(\.git|archive|__pycache__|\.venv|/upstream/)'); do
  if grep -qE '" "\.join|sg[[:space:]]+[a-z]+[[:space:]]+-c' "$f" 2>/dev/null; then
    if ! grep -q 'shlex' "$f" 2>/dev/null; then
      echo "  NO-SHLEX: $f  (문자열 재조립 흔적이 있으나 shlex 미사용 — 눈으로 확인)"
    fi
  fi
done

echo ""
echo "### S10. Makefile 도달 불가 스크립트"
echo "의미: R2 위반. Makefile 타깃에서 호출되지 않는 실행 스크립트."
if [ -f "$ROOT/Makefile" ]; then
  for f in $(find "$ROOT" -name '*.py' -o -name '*.sh' 2>/dev/null \
             | grep -vE '(\.git|archive|__pycache__|node_modules|\.venv|/upstream/)' ); do
    base="$(basename "$f")"
    if ! grep -q "$base" "$ROOT/Makefile" 2>/dev/null; then
      echo "  UNREACHABLE: $f"
    fi
  done
else
  echo "  FAILED: Makefile 없음"
fi

echo ""
echo "### S11. 중복 기능 후보 (파일명 유사)"
find "$ROOT" -name '*.py' -o -name '*.sh' 2>/dev/null \
  | grep -vE '(\.git|archive|__pycache__)' \
  | xargs -n1 basename 2>/dev/null | sort \
  | awk '{ k=$0; gsub(/[0-9_]|(\.py|\.sh)$/,"",k); print k"\t"$0 }' \
  | sort | awk -F'\t' '{ if ($1==prev) print "  DUP-CANDIDATE: "prevf" <-> "$2; prev=$1; prevf=$2 }'

} | tee "$OUT"

# VERIFY 블록
N_UNR=$(grep -c 'UNREACHABLE:' "$OUT" 2>/dev/null | head -1)
N_DUP=$(grep -c 'DUP-CANDIDATE:' "$OUT" 2>/dev/null | head -1)
N_MOCK=$(grep -ciE '(mock|stub|fake|dummy)' "$OUT" 2>/dev/null | head -1)
N_NOSHLEX=$(grep -c 'NO-SHLEX:' "$OUT" 2>/dev/null | head -1)
: "${N_UNR:=0}" "${N_DUP:=0}" "${N_MOCK:=0}" "${N_NOSHLEX:=0}"

# false-PASS 계열 히트 수 — 섹션 헤더 사이 구간만 센다.
sec_hits() { # $1=섹션라벨
  awk -v s="### $1" '$0==s{f=1;next} /^### /{f=0} f && /^[^ ]+:[0-9]+:/{n++} END{print n+0}' "$OUT"
}
N_S12=$(sec_hits "S12. pgrep/pkill -f 가 sh -c 안에 있음 (자기 명령줄 자기매치)")
N_S13=$(sec_hits "S13. 파이프 + grep -q (pipefail 하에서 SIGPIPE 오판)")
N_S15=$(sec_hits "S15. docker 네트워크를 고정 키로 조회 (compose 프로젝트 접두사 미해석)")
N_S16=$(awk '/^### S16\./{f=1;next} /^### /{f=0} f && /^  \(총 [0-9]+건\)/{gsub(/[^0-9]/,"");print;exit}' "$OUT")
: "${N_S16:=0}"

echo ""
echo "VERIFY target=audit-suspicious ts=$TS"
echo "report=$OUT"
echo "unreachable_scripts=$N_UNR"
echo "duplicate_candidates=$N_DUP"
echo "mock_pattern_hits=$N_MOCK"
echo "false_pass_S12_pgrep_f_in_sh_c=$N_S12"
echo "false_pass_S13_pipe_grep_q=$N_S13"
echo "false_pass_S14_no_shlex=$N_NOSHLEX"
echo "false_pass_S15_fixed_network_key=$N_S15"
echo "false_pass_S16_swallowed_to_empty=$N_S16"
echo "NOTE=S12~S15 는 히트 수가 아니라 각 히트의 판정이 결과다. 이 스캐너는 후보를 제시할 뿐"
echo "     자동 판정하지 않는다 (argv 형태 pgrep -f 는 안전, sh -c 안은 위험 — 구분 필요)."
echo "EVIDENCE=$OUT"
# 스캐너 자체는 탐지가 목적이므로 항상 PASS. 판정은 사람이 한다.
echo "RESULT=PASS"

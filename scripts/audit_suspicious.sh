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

# 스캔 대상에서 제외
EXCL='--exclude-dir=.git --exclude-dir=archive --exclude-dir=node_modules
      --exclude-dir=__pycache__ --exclude-dir=logs --exclude-dir=results'

hit() { # $1=라벨  $2=grep 패턴  $3=설명
  echo ""
  echo "### $1"
  echo "패턴: $2"
  echo "의미: $3"
  # shellcheck disable=SC2086
  grep -rnE $EXCL --include='*.py' --include='*.sh' -- "$2" "$ROOT" 2>/dev/null \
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
echo "### S10. Makefile 도달 불가 스크립트"
echo "의미: R2 위반. Makefile 타깃에서 호출되지 않는 실행 스크립트."
if [ -f "$ROOT/Makefile" ]; then
  for f in $(find "$ROOT" -name '*.py' -o -name '*.sh' 2>/dev/null \
             | grep -vE '(\.git|archive|__pycache__|node_modules)' ); do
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
: "${N_UNR:=0}" "${N_DUP:=0}" "${N_MOCK:=0}"

echo ""
echo "VERIFY target=audit-suspicious ts=$TS"
echo "report=$OUT"
echo "unreachable_scripts=$N_UNR"
echo "duplicate_candidates=$N_DUP"
echo "mock_pattern_hits=$N_MOCK"
echo "EVIDENCE=$OUT"
# 스캐너 자체는 탐지가 목적이므로 항상 PASS. 판정은 사람이 한다.
echo "RESULT=PASS"

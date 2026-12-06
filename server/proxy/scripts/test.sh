#!/usr/bin/env bash
# 로컬 자동 테스트: 외부 인터넷 없이 127.0.0.1 위에서 프록시 동작 확인
set -uo pipefail
unset NO_PROXY no_proxy  # localhost 우회 설정 무시
cd "$(dirname "$0")/.."
[ -f certs/cert.pem ] || bash scripts/gen-selfsigned.sh >/dev/null

PASS=0; FAIL=0
check() { # 이름 기대값 실제값
  if [ "$2" = "$3" ]; then echo "  ✅ $1 ($3)"; PASS=$((PASS+1)); else echo "  ❌ $1: 기대 $2, 실제 $3"; FAIL=$((FAIL+1)); fi
}
P="https://127.0.0.1:18443"
C="curl -s -o /dev/null -w %{http_code} --max-time 5 --proxy $P --proxy-insecure"

# 목적지 역할을 할 로컬 HTTP 서버
mkdir -p /tmp/proxytest && echo hello > /tmp/proxytest/index.html
python3 -m http.server 18080 --bind 127.0.0.1 -d /tmp/proxytest >/dev/null 2>&1 & WEB=$!

start() { # ALLOW_PRIVATE 값
  NODE_NAME=t HOST=127.0.0.1 PORT=18443 TLS=true TLS_CERT=certs/cert.pem TLS_KEY=certs/key.pem \
  PROXY_USERS=test:pw ALLOWED_PORTS=80,443,18080 ALLOW_PRIVATE=$1 AUTH_MAX_FAILS=3 LOG_LEVEL=warn \
  node src/index.js & SRV=$!
  for _ in $(seq 20); do curl -sk --noproxy '*' https://127.0.0.1:18443/healthz >/dev/null && break; sleep 0.2; done
}

echo "[1] 사설망 차단 모드"
start false
check "헬스체크" 200 "$(curl -sk --noproxy '*' -o /dev/null -w %{http_code} https://127.0.0.1:18443/healthz)"
check "인증 없음 → 407" 407 "$($C http://127.0.0.1:18080/)"
check "사설 IP 목적지 차단 → 403" 403 "$($C --proxy-user test:pw http://127.0.0.1:18080/)"
check "허용 안 된 포트 → 403" 403 "$($C --proxy-user test:pw http://example.com:22/)"
check "CONNECT 사설 IP 차단 → 403" 403 "$(curl -s -o /dev/null -w %{http_connect} --max-time 5 --proxy $P --proxy-insecure --proxy-user test:pw -k https://127.0.0.1:18080/)"
for i in 1 2 3; do $C --proxy-user test:wrong http://x.com/ >/dev/null; done
check "비밀번호 3회 오류 후 잠금 → 429" 429 "$($C --proxy-user test:pw http://x.com/)"
kill $SRV; wait $SRV 2>/dev/null

echo "[2] 사설망 허용 모드 (실제 전달 확인)"
start true
check "HTTP 전달" 200 "$($C --proxy-user test:pw http://127.0.0.1:18080/)"
BODY=$(curl -s --max-time 5 --proxy $P --proxy-insecure --proxy-user test:pw http://127.0.0.1:18080/)
check "HTTP 본문" hello "$BODY"
# CONNECT 터널 위로 평문 HTTP 를 보내 터널 자체를 검증
BODY=$(curl -s --max-time 5 --proxytunnel --proxy $P --proxy-insecure --proxy-user test:pw http://127.0.0.1:18080/)
check "CONNECT 터널" hello "$BODY"
check "잘못된 비밀번호 → 407" 407 "$($C --proxy-user test:nope http://127.0.0.1:18080/)"
kill $SRV; wait $SRV 2>/dev/null
kill $WEB 2>/dev/null

echo "결과: 통과 $PASS / 실패 $FAIL"
[ $FAIL -eq 0 ]

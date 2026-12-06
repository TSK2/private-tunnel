#!/usr/bin/env bash
# 로컬 테스트용 자체 서명 인증서 생성 → certs/
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -keyout certs/key.pem -out certs/cert.pem \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
echo "생성됨: certs/cert.pem, certs/key.pem"

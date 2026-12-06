#!/usr/bin/env bash
# vpnctl 설치 스크립트 (Ubuntu 22.04/24.04, 오라클 클라우드 기준으로 테스트)
#
#   git clone https://github.com/<계정>/<저장소>.git && cd <저장소>/server/vpn
#   sudo ./install.sh --endpoint myvpn.duckdns.org
#
set -euo pipefail

ENDPOINT=""
PROTOCOLS="wireguard"
while [ $# -gt 0 ]; do
  case "$1" in
    --endpoint)  ENDPOINT="$2"; shift 2 ;;
    --protocols) PROTOCOLS="$2"; shift 2 ;;
    -h|--help)   sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $1"; exit 1 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "sudo 로 실행하세요"; exit 1; }
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || echo "⚠️  Ubuntu 가 아닙니다 (${ID:-?}). 계속 진행하지만 동작은 보장되지 않습니다."

SRC="$(cd "$(dirname "$0")" && pwd)"

echo "▶ 패키지 설치"
export DEBIAN_FRONTEND=noninteractive
# iptables-persistent 설치 중 나오는 "현재 규칙 저장할까요?" 질문 자동 응답
echo "iptables-persistent iptables-persistent/autosave_v4 boolean true" | debconf-set-selections
echo "iptables-persistent iptables-persistent/autosave_v6 boolean true" | debconf-set-selections
apt-get update -qq
apt-get install -y -qq python3 wireguard wireguard-tools qrencode iptables-persistent >/dev/null

echo "▶ vpnctl 설치 → /opt/vpnctl"
rm -rf /opt/vpnctl
mkdir -p /opt/vpnctl
cp -r "$SRC/vpnctl" /opt/vpnctl/
cat > /usr/local/bin/vpnctl <<'WRAP'
#!/bin/sh
PYTHONPATH=/opt/vpnctl exec python3 -m vpnctl "$@"
WRAP
chmod 755 /usr/local/bin/vpnctl

if [ -n "$ENDPOINT" ]; then
  echo "▶ 초기화"
  vpnctl init --endpoint "$ENDPOINT" --protocols "$PROTOCOLS" --no-install
  echo
  echo "다음 단계: sudo vpnctl add iphone   (QR 코드가 출력됩니다)"
else
  echo "설치 완료. 이어서: sudo vpnctl init --endpoint <도메인>"
fi

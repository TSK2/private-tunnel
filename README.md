# Private Tunnel — 개인용 프록시 · VPN 툴킷

HTTPS 연결이 통신사 단에서 끊기는 현상(SNI 필터링)을 분석하다가, "VPN은 실제로 어떻게 동작하나"를 직접 만들어 보며 공부한 개인 프로젝트.
오라클 클라우드 무료 서버 하나로 **기기 전체 VPN(WireGuard)** 을 운영하고, 브라우저 전용 **크롬 확장(HTTPS 프록시)** 도 함께 만들었다.

```
           ┌──────────── 오라클 클라우드 (Always Free) ────────────────────┐
 크롬 확장 ──TLS/443──▶ server/proxy  (Node HTTPS 포워드 프록시)            │
 iPhone/iPad/Mac ─UDP/51820─▶ server/vpn (vpnctl → WireGuard)             │
           └──────────────────────────────────────────────────────────┘
```

| 폴더 | 내용 | 기술 |
|---|---|---|
| [`extension/`](extension) | 크롬 확장 — 서버 프로필, 사이트별 분기(PAC), 예비 서버, 킬스위치 | Chrome MV3 |
| [`server/proxy/`](server/proxy) | 인증·포트 제한·사설망 차단이 있는 HTTPS 포워드 프록시 | Node (의존성 0) |
| [`server/vpn/`](server/vpn) | WireGuard 서버 관리 CLI, 프로토콜 플러그인 구조 (IKEv2 확장 예정) | Python (표준 라이브러리) |
| [`docs/`](docs) | 오라클 무료 티어 설정 가이드 | |

## 빠른 시작
1. [오라클 서버 만들기](docs/oracle-setup.md)
2. VPN: `cd server/vpn && sudo ./install.sh --endpoint <도메인>` → `sudo vpnctl add iphone` → 공식 WireGuard 앱으로 QR 스캔
3. (선택) 크롬 확장: [`server/proxy/README.md`](server/proxy/README.md) → `chrome://extensions`에서 `extension/` 로드

## 테스트
```bash
cd server/vpn && python3 -m unittest discover -s tests   # vpnctl 14개
cd server/proxy && npm test                              # 프록시 10개
node tests/pac-test.mjs                                  # PAC 규칙 11개
```

## 로드맵
- [x] 크롬 확장 + HTTPS 프록시
- [x] WireGuard 서버 관리 (vpnctl)
- [x] 암호화 DNS (서버 리졸버 → DNS-over-TLS)
- [ ] IKEv2 백엔드 (`.mobileconfig`로 앱 없이 설치)
- [ ] 라즈베리파이 노드 추가 (같은 코드, 예비 서버로)
- [ ] iOS / iPadOS / macOS 네이티브 앱 (Network Extension + WireGuardKit)

## 한계 (알고 쓰기)
| 항목 | 내용 |
|---|---|
| 속도 | 무료 E2.1.Micro(1/8 OCPU) 기준 서버 자체 다운로드가 **약 30~50Mbps**. 여러 명이 동시에 쓰면 나눠 쓰는 구조 |
| 서버 회수 | 오라클 Free Tier 계정은 사용률이 낮은 인스턴스를 회수할 수 있음 → 키 백업 필요 |
| 단일 서버 | 서버·DuckDNS가 멈추면 VPN도 멈춤 (자동 장애 조치 없음) |
| 데이터센터 IP | 일부 서비스(OTT, 금융, 일부 국내 사이트)가 클라우드 IP를 차단하거나 캡차를 띄움 |
| IPv6 | 서버에 IPv6가 없어 IPv6 트래픽은 막힘(누출 방지 목적). IPv6 전용 서비스는 접속 불가 |
| 분할 터널 | IP 대역 기준만 지원. "이 앱/이 도메인만 VPN" 같은 규칙은 없음 |
| 운영자 신뢰 | 서버 운영자는 사용자들의 접속 목적지(IP·도메인)를 볼 수 있는 위치. DNS 조회는 Cloudflare가 봄 |
| 키 보관 | 설정 재발급을 위해 클라이언트 개인키를 서버(`/etc/vpnctl`, root 전용)에 보관 → 서버가 털리면 전체 키 교체 필요 |
| 익명성 | VPN은 "통신사·와이파이로부터의 보호"이지 익명화 도구가 아님. 서비스에 로그인하면 그대로 식별됨 |

## 면책
개인 학습·프라이버시 목적의 프로젝트입니다. VPN을 사용해도 접속한 서비스의 약관과 각국 법률은 그대로 적용됩니다.

## License
MIT

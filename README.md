# Private Tunnel

오라클 클라우드 무료 서버에 올리는 **개인용 WireGuard VPN** 과 기기 관리 도구(`vpnctl`).
서버 → DNS 구간도 DNS-over-TLS로 암호화한다. 크롬 프록시 확장은 부가 기능이다.

## Architecture

```mermaid
flowchart LR
    subgraph C["📱 클라이언트"]
        A["iPhone · iPad · Mac<br/>WireGuard 앱"]
        B["Chrome<br/>Proxy 확장 (선택)"]
    end

    subgraph S["☁️ Oracle Cloud 서버 (Ubuntu)"]
        WG["WireGuard<br/>(vpnctl로 관리)"]
        DNS["암호화 DNS<br/>systemd-resolved"]
        PX["HTTPS 프록시 (선택)<br/>Node.js"]
        WG --> DNS
    end

    subgraph I["🌐 인터넷"]
        WEB(("웹사이트"))
        CF["Cloudflare DNS<br/>1.1.1.1"]
    end

    A -- "UDP 51820 · 암호화 터널" --> WG
    B -- "TCP 443 · TLS" --> PX
    WG -- "NAT" --> WEB
    PX --> WEB
    DNS -- "DNS-over-TLS · 853" --> CF
```

- **VPN 경로**: 기기 → WireGuard 터널 → 서버에서 NAT → 인터넷. DNS 질의는 서버가 받아 DNS-over-TLS로만 전송
- **프록시 경로 (선택)**: 크롬만 HTTPS 프록시를 거쳐 나감

## 구성

| 폴더 | 설명 | 기술 |
|---|---|---|
| [`server/vpn`](server/vpn) | WireGuard 서버 설치·기기 관리 CLI (`vpnctl`), 암호화 DNS | Python 3 (표준 라이브러리) |
| [`server/proxy`](server/proxy) | (선택) 크롬 확장용 HTTPS 프록시 | Node.js |
| [`extension`](extension) | (선택) 크롬 프록시 전환 확장 | Chrome MV3 |
| [`docs`](docs) | 오라클 무료 서버 설정 가이드 | |

## 빠른 시작

```bash
# 서버 (Ubuntu)
cd server/vpn
sudo ./install.sh --endpoint <도메인>
sudo vpnctl add iphone        # QR 코드 출력 → WireGuard 앱에서 스캔
```

| 명령 | 설명 |
|---|---|
| `vpnctl add <이름>` | 기기 추가 + QR 코드 |
| `vpnctl remove <이름>` | 기기 삭제 (즉시 차단) |
| `vpnctl list` / `status` | 기기 목록 / 접속 상태 |

서버 준비 과정은 [docs/oracle-setup.md](docs/oracle-setup.md) 참고.

## 테스트

```bash
cd server/vpn && python3 -m unittest discover -s tests
cd server/proxy && npm test
```

## License

MIT

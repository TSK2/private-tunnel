# vpnctl — 개인 VPN 서버 관리 도구

WireGuard 서버를 설치하고 기기(아이폰·아이패드·맥)를 추가·삭제하는 CLI.
Python 표준 라이브러리만 사용 (의존성 없음). 프로토콜을 플러그인 구조로 분리해서 IKEv2 등을 나중에 추가할 수 있다.

## 설치 (Ubuntu 서버)
```bash
git clone https://github.com/<계정>/<저장소>.git
cd <저장소>/server/vpn
sudo ./install.sh --endpoint myvpn.duckdns.org
```
> 오라클 클라우드는 콘솔의 **VCN → Security List**에도 `UDP 51820` 인바운드 규칙을 추가해야 한다. (서버 내부 iptables는 install.sh가 처리)

## 사용법
```bash
sudo vpnctl add iphone          # 기기 추가 + QR 코드 출력 → WireGuard 앱에서 스캔
sudo vpnctl add macbook --no-qr --split 10.0.0.0/8   # 특정 대역만 VPN
sudo vpnctl show macbook --out ~/export              # .conf 파일로 저장 (맥 WireGuard 앱에서 가져오기)
sudo vpnctl list                # 기기 목록
sudo vpnctl status              # 연결 상태 (마지막 접속, 송수신량)
sudo vpnctl remove iphone       # 기기 삭제 → 즉시 접속 차단
```

## 구조
```
vpnctl/
├── cli.py               명령 처리 (프로토콜과 무관)
├── store.py             /etc/vpnctl/config.json, clients.json (0600)
├── system.py            명령 실행기(Runner), 경로, 방화벽, IP 포워딩
└── protocols/
    ├── base.py          Protocol 인터페이스 ← 새 프로토콜은 이걸 구현
    ├── wireguard.py     WireGuard 구현
    └── ikev2.py         IKEv2 자리 (미구현, 구현 계획 주석 포함)
```

### 새 프로토콜 추가 방법
1. `protocols/base.py`의 `Protocol`을 상속해서 `packages / ports / setup / apply / status / add_client / client_artifact` 구현
2. `protocols/__init__.py`의 `REGISTRY`에 등록
3. `store.DEFAULT_CONFIG["protocols"]`에 기본 설정 추가
4. `sudo vpnctl init --endpoint ... --protocols wireguard,<새 프로토콜>`

클라이언트는 프로토콜과 무관한 "기기" 단위로 저장되고, 프로토콜별 데이터는 `client.protocols.<이름>`에 따로 들어간다.
그래서 `vpnctl add iphone` 한 번으로 활성화된 모든 프로토콜의 설정이 함께 만들어진다.

## 보안 설계
| 항목 | 내용 |
|---|---|
| 키 파일 | 서버 키·클라이언트 키·설정 모두 `0600`, 원자적 쓰기 |
| PresharedKey | 기기마다 추가 대칭키 (WireGuard 권장 옵션) |
| 클라이언트 격리 | VPN 기기끼리 서로 접근 불가 (`FORWARD -i wg0 -o wg0 DROP`) |
| 암호화 DNS | 서버 systemd-resolved 가 VPN 안(10.8.0.1)에서 DNS 를 받고 상위로는 DNS-over-TLS 로만 전송 (TLS 실패 시 평문으로 내려가지 않음). `--no-private-dns` 로 끌 수 있음 |
| IPv6 누출 방지 | 기본 `AllowedIPs = 0.0.0.0/0, ::/0` |
| 무중단 반영 | 기기 추가·삭제 시 `wg syncconf`로 기존 연결 유지 |
| 오라클 iptables | 기본 REJECT 규칙보다 앞에 오도록 항상 `-I`(맨 앞 삽입) 사용 |

## 테스트
```bash
python3 -m unittest discover -s tests -v   # root·WireGuard 없이 실행 (FakeRunner)
```

# 오라클 클라우드 무료 티어에 서버 만들기

## 1. 무료 한도 확인
콘솔 → Governance → **Limits, quotas and usage**
| 항목 | Limit Name | 비고 |
|---|---|---|
| ARM 코어 | `standard-a1-core-count` | Ampere A1 |
| ARM 메모리 | `standard-a1-memory-count` | |
| AMD Micro | `standard-e2-micro-core-count` | 1/8 OCPU, 1GB |
| 디스크 총량 | `total-free-storage-gb-regional` (Block Volume) | 부트 볼륨 포함 |

## 2. 인스턴스 생성
- Image: **Ubuntu 24.04** (A1이면 aarch64 이미지)
- Shape: `VM.Standard.A1.Flex` (1 OCPU / 6GB면 VPN 용도로 충분) — "Out of capacity"면 `VM.Standard.E2.1.Micro`
  - 인기 리전(도쿄 등)은 무료 계정에서 A1이 자주 "Out of capacity" → 실제로 Micro로 시작함
  - Micro 실측: 서버 다운로드 약 30~50Mbps (콘솔 표기 0.48Gbps는 최대치)
- 부트 볼륨: 기본 47GB (남은 무료 디스크 안에서)
- SSH 키: 새로 만들고 개인키는 안전한 곳에 보관

## 3. 네트워크 (VCN Security List) 인바운드 규칙
| 프로토콜 | 포트 | 용도 |
|---|---|---|
| TCP | 22 | SSH (가능하면 내 IP만) |
| UDP | 51820 | WireGuard |
| TCP | 443 | (선택) 크롬 확장용 HTTPS 프록시 |

## 4. 도메인 (DuckDNS)
duckdns.org 로그인 → 서브도메인 생성 → 인스턴스 **공인 IP** 입력

## 5. 설치
```bash
ssh ubuntu@<공인IP>
git clone https://github.com/<계정>/<저장소>.git && cd <저장소>/server/vpn
sudo ./install.sh --endpoint <이름>.duckdns.org
sudo vpnctl add iphone
```

## 주의
- 무료(Free Tier) 계정은 7일간 사용률이 매우 낮은 인스턴스를 **회수**할 수 있음 → 종량제(PAYG) 전환 시 회수 대상 아님 (무료 한도 내 과금 없음, 예산 알림 필수)
- 인스턴스를 **종료(Terminate)**하면 공인 IP가 바뀜 → DuckDNS 주소도 갱신
- 서버 키 백업: `sudo tar czf - /etc/vpnctl /etc/wireguard | gpg -c > vpn-backup.tgz.gpg` (암호화해서 보관) — 서버가 회수돼도 같은 키로 복구하면 사용자들이 설정을 다시 받을 필요 없음
- Micro(1GB RAM)는 스왑을 추가해 두면 apt 업데이트 중 메모리 부족을 피할 수 있음

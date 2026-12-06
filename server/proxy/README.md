# proxy-node (서버)

크롬 확장 프로그램이 접속하는 **HTTPS 포워드 프록시**. 외부 의존성 없음 (Node 20.6+만 있으면 됨).
같은 코드를 VPS(amd64)와 라즈베리파이(arm64)에서 그대로 쓴다. 서버마다 `.env`만 다르게.

## 로컬 테스트 (맥에서)
```bash
npm test                     # 자동 테스트 (인증서 자동 생성, 외부 인터넷 불필요)
```

## VPS / 라즈베리파이에 배포
1. 도메인 준비 → A 레코드를 서버 IP로 (집이면 DuckDNS 같은 DDNS)
2. 인증서 발급: `sudo certbot certonly --standalone -d proxy.example.com`
3. `cp .env.example .env` 후 수정 (PROXY_USERS 비밀번호는 `openssl rand -base64 24`)
4. 실행 (둘 중 하나)
   - Docker: `docker compose up -d --build`
   - systemd: `deploy/proxy-node.service` 주석 참고
5. 방화벽: TCP 443만 열기. 집이면 공유기에서 443 → 라즈베리파이 포트포워딩

## 보안 기본값
- 인증 없는 실행 불가, 비밀번호 연속 실패 시 IP 잠금
- 목적지 포트 80/443만 허용
- 사설망(192.168.x.x 등) 접근 차단 → 집 라즈베리파이를 통해 집 내부망이 노출되는 것 방지
- 인증서 갱신 시 재시작 없이 자동 다시 로드

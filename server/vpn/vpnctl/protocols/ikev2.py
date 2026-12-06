"""IKEv2 (strongSwan) 백엔드 — 자리만 잡아 둔 상태 (미구현).

구현 계획 (Protocol 인터페이스에 맞춰 채우면 CLI 수정 없이 동작):
  packages()        → ["strongswan", "strongswan-swanctl", "libcharon-extra-plugins"]
  ports()           → [("udp", 500), ("udp", 4500)]
  setup()           → 서버 인증서: Let's Encrypt(프록시와 같은 도메인) 재사용
                      /etc/swanctl/conf.d/vpnctl.conf 생성, 가상 IP 풀 10.9.0.0/24
  add_client()      → EAP-MSCHAPv2 계정(사용자명/무작위 비밀번호) 생성
  apply()           → secrets 갱신 후 `swanctl --load-all`
  client_artifact() → Apple 용 .mobileconfig (iPhone/iPad/Mac 설정 → VPN 에 앱 없이 설치)
"""
from __future__ import annotations

from .base import ClientArtifact, Protocol


class IKEv2(Protocol):
    name = "ikev2"
    title = "IKEv2 (strongSwan) - 준비 중"
    experimental = True

    def packages(self):
        return ["strongswan", "strongswan-swanctl", "libcharon-extra-plugins"]

    def ports(self):
        return [("udp", 500), ("udp", 4500)]

    def _todo(self, *_a, **_k):
        raise NotImplementedError("IKEv2 백엔드는 아직 구현되지 않았습니다 (protocols/ikev2.py 참고)")

    setup = _todo
    apply = _todo
    add_client = _todo

    def client_artifact(self, client) -> ClientArtifact:
        self._todo()

    def status(self):
        return {"running": False, "note": "미구현"}

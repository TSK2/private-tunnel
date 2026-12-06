"""서버 설정(config.json)과 클라이언트 목록(clients.json) 저장소.

클라이언트는 프로토콜과 무관한 "사용자/기기" 단위로 저장하고,
프로토콜별 데이터(키, IP, 인증서 등)는 client["protocols"][<이름>] 아래에 둔다.
→ IKEv2 등을 추가해도 저장 구조는 그대로.
"""
from __future__ import annotations

import fcntl
import json
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .system import write_secret

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

DEFAULT_CONFIG = {
    "endpoint": "",                 # 클라이언트가 접속할 주소 (예: myvpn.duckdns.org)
    "dns": ["1.1.1.1", "1.0.0.1"],  # private_dns 를 끌 때 클라이언트에 줄 DNS
    # 암호화 DNS: 서버의 systemd-resolved 가 VPN 내부 IP 에서 DNS 를 받아
    # 상위 DNS 로는 DNS-over-TLS(853) 로만 보낸다. 클라이언트 DNS = 서버 VPN IP.
    "private_dns": {
        "enabled": True,
        "upstreams": ["1.1.1.1#cloudflare-dns.com", "1.0.0.1#cloudflare-dns.com"],
    },
    "protocols": {
        "wireguard": {
            "enabled": True,
            "interface": "wg0",
            "port": 51820,
            "subnet": "10.8.0.0/24",
            "mtu": 1420,
            "keepalive": 25,
        },
        "ikev2": {"enabled": False},
    },
}


def validate_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise ValueError("이름은 소문자/숫자/-/_ 만, 32자 이하 (예: iphone, macbook, ipad-pro)")
    return name


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _deep_merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


class Store:
    def __init__(self, state_dir: Path):
        self.dir = state_dir
        self.config_path = state_dir / "config.json"
        self.clients_path = state_dir / "clients.json"
        self.lock_path = state_dir / ".lock"

    # ── 잠금: 동시에 두 번 실행돼도 파일이 깨지지 않게 ──
    @contextmanager
    def locked(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.lock_path, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    # ── 서버 설정 ──
    def initialized(self) -> bool:
        return self.config_path.exists()

    def load_config(self) -> dict:
        if not self.initialized():
            raise RuntimeError("아직 초기화되지 않음 → 먼저 `vpnctl init --endpoint <도메인>` 실행")
        return _deep_merge(DEFAULT_CONFIG, json.loads(self.config_path.read_text()))

    def save_config(self, cfg: dict) -> None:
        write_secret(self.config_path, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")

    # ── 클라이언트 ──
    def load_clients(self) -> list[dict]:
        if not self.clients_path.exists():
            return []
        return json.loads(self.clients_path.read_text())

    def save_clients(self, clients: list[dict]) -> None:
        write_secret(self.clients_path, json.dumps(clients, indent=2, ensure_ascii=False) + "\n")

    def get(self, name: str) -> dict:
        for c in self.load_clients():
            if c["name"] == name:
                return c
        raise KeyError(f"클라이언트 없음: {name}")

    @staticmethod
    def new_client(name: str) -> dict:
        return {
            "name": validate_name(name),
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "protocols": {},
        }

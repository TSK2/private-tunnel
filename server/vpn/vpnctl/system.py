"""시스템 명령 실행 / 경로 / 방화벽 헬퍼.

모든 시스템 접근은 Runner 와 Paths 를 통해서만 한다.
→ 테스트에서는 FakeRunner + 임시 디렉터리로 바꿔 끼워서 root 없이 검증 가능.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class CommandError(RuntimeError):
    pass


class Runner:
    """실제 명령 실행기."""

    def run(self, cmd: list[str], input: str | None = None, check: bool = True) -> str:
        proc = subprocess.run(cmd, input=input, capture_output=True, text=True)
        if check and proc.returncode != 0:
            raise CommandError(f"$ {shlex.join(cmd)}\n{proc.stderr.strip()}")
        return proc.stdout

    def ok(self, cmd: list[str]) -> bool:
        """명령이 성공(0)하는지만 확인."""
        return subprocess.run(cmd, capture_output=True).returncode == 0


@dataclass
class FakeRunner(Runner):
    """테스트용: 실행하지 않고 기록만 한다. responses 로 출력을 흉내낸다."""

    responses: dict[str, str] = field(default_factory=dict)
    calls: list[list[str]] = field(default_factory=list)
    ok_default: bool = False
    _counter: int = 0

    def run(self, cmd, input=None, check=True):
        self.calls.append(cmd)
        key = " ".join(cmd)
        if cmd[:2] == ["wg", "genkey"] or cmd[:2] == ["wg", "genpsk"]:
            self._counter += 1
            return f"{cmd[1]}-{self._counter:02d}=\n"
        if cmd[:2] == ["wg", "pubkey"]:
            return f"pub({(input or '').strip()})\n"
        for prefix, out in self.responses.items():
            if key.startswith(prefix):
                return out
        return ""

    def ok(self, cmd):
        self.calls.append(cmd)
        return self.ok_default


@dataclass
class Paths:
    """root 를 바꾸면 모든 경로가 그 아래로 이동 (테스트용)."""

    root: Path = Path("/")

    def p(self, path: str) -> Path:
        return self.root / path.lstrip("/")

    @property
    def state_dir(self) -> Path:
        return self.p("/etc/vpnctl")


def write_secret(path: Path, content: str) -> None:
    """0600 권한으로 원자적으로 쓰기 (키가 들어간 파일용)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(content)
    os.replace(tmp, path)


def default_interface(runner: Runner) -> str:
    """인터넷으로 나가는 기본 네트워크 인터페이스 (오라클 Ubuntu 는 보통 enp0s6 / ens3)."""
    out = runner.run(["ip", "-o", "route", "get", "1.1.1.1"])
    parts = out.split()
    if "dev" in parts:
        return parts[parts.index("dev") + 1]
    raise CommandError("기본 네트워크 인터페이스를 찾지 못함")


class Firewall:
    """iptables 기반 방화벽 헬퍼.

    오라클 Ubuntu 이미지는 INPUT/FORWARD 체인 끝에 REJECT 규칙이 있어서
    규칙을 append(-A) 하면 효과가 없다 → 항상 맨 앞에 insert(-I) 한다.
    """

    def __init__(self, runner: Runner):
        self.r = runner

    def _ensure(self, table: str, chain: str, rule: list[str]) -> bool:
        base = ["iptables", "-t", table]
        if self.r.ok(base + ["-C", chain] + rule):
            return False  # 이미 있음
        self.r.run(base + ["-I", chain, "1"] + rule)
        return True

    def open_port(self, proto: str, port: int, comment: str) -> bool:
        return self._ensure("filter", "INPUT", [
            "-p", proto, "--dport", str(port),
            "-m", "comment", "--comment", comment, "-j", "ACCEPT",
        ])

    def persist(self) -> None:
        # iptables-persistent 패키지가 있으면 재부팅 후에도 유지
        if self.r.ok(["which", "netfilter-persistent"]):
            self.r.run(["netfilter-persistent", "save"])


def configure_encrypted_dns(paths: Paths, runner: Runner, listen_ip: str, upstreams: list[str]) -> None:
    """systemd-resolved 를 DNS-over-TLS 전용 리졸버로 설정하고 VPN 내부 IP 에서도 받게 한다.

    DNSOverTLS=yes(엄격 모드): TLS 연결이 안 되면 평문으로 내려가지 않고 실패한다.
    Domains=~. : 모든 도메인 조회에 이 전역 DNS 를 우선 사용 (오라클 기본 DNS 대신).
    """
    conf = paths.p("/etc/systemd/resolved.conf.d/vpnctl-dot.conf")
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(
        "# vpnctl 이 생성 - 암호화 DNS (DNS-over-TLS)\n"
        "[Resolve]\n"
        f"DNS={' '.join(upstreams)}\n"
        "DNSOverTLS=yes\n"
        "Domains=~.\n"
        f"DNSStubListenerExtra={listen_ip}\n"
        "Cache=yes\n"
    )
    runner.run(["systemctl", "restart", "systemd-resolved"])


def enable_ip_forward(paths: Paths, runner: Runner) -> None:
    conf = paths.p("/etc/sysctl.d/99-vpnctl.conf")
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text("net.ipv4.ip_forward=1\nnet.ipv6.conf.all.forwarding=1\n")
    runner.run(["sysctl", "-p", str(conf)])

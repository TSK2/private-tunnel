"""VPN 프로토콜 공통 인터페이스.

새 프로토콜(IKEv2, OpenVPN 등)을 추가하려면:
  1. 이 클래스를 상속한 파일을 protocols/ 에 만들고
  2. protocols/__init__.py 의 REGISTRY 에 등록
  3. store.DEFAULT_CONFIG["protocols"] 에 기본 설정 추가
CLI(add/remove/show/status)는 수정할 필요 없음.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..system import Paths, Runner


@dataclass
class Context:
    config: dict          # 전체 서버 설정 (store.load_config())
    runner: Runner
    paths: Paths
    log: callable = print

    def proto_config(self, name: str) -> dict:
        return self.config["protocols"][name]


@dataclass
class ClientArtifact:
    """클라이언트에게 전달할 설정 파일 (WireGuard .conf, IKEv2 .mobileconfig 등)."""
    filename: str
    content: str
    qr_friendly: bool = False  # QR 코드로 보여줄 수 있는 크기/형식인지


class Protocol(ABC):
    name: str = ""
    title: str = ""
    experimental: bool = False

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.cfg = ctx.proto_config(self.name)

    # ── 서버 측 ──
    @abstractmethod
    def packages(self) -> list[str]:
        """apt 로 설치할 패키지."""

    @abstractmethod
    def ports(self) -> list[tuple[str, int]]:
        """외부에서 열어야 하는 포트 [(proto, port)]. 오라클 VCN 에도 같은 포트를 열어야 함."""

    @abstractmethod
    def setup(self) -> None:
        """최초 서버 설정 (키 생성, 설정 파일 작성, 서비스 시작)."""

    @abstractmethod
    def apply(self, clients: list[dict]) -> None:
        """클라이언트 목록을 서버 설정에 반영 (연결 끊김 없이 다시 로드)."""

    @abstractmethod
    def status(self) -> dict:
        """서비스 상태 요약."""

    # ── 클라이언트 측 ──
    @abstractmethod
    def add_client(self, client: dict, clients: list[dict], options: dict) -> dict:
        """프로토콜별 클라이언트 데이터 생성 → client["protocols"][name] 에 저장될 dict 반환."""

    def remove_client(self, client: dict) -> None:
        """필요하면 인증서 폐기 등. 기본은 apply() 로 충분."""

    @abstractmethod
    def client_artifact(self, client: dict) -> ClientArtifact:
        """클라이언트가 가져갈 설정 파일."""

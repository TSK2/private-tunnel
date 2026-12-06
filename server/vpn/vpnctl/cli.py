"""vpnctl — 개인 VPN 서버 관리 CLI.

  sudo vpnctl init --endpoint myvpn.duckdns.org   # 최초 1회
  sudo vpnctl add iphone                          # 기기 추가 (+ QR 코드 출력)
  sudo vpnctl show iphone --qr                    # 설정 다시 보기
  sudo vpnctl list / status / remove iphone
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .protocols import REGISTRY, Context, enabled_protocols
from .store import DEFAULT_CONFIG, Store, validate_name
from .system import CommandError, Paths, Runner


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def human_ago(sec: int | None) -> str:
    if sec is None:
        return "연결 기록 없음"
    if sec < 60:
        return f"{sec}초 전"
    if sec < 3600:
        return f"{sec // 60}분 전"
    if sec < 86400:
        return f"{sec // 3600}시간 전"
    return f"{sec // 86400}일 전"


class App:
    def __init__(self, paths: Paths, runner: Runner, out=sys.stdout):
        self.paths, self.runner, self.out = paths, runner, out
        self.store = Store(paths.state_dir)

    def echo(self, *a):
        print(*a, file=self.out)

    def ctx(self) -> Context:
        return Context(config=self.store.load_config(), runner=self.runner, paths=self.paths, log=self.echo)

    def _select(self, ctx, only: str | None):
        protos = enabled_protocols(ctx)
        if only:
            protos = [p for p in protos if p.name == only]
            if not protos:
                raise RuntimeError(f"활성화되지 않은 프로토콜: {only}")
        return protos

    # ── 명령 ──
    def init(self, endpoint: str, protocols: list[str], dns: list[str] | None, install: bool,
             private_dns: bool = True):
        with self.store.locked():
            cfg = self.store.load_config() if self.store.initialized() else json.loads(json.dumps(DEFAULT_CONFIG))
            cfg["endpoint"] = endpoint
            if dns:
                cfg["dns"] = dns
            cfg.setdefault("private_dns", json.loads(json.dumps(DEFAULT_CONFIG["private_dns"])))
            cfg["private_dns"]["enabled"] = private_dns
            for name in REGISTRY:
                cfg["protocols"].setdefault(name, {})["enabled"] = name in protocols
            self.store.save_config(cfg)
            ctx = Context(config=cfg, runner=self.runner, paths=self.paths, log=self.echo)
            for p in enabled_protocols(ctx):
                if install:
                    self.echo(f"[{p.title}] 패키지 설치: {' '.join(p.packages())}")
                    self.runner.run(["apt-get", "install", "-y", *p.packages()])
                self.echo(f"[{p.title}] 서버 설정 중…")
                p.setup()
                p.apply(self.store.load_clients())
            self.store.save_config(cfg)  # setup 중 채워진 값(egress 등) 저장
        self.echo("\n✅ 초기화 완료")
        self.echo("⚠️  오라클 콘솔의 VCN Security List(보안 목록)에도 아래 포트를 열어야 합니다:")
        for p in enabled_protocols(ctx):
            for proto, port in p.ports():
                self.echo(f"   - {proto.upper()} {port}  ({p.title})")

    def add(self, name: str, allowed_ips: str | None, only: str | None, qr: bool):
        validate_name(name)
        with self.store.locked():
            ctx = self.ctx()
            clients = self.store.load_clients()
            if any(c["name"] == name for c in clients):
                raise RuntimeError(f"이미 있는 이름: {name}")
            client = self.store.new_client(name)
            protos = self._select(ctx, only)
            for p in protos:
                client["protocols"][p.name] = p.add_client(client, clients, {"allowed_ips": allowed_ips})
            clients.append(client)
            for p in protos:
                p.apply(clients)
            self.store.save_clients(clients)
        self.echo(f"✅ '{name}' 추가됨")
        self.show(name, only, qr=qr, out_dir=None)

    def remove(self, name: str):
        with self.store.locked():
            ctx = self.ctx()
            clients = self.store.load_clients()
            target = next((c for c in clients if c["name"] == name), None)
            if not target:
                raise RuntimeError(f"클라이언트 없음: {name}")
            clients.remove(target)
            for p in enabled_protocols(ctx):
                if p.name in target["protocols"]:
                    p.remove_client(target)
                    p.apply(clients)
            self.store.save_clients(clients)
        self.echo(f"🗑  '{name}' 삭제됨 (해당 기기는 더 이상 접속 불가)")

    def show(self, name: str, only: str | None, qr: bool, out_dir: str | None):
        ctx = self.ctx()
        client = self.store.get(name)
        for p in self._select(ctx, only):
            if p.name not in client["protocols"]:
                continue
            art = p.client_artifact(client)
            self.echo(f"\n── {p.title}: {art.filename} ──")
            if out_dir:
                dest = Path(out_dir) / art.filename
                dest.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(art.content)
                self.echo(f"저장됨: {dest}")
            else:
                self.echo(art.content)
            if qr and art.qr_friendly:
                self.echo("휴대폰 WireGuard 앱 → + → QR 코드 스캔:")
                self.echo(self.runner.run(["qrencode", "-t", "ansiutf8"], input=art.content))

    def list(self):
        clients = self.store.load_clients()
        if not clients:
            self.echo("등록된 기기 없음 → `vpnctl add <이름>`")
            return
        self.echo(f"{'이름':<16}{'프로토콜':<22}{'주소':<14}생성일")
        for c in clients:
            protos = ",".join(c["protocols"])
            addr = c["protocols"].get("wireguard", {}).get("address", "-")
            self.echo(f"{c['name']:<16}{protos:<22}{addr:<14}{c['created'][:10]}")

    def status(self):
        ctx = self.ctx()
        clients = self.store.load_clients()
        self.echo(f"endpoint: {ctx.config['endpoint']}")
        for p in enabled_protocols(ctx):
            st = p.status()
            self.echo(f"\n[{p.title}] {'🟢 실행 중' if st.get('running') else '🔴 중지됨'}")
            peers = st.get("peers", {})
            for c in clients:
                d = c["protocols"].get(p.name)
                if not d:
                    continue
                info = peers.get(d.get("public_key"), {})
                self.echo(f"  {c['name']:<14} {human_ago(info.get('last_handshake_sec')):<12}"
                          f" ↓{human_bytes(info.get('rx', 0))} ↑{human_bytes(info.get('tx', 0))}")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vpnctl", description="개인 VPN 서버 관리 (WireGuard, 확장 가능)")
    ap.add_argument("--version", action="version", version=f"vpnctl {__version__}")
    ap.add_argument("--root", default=os.environ.get("VPNCTL_ROOT", "/"), help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="서버 초기 설정")
    s.add_argument("--endpoint", required=True, help="클라이언트가 접속할 도메인 (예: myvpn.duckdns.org)")
    s.add_argument("--protocols", default="wireguard", help=f"쉼표 구분: {','.join(REGISTRY)}")
    s.add_argument("--dns", help="클라이언트 DNS (쉼표 구분, 기본 1.1.1.1,1.0.0.1)")
    s.add_argument("--no-install", action="store_true", help="apt 패키지 설치 건너뛰기")
    s.add_argument("--no-private-dns", action="store_true",
                   help="암호화 DNS(서버 DoT 리졸버) 끄기 → 클라이언트가 --dns 서버를 직접 사용")

    s = sub.add_parser("add", help="기기 추가")
    s.add_argument("name")
    s.add_argument("--split", metavar="CIDRS", help="이 대역만 VPN 으로 (기본: 전체 트래픽)")
    s.add_argument("--protocol", help="특정 프로토콜에만 추가")
    s.add_argument("--no-qr", action="store_true")

    s = sub.add_parser("remove", help="기기 삭제")
    s.add_argument("name")

    s = sub.add_parser("show", help="기기 설정 보기")
    s.add_argument("name")
    s.add_argument("--protocol")
    s.add_argument("--qr", action="store_true", help="QR 코드 출력")
    s.add_argument("--out", metavar="DIR", help="설정 파일로 저장")

    sub.add_parser("list", help="기기 목록")
    sub.add_parser("status", help="서비스·연결 상태")
    return ap


def main(argv=None, runner: Runner | None = None, out=sys.stdout) -> int:
    args = build_parser().parse_args(argv)
    app = App(Paths(Path(args.root)), runner or Runner(), out=out)
    if args.root == "/" and os.geteuid() != 0 and args.cmd not in ("list",):
        print("root 권한이 필요합니다: sudo vpnctl ...", file=sys.stderr)
        return 1
    try:
        if args.cmd == "init":
            protos = [p.strip() for p in args.protocols.split(",") if p.strip()]
            unknown = set(protos) - set(REGISTRY)
            if unknown:
                raise RuntimeError(f"알 수 없는 프로토콜: {', '.join(unknown)}")
            dns = [d.strip() for d in args.dns.split(",")] if args.dns else None
            app.init(args.endpoint, protos, dns, install=not args.no_install,
                     private_dns=not args.no_private_dns)
        elif args.cmd == "add":
            app.add(args.name, args.split, args.protocol, qr=not args.no_qr)
        elif args.cmd == "remove":
            app.remove(args.name)
        elif args.cmd == "show":
            app.show(args.name, args.protocol, qr=args.qr, out_dir=args.out)
        elif args.cmd == "list":
            app.list()
        elif args.cmd == "status":
            app.status()
    except (RuntimeError, ValueError, KeyError, CommandError, NotImplementedError) as e:
        msg = e.args[0] if isinstance(e, KeyError) and e.args else e
        print(f"❌ {msg}", file=sys.stderr)
        return 1
    return 0

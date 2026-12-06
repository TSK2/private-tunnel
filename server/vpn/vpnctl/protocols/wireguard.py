"""WireGuard 백엔드 (wg / wg-quick 사용)."""
from __future__ import annotations

import ipaddress
import time

from ..system import (Firewall, configure_encrypted_dns, default_interface,
                      enable_ip_forward, write_secret)
from .base import ClientArtifact, Protocol

FULL_TUNNEL = "0.0.0.0/0, ::/0"  # ::/0 도 넣어야 IPv6 로 실제 IP 가 새지 않음


class WireGuard(Protocol):
    name = "wireguard"
    title = "WireGuard"

    # ── 경로 ──
    @property
    def iface(self) -> str:
        return self.cfg["interface"]

    @property
    def conf_path(self):
        return self.ctx.paths.p(f"/etc/wireguard/{self.iface}.conf")

    @property
    def key_path(self):
        return self.ctx.paths.p(f"/etc/wireguard/{self.iface}.key")

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.ip_network(self.cfg["subnet"])

    @property
    def server_ip(self):
        return next(self.network.hosts())  # x.x.x.1

    # ── Protocol 구현 ──
    def packages(self):
        return ["wireguard", "wireguard-tools", "qrencode"]

    def ports(self):
        return [("udp", int(self.cfg["port"]))]

    def _genkey(self) -> str:
        return self.ctx.runner.run(["wg", "genkey"]).strip()

    def _pubkey(self, private: str) -> str:
        return self.ctx.runner.run(["wg", "pubkey"], input=private + "\n").strip()

    def server_private_key(self) -> str:
        if not self.key_path.exists():
            write_secret(self.key_path, self._genkey() + "\n")
        return self.key_path.read_text().strip()

    def server_public_key(self) -> str:
        return self._pubkey(self.server_private_key())

    def setup(self):
        r = self.ctx.runner
        enable_ip_forward(self.ctx.paths, r)
        self.cfg.setdefault("egress", default_interface(r))
        self.server_private_key()
        fw = Firewall(r)
        for proto, port in self.ports():
            fw.open_port(proto, port, "vpnctl-wireguard")
        fw.persist()
        self.apply([])
        if self.private_dns:
            # wg0 가 올라온 뒤에 resolved 를 재시작해야 10.8.0.1:53 에 바인딩된다
            configure_encrypted_dns(self.ctx.paths, self.ctx.runner, str(self.server_ip),
                                    self.ctx.config["private_dns"]["upstreams"])

    @property
    def private_dns(self) -> bool:
        return bool(self.ctx.config.get("private_dns", {}).get("enabled"))

    def _post_rules(self) -> tuple[str, str]:
        """wg-quick PostUp/PostDown: 포워딩 허용, NAT, MSS 보정, 클라이언트 간 격리.

        -I(맨 앞 삽입)로 넣으므로 나중에 넣은 규칙이 먼저 평가된다.
        """
        sub, out = self.cfg["subnet"], self.cfg["egress"]
        rules = [
            ("filter", f"FORWARD -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT"),
            ("filter", f"FORWARD -i %i -o {out} -j ACCEPT"),
            ("nat", f"POSTROUTING -s {sub} -o {out} -j MASQUERADE"),
            ("mangle", "FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu"),
        ]
        if self.private_dns:
            # VPN 내부에서만 서버 DNS(53) 허용 — 오라클 INPUT REJECT 보다 앞
            rules += [
                ("filter", "INPUT -i %i -p udp --dport 53 -j ACCEPT"),
                ("filter", "INPUT -i %i -p tcp --dport 53 -j ACCEPT"),
            ]
        if self.cfg.get("client_isolation", True):
            rules.append(("filter", "FORWARD -i %i -o %i -j DROP"))
        up = "; ".join(f"iptables -t {t} -I {r.split(' ', 1)[0]} 1 {r.split(' ', 1)[1]}" for t, r in rules)
        down = "; ".join(f"iptables -t {t} -D {r}" for t, r in rules)
        return up, down

    def render_server_conf(self, clients: list[dict]) -> str:
        up, down = self._post_rules()
        if self.private_dns:
            # 재부팅 시 resolved 가 wg0 보다 먼저 떠서 10.8.0.1 바인딩을 놓치는 것 방지
            up += "; systemctl try-restart systemd-resolved"
        lines = [
            "# vpnctl 이 생성한 파일 - 직접 수정하지 말 것 (vpnctl 명령 사용)",
            "[Interface]",
            f"Address = {self.server_ip}/{self.network.prefixlen}",
            f"ListenPort = {self.cfg['port']}",
            f"PrivateKey = {self.server_private_key()}",
            f"PostUp = {up}",
            f"PostDown = {down}",
        ]
        for c in clients:
            d = c["protocols"].get(self.name)
            if not d or d.get("disabled"):
                continue
            lines += [
                "",
                f"# {c['name']}",
                "[Peer]",
                f"PublicKey = {d['public_key']}",
                f"PresharedKey = {d['preshared_key']}",
                f"AllowedIPs = {d['address']}/32",
            ]
        return "\n".join(lines) + "\n"

    def apply(self, clients):
        r = self.ctx.runner
        write_secret(self.conf_path, self.render_server_conf(clients))
        if r.ok(["ip", "link", "show", self.iface]):
            # 실행 중이면 기존 연결을 끊지 않고 peer 목록만 갱신
            stripped = r.run(["wg-quick", "strip", self.iface])
            tmp = self.ctx.paths.p(f"/etc/wireguard/.{self.iface}.sync")
            write_secret(tmp, stripped)
            try:
                r.run(["wg", "syncconf", self.iface, str(tmp)])
            finally:
                tmp.unlink(missing_ok=True)
        else:
            r.run(["systemctl", "enable", "--now", f"wg-quick@{self.iface}"])

    def _next_address(self, clients) -> str:
        used = {str(self.server_ip)}
        for c in clients:
            d = c["protocols"].get(self.name)
            if d:
                used.add(d["address"])
        for host in self.network.hosts():
            if str(host) not in used:
                return str(host)
        raise RuntimeError(f"{self.cfg['subnet']} 대역에 남은 IP 가 없음")

    def add_client(self, client, clients, options):
        private = self._genkey()
        return {
            "address": self._next_address(clients),
            "private_key": private,
            "public_key": self._pubkey(private),
            "preshared_key": self.ctx.runner.run(["wg", "genpsk"]).strip(),
            "allowed_ips": options.get("allowed_ips") or FULL_TUNNEL,
        }

    def client_artifact(self, client):
        d = client["protocols"][self.name]
        endpoint = self.ctx.config["endpoint"]
        if not endpoint:
            raise RuntimeError("endpoint 가 비어 있음 → `vpnctl init --endpoint <도메인>`")
        text = "\n".join([
            "[Interface]",
            f"PrivateKey = {d['private_key']}",
            f"Address = {d['address']}/32",
            f"DNS = {self.server_ip if self.private_dns else ', '.join(self.ctx.config['dns'])}",
            f"MTU = {self.cfg['mtu']}",
            "",
            "[Peer]",
            f"PublicKey = {self.server_public_key()}",
            f"PresharedKey = {d['preshared_key']}",
            f"Endpoint = {endpoint}:{self.cfg['port']}",
            f"AllowedIPs = {d['allowed_ips']}",
            f"PersistentKeepalive = {self.cfg['keepalive']}",
        ]) + "\n"
        return ClientArtifact(filename=f"{client['name']}.conf", content=text, qr_friendly=True)

    def status(self):
        r = self.ctx.runner
        if not r.ok(["ip", "link", "show", self.iface]):
            return {"running": False}
        # wg show <iface> dump: 첫 줄은 인터페이스, 이후 peer 한 줄씩 (탭 구분)
        lines = r.run(["wg", "show", self.iface, "dump"]).strip().splitlines()[1:]
        peers = {}
        now = int(time.time())
        for line in lines:
            f = line.split("\t")
            if len(f) < 7:
                continue
            hs = int(f[4])
            peers[f[0]] = {
                "endpoint": None if f[2] == "(none)" else f[2],
                "last_handshake_sec": None if hs == 0 else now - hs,
                "rx": int(f[5]),
                "tx": int(f[6]),
            }
        return {"running": True, "port": self.cfg["port"], "peers": peers}

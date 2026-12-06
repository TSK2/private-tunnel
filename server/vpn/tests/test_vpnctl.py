"""root·실제 WireGuard 없이 돌아가는 단위 테스트.  실행: python3 -m unittest discover -s tests"""
import io
import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vpnctl.cli import main  # noqa: E402
from vpnctl.system import FakeRunner  # noqa: E402

IP_ROUTE = "1.1.1.1 via 10.0.0.1 dev enp0s6 src 10.0.0.23 uid 0\n"


class VpnctlTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.runner = FakeRunner(responses={"ip -o route get": IP_ROUTE, "qrencode": "[QR]\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, expect=0):
        out, err = io.StringIO(), io.StringIO()
        old = sys.stderr
        sys.stderr = err
        try:
            code = main(["--root", str(self.root), *args], runner=self.runner, out=out)
        finally:
            sys.stderr = old
        self.assertEqual(code, expect, f"stdout={out.getvalue()}\nstderr={err.getvalue()}")
        return out.getvalue() + err.getvalue()

    def init(self):
        return self.run_cli("init", "--endpoint", "myvpn.duckdns.org", "--no-install")

    def wg_conf(self):
        return (self.root / "etc/wireguard/wg0.conf").read_text()

    # ── 테스트 ──
    def test_init_creates_server_config_and_firewall(self):
        out = self.init()
        self.assertIn("UDP 51820", out)
        conf = self.wg_conf()
        self.assertIn("Address = 10.8.0.1/24", conf)
        self.assertIn("ListenPort = 51820", conf)
        self.assertIn("MASQUERADE", conf)
        self.assertIn("-o enp0s6", conf)                     # 기본 인터페이스 자동 감지
        cmds = [" ".join(c) for c in self.runner.calls]
        self.assertTrue(any("iptables -t filter -I INPUT 1 -p udp --dport 51820" in c for c in cmds))
        self.assertTrue(any(c == "systemctl enable --now wg-quick@wg0" for c in cmds))
        self.assertFalse(any(c.startswith("apt-get") for c in cmds))  # --no-install

    def test_secret_files_are_0600(self):
        self.init()
        for p in ["etc/wireguard/wg0.conf", "etc/wireguard/wg0.key", "etc/vpnctl/config.json"]:
            mode = stat.S_IMODE((self.root / p).stat().st_mode)
            self.assertEqual(mode, 0o600, p)

    def test_add_allocates_sequential_ips_and_peers(self):
        self.init()
        self.run_cli("add", "iphone")
        self.run_cli("add", "macbook", "--no-qr")
        clients = json.loads((self.root / "etc/vpnctl/clients.json").read_text())
        self.assertEqual([c["protocols"]["wireguard"]["address"] for c in clients], ["10.8.0.2", "10.8.0.3"])
        conf = self.wg_conf()
        self.assertIn("# iphone", conf)
        self.assertIn("AllowedIPs = 10.8.0.3/32", conf)

    def test_client_config_full_tunnel(self):
        self.init()
        out = self.run_cli("add", "iphone")
        self.assertIn("Endpoint = myvpn.duckdns.org:51820", out)
        self.assertIn("AllowedIPs = 0.0.0.0/0, ::/0", out)
        self.assertIn("DNS = 10.8.0.1", out)          # 암호화 DNS: 서버 VPN IP 사용
        self.assertIn("PersistentKeepalive = 25", out)
        self.assertIn("[QR]", out)

    def test_encrypted_dns_setup(self):
        self.init()
        conf = (self.root / "etc/systemd/resolved.conf.d/vpnctl-dot.conf").read_text()
        self.assertIn("DNSOverTLS=yes", conf)
        self.assertIn("DNS=1.1.1.1#cloudflare-dns.com 1.0.0.1#cloudflare-dns.com", conf)
        self.assertIn("DNSStubListenerExtra=10.8.0.1", conf)
        wg = self.wg_conf()
        self.assertIn("INPUT 1 -i %i -p udp --dport 53 -j ACCEPT", wg)
        self.assertIn("systemctl try-restart systemd-resolved", wg)
        cmds = [" ".join(c) for c in self.runner.calls]
        self.assertIn("systemctl restart systemd-resolved", cmds)

    def test_private_dns_off(self):
        self.run_cli("init", "--endpoint", "x.duckdns.org", "--no-install", "--no-private-dns")
        out = self.run_cli("add", "pc", "--no-qr")
        self.assertIn("DNS = 1.1.1.1, 1.0.0.1", out)
        self.assertNotIn("dport 53", self.wg_conf())
        self.assertFalse((self.root / "etc/systemd/resolved.conf.d/vpnctl-dot.conf").exists())

    def test_split_tunnel(self):
        self.init()
        out = self.run_cli("add", "ipad", "--split", "10.0.0.0/8", "--no-qr")
        self.assertIn("AllowedIPs = 10.0.0.0/8", out)

    def test_remove_frees_ip_and_peer(self):
        self.init()
        self.run_cli("add", "a", "--no-qr")
        self.run_cli("add", "b", "--no-qr")
        self.run_cli("remove", "a")
        self.assertNotIn("# a\n", self.wg_conf())
        self.run_cli("add", "c", "--no-qr")
        clients = json.loads((self.root / "etc/vpnctl/clients.json").read_text())
        self.assertEqual({c["name"]: c["protocols"]["wireguard"]["address"] for c in clients},
                         {"b": "10.8.0.3", "c": "10.8.0.2"})   # 빈 IP 재사용

    def test_live_reload_when_interface_up(self):
        self.init()
        self.runner.ok_default = True  # wg0 가 이미 떠 있는 상황
        self.run_cli("add", "x", "--no-qr")
        cmds = [" ".join(c) for c in self.runner.calls]
        self.assertTrue(any(c.startswith("wg syncconf wg0") for c in cmds))

    def test_duplicate_and_invalid_names(self):
        self.init()
        self.run_cli("add", "iphone", "--no-qr")
        self.assertIn("이미 있는 이름", self.run_cli("add", "iphone", expect=1))
        self.assertIn("소문자", self.run_cli("add", "My Phone", expect=1))

    def test_requires_init(self):
        self.assertIn("초기화되지 않음", self.run_cli("add", "x", expect=1))

    def test_show_out_writes_file(self):
        self.init()
        self.run_cli("add", "iphone", "--no-qr")
        self.run_cli("show", "iphone", "--out", str(self.root / "export"))
        f = self.root / "export/iphone.conf"
        self.assertTrue(f.exists())
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)

    def test_ikev2_placeholder_fails_cleanly(self):
        out = self.run_cli("init", "--endpoint", "x.duckdns.org", "--protocols", "wireguard,ikev2",
                           "--no-install", expect=1)
        self.assertIn("IKEv2", out)

    def test_status_parses_wg_dump(self):
        self.init()
        self.run_cli("add", "iphone", "--no-qr")
        pub = json.loads((self.root / "etc/vpnctl/clients.json").read_text())[0]["protocols"]["wireguard"]["public_key"]
        self.runner.ok_default = True
        self.runner.responses["wg show wg0 dump"] = (
            "priv\tpub\t51820\toff\n"
            f"{pub}\tpsk\t1.2.3.4:5555\t10.8.0.2/32\t0\t2048\t4096\t25\n")
        out = self.run_cli("status")
        self.assertIn("실행 중", out)
        self.assertIn("iphone", out)
        self.assertIn("↓2.0KB", out)


if __name__ == "__main__":
    unittest.main()

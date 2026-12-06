// 목적지 검사: 허용 포트, 사설/특수 IP 차단 (SSRF·내부망 접근 방지)
import dns from 'node:dns/promises';
import net from 'node:net';

const blocked = new net.BlockList();
// IPv4
for (const [addr, prefix] of [
  ['0.0.0.0', 8], ['10.0.0.0', 8], ['100.64.0.0', 10], ['127.0.0.0', 8],
  ['169.254.0.0', 16], ['172.16.0.0', 12], ['192.0.0.0', 24], ['192.168.0.0', 16],
  ['198.18.0.0', 15], ['224.0.0.0', 4], ['240.0.0.0', 4],
]) blocked.addSubnet(addr, prefix, 'ipv4');
// IPv6
for (const [addr, prefix] of [
  ['::', 128], ['::1', 128], ['fc00::', 7], ['fe80::', 10], ['ff00::', 8],
]) blocked.addSubnet(addr, prefix, 'ipv6');

export function isPrivateIp(ip) {
  const fam = net.isIP(ip);
  if (fam === 4) return blocked.check(ip, 'ipv4');
  if (fam === 6) {
    const mapped = /^::ffff:(\d+\.\d+\.\d+\.\d+)$/i.exec(ip);
    if (mapped) return blocked.check(mapped[1], 'ipv4');
    return blocked.check(ip, 'ipv6');
  }
  return true; // 알 수 없는 형식은 차단
}

export class GuardError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

/**
 * 목적지를 검사하고, 접속할 IP 를 결정해서 돌려준다.
 * DNS 를 여기서 한 번만 풀고 그 IP 로 직접 접속 → DNS 리바인딩 우회 방지.
 */
export async function resolveTarget(host, port, { allowedPorts, allowPrivate }) {
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new GuardError(400, `잘못된 포트: ${port}`);
  if (!allowedPorts.has(port)) throw new GuardError(403, `허용되지 않은 포트: ${port}`);

  const h = host.replace(/^\[|\]$/g, '');
  let addrs;
  if (net.isIP(h)) addrs = [{ address: h, family: net.isIP(h) }];
  else {
    try { addrs = await dns.lookup(h, { all: true }); }
    catch { throw new GuardError(502, `DNS 조회 실패: ${h}`); }
  }
  const ok = allowPrivate ? addrs : addrs.filter((a) => !isPrivateIp(a.address));
  if (ok.length === 0) throw new GuardError(403, `차단된 목적지(사설/특수 IP): ${h}`);
  // IPv4 우선
  ok.sort((a, b) => a.family - b.family);
  return { ip: ok[0].address, host: h, port };
}

/** "host:port" / "[v6]:port" 파싱 */
export function parseHostPort(s, defPort) {
  const m = /^\[([^\]]+)\](?::(\d+))?$/.exec(s) || /^([^:]+)(?::(\d+))?$/.exec(s);
  if (!m) return null;
  return { host: m[1], port: m[2] ? Number(m[2]) : defPort };
}

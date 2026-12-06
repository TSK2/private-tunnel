// 설정 → PAC 스크립트 문자열 생성
import { serverChain } from './settings.js';

/** PAC 반환값: "HTTPS a:443; HTTPS b:443" (+ "; DIRECT") */
export function proxyString(s) {
  const chain = serverChain(s).map((x) => `${x.scheme} ${x.host}:${x.port}`);
  if (chain.length === 0) return null;
  if (s.failDirect) chain.push('DIRECT');
  return chain.join('; ');
}

export function buildPac(s) {
  const proxy = proxyString(s);
  if (!proxy) return null;
  const cfg = {
    PROXY: proxy,
    MODE: s.mode,
    SITES: s.sites,
    BYPASS: s.bypass,
  };
  // PAC 는 별도 샌드박스에서 실행되므로 값은 JSON 으로 박아 넣는다.
  return `
var CFG = ${JSON.stringify(cfg)};

function match(host, pattern) {
  if (pattern.indexOf('*') >= 0) return shExpMatch(host, pattern);
  return host === pattern || dnsDomainIs(host, '.' + pattern);
}

function isPrivateLiteral(host) {
  if (!/^\\d+\\.\\d+\\.\\d+\\.\\d+$/.test(host)) return false;
  return isInNet(host, '10.0.0.0', '255.0.0.0') ||
         isInNet(host, '172.16.0.0', '255.240.0.0') ||
         isInNet(host, '192.168.0.0', '255.255.0.0') ||
         isInNet(host, '127.0.0.0', '255.0.0.0') ||
         isInNet(host, '169.254.0.0', '255.255.0.0');
}

function FindProxyForURL(url, host) {
  host = host.toLowerCase();
  if (isPlainHostName(host) || isPrivateLiteral(host)) return 'DIRECT';
  for (var i = 0; i < CFG.BYPASS.length; i++) if (match(host, CFG.BYPASS[i])) return 'DIRECT';

  if (CFG.MODE === 'sites') {
    for (var j = 0; j < CFG.SITES.length; j++) if (match(host, CFG.SITES[j])) return CFG.PROXY;
    return 'DIRECT';
  }
  return CFG.PROXY;
}
`;
}

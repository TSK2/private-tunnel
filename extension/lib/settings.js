// 설정 저장소 (chrome.storage.local)
// 서버를 "프로필"로 관리 → 라즈베리파이가 생기면 서버를 하나 추가하기만 하면 됨.

/**
 * @typedef {Object} ProxyServer
 * @property {string} id
 * @property {string} name       표시 이름 (예: "도쿄 VPS", "집 라즈베리파이")
 * @property {'vps'|'raspberrypi'|'other'} kind  서버 종류 (표시·분류용)
 * @property {'HTTPS'|'PROXY'|'SOCKS5'} scheme  PAC 스킴. 운영은 HTTPS 권장 (PROXY=평문 HTTP, 테스트용)
 * @property {string} host
 * @property {number} port
 * @property {string} username
 * @property {string} password
 */

export const DEFAULTS = Object.freeze({
  enabled: false,
  activeId: null,          // 주 서버
  fallbackIds: [],         // 주 서버 장애 시 순서대로 시도할 예비 서버
  mode: 'all',             // 'all' = 전체 프록시(제외 목록만 직접) | 'sites' = 지정 사이트만 프록시
  sites: [],               // mode=sites 일 때 프록시로 보낼 도메인
  bypass: ['localhost', '127.0.0.1', '*.local'], // 항상 직접 연결
  blockWebRTC: true,       // WebRTC 로 실제 IP 노출 방지
  failDirect: false,       // 프록시가 모두 죽으면 직접 연결로 넘어갈지 (false = 킬스위치)
  servers: /** @type {ProxyServer[]} */ ([]),
});

export async function getSettings() {
  const stored = await chrome.storage.local.get(Object.keys(DEFAULTS));
  return { ...structuredClone(DEFAULTS), ...stored };
}

export async function saveSettings(partial) {
  await chrome.storage.local.set(partial);
}

export function newServer(overrides = {}) {
  return {
    id: crypto.randomUUID(),
    name: '새 서버',
    kind: 'vps',
    scheme: 'HTTPS',
    host: '',
    port: 443,
    username: '',
    password: '',
    ...overrides,
  };
}

/** 주 서버 + 예비 서버를 순서대로 (존재하는 것만) */
export function serverChain(s) {
  const byId = new Map(s.servers.map((x) => [x.id, x]));
  const ids = [s.activeId, ...s.fallbackIds.filter((id) => id !== s.activeId)];
  return ids.map((id) => byId.get(id)).filter((x) => x && x.host && x.port);
}

/** 도메인 입력 정리: "https://www.Example.com/path" → "www.example.com" */
export function normalizeDomain(input) {
  let d = String(input).trim().toLowerCase();
  if (!d) return '';
  d = d.replace(/^[a-z]+:\/\//, '').split('/')[0].split(':')[0];
  return d;
}

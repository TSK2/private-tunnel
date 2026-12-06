// 서비스 워커: 설정이 바뀔 때마다 크롬 프록시 설정을 적용하고, 프록시 인증에 응답한다.
import { getSettings, serverChain } from './lib/settings.js';
import { buildPac } from './lib/pac.js';

const SCOPE = { scope: 'regular' };

async function setBadge(text, color) {
  await chrome.action.setBadgeText({ text });
  if (color) await chrome.action.setBadgeBackgroundColor({ color });
}

async function apply() {
  const s = await getSettings();
  const pac = s.enabled ? buildPac(s) : null;

  if (!pac) {
    await chrome.proxy.settings.clear(SCOPE);
    await chrome.privacy.network.webRTCIPHandlingPolicy.clear({});
    await setBadge('', null);
    return;
  }

  await chrome.proxy.settings.set({ value: { mode: 'pac_script', pacScript: { data: pac } }, ...SCOPE });
  if (s.blockWebRTC) {
    await chrome.privacy.network.webRTCIPHandlingPolicy.set({ value: 'disable_non_proxied_udp' });
  } else {
    await chrome.privacy.network.webRTCIPHandlingPolicy.clear({});
  }
  await chrome.storage.session.set({ lastError: null });
  await setBadge(s.mode === 'sites' ? 'SITE' : 'ON', '#2e7d32');
}

// ── 이벤트 리스너 (서비스 워커는 수시로 꺼졌다 켜지므로 최상위에서 동기 등록) ──
chrome.runtime.onInstalled.addListener(apply);
chrome.runtime.onStartup.addListener(apply);
chrome.storage.onChanged.addListener((_changes, area) => { if (area === 'local') apply(); });

chrome.proxy.onProxyError.addListener(async (e) => {
  await chrome.storage.session.set({ lastError: { error: e.error, details: e.details, at: Date.now() } });
  await setBadge('ERR', '#c62828');
});

// ── 프록시 인증 (407 응답 시 자동으로 아이디/비밀번호 제공) ──
const tried = new Set(); // 같은 요청에 대해 무한 재시도 방지

chrome.webRequest.onAuthRequired.addListener(
  (details, callback) => {
    if (!details.isProxy) return callback({});
    if (tried.has(details.requestId)) {
      // 같은 요청에서 두 번째 407 = 비밀번호가 틀림
      chrome.storage.session.set({ lastError: { error: 'AUTH_FAILED', details: `${details.challenger.host} 인증 실패`, at: Date.now() } });
      setBadge('AUTH', '#c62828');
      return callback({ cancel: true });
    }
    tried.add(details.requestId);
    if (tried.size > 1000) tried.clear();

    getSettings().then((s) => {
      const { host, port } = details.challenger;
      const server = serverChain(s).find((x) => x.host.toLowerCase() === host.toLowerCase() && Number(x.port) === port);
      if (!server) return callback({});
      callback({ authCredentials: { username: server.username, password: server.password } });
    });
  },
  { urls: ['<all_urls>'] },
  ['asyncBlocking'],
);

const forget = (d) => tried.delete(d.requestId);
chrome.webRequest.onCompleted.addListener(forget, { urls: ['<all_urls>'] });
chrome.webRequest.onErrorOccurred.addListener(forget, { urls: ['<all_urls>'] });

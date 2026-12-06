import { getSettings, saveSettings, normalizeDomain } from '../lib/settings.js';

const $ = (id) => document.getElementById(id);
const KIND_LABEL = { vps: 'VPS', raspberrypi: '라즈베리파이', other: '기타' };

let currentHost = '';

async function render() {
  const s = await getSettings();
  const { lastError } = await chrome.storage.session.get('lastError');

  $('enabled').checked = s.enabled;
  $('mode').value = s.mode;

  const sel = $('server');
  sel.innerHTML = '';
  if (s.servers.length === 0) {
    sel.add(new Option('등록된 서버 없음 → 설정에서 추가', ''));
    sel.disabled = true;
    $('enabled').disabled = true;
  } else {
    sel.disabled = false;
    $('enabled').disabled = false;
    for (const x of s.servers) sel.add(new Option(`${x.name} (${KIND_LABEL[x.kind] || x.kind})`, x.id));
    sel.value = s.activeId || s.servers[0].id;
  }

  const active = s.servers.find((x) => x.id === s.activeId);
  $('status').textContent = s.enabled && active
    ? `연결됨 → ${active.host}:${active.port}` + (s.fallbackIds.length ? ` (+예비 ${s.fallbackIds.length})` : '')
    : '꺼짐 (직접 연결)';

  $('error').textContent = s.enabled && lastError ? `오류: ${lastError.error} ${lastError.details || ''}` : '';

  // 지정 사이트 모드: 현재 탭 도메인 추가/제거 버튼
  const box = $('siteBox');
  box.style.display = s.mode === 'sites' && currentHost ? '' : 'none';
  if (currentHost) {
    const has = s.sites.includes(currentHost);
    $('toggleSite').textContent = has ? `${currentHost} 목록에서 제거` : `${currentHost} 프록시 목록에 추가`;
    $('toggleSite').dataset.has = has ? '1' : '';
  }
}

$('enabled').addEventListener('change', async (e) => {
  const s = await getSettings();
  const patch = { enabled: e.target.checked };
  if (!s.activeId && s.servers[0]) patch.activeId = s.servers[0].id;
  await saveSettings(patch);
  render();
});

$('server').addEventListener('change', async (e) => {
  await saveSettings({ activeId: e.target.value });
  render();
});

$('mode').addEventListener('change', async (e) => {
  await saveSettings({ mode: e.target.value });
  render();
});

$('toggleSite').addEventListener('click', async () => {
  const s = await getSettings();
  const sites = $('toggleSite').dataset.has
    ? s.sites.filter((d) => d !== currentHost)
    : [...new Set([...s.sites, currentHost])];
  await saveSettings({ sites });
  render();
});

$('checkIp').addEventListener('click', async () => {
  $('ip').textContent = '확인 중…';
  try {
    const r = await fetch('https://api.ipify.org?format=json', { cache: 'no-store' });
    const { ip } = await r.json();
    $('ip').textContent = `외부에서 보이는 IP: ${ip}`;
  } catch (e) {
    $('ip').textContent = `확인 실패: ${e.message}`;
  }
});

$('openOptions').addEventListener('click', () => chrome.runtime.openOptionsPage());

(async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.url && /^https?:/.test(tab.url)) currentHost = normalizeDomain(tab.url);
  } catch { /* 무시 */ }
  render();
})();

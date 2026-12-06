import { getSettings, saveSettings, newServer, normalizeDomain } from '../lib/settings.js';

const $ = (id) => document.getElementById(id);
const KIND_LABEL = { vps: 'VPS', raspberrypi: '라즈베리파이', other: '기타' };
let editingId = null;

function cell(text) {
  const td = document.createElement('td');
  td.textContent = text;
  return td;
}

async function renderServers() {
  const s = await getSettings();
  const tbody = $('serverRows');
  tbody.innerHTML = '';
  if (s.servers.length === 0) {
    const tr = document.createElement('tr');
    const td = cell('아직 서버가 없습니다. "서버 추가"를 눌러 VPS 또는 라즈베리파이를 등록하세요.');
    td.colSpan = 5; td.className = 'muted';
    tr.append(td); tbody.append(tr);
    return;
  }
  for (const x of s.servers) {
    const tr = document.createElement('tr');
    const isActive = x.id === s.activeId;
    tr.append(
      cell(x.name + (isActive ? '  ★주' : '')),
      cell(KIND_LABEL[x.kind] || x.kind),
      cell(`${x.scheme} ${x.host}:${x.port}`),
    );

    const fb = document.createElement('td');
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = s.fallbackIds.includes(x.id);
    cb.addEventListener('change', async () => {
      const cur = await getSettings();
      const ids = cb.checked ? [...cur.fallbackIds, x.id] : cur.fallbackIds.filter((i) => i !== x.id);
      await saveSettings({ fallbackIds: [...new Set(ids)] });
    });
    fb.append(cb);

    const act = document.createElement('td');
    act.className = 'actions';
    const edit = document.createElement('button');
    edit.textContent = '편집';
    edit.addEventListener('click', () => openEditor(x));
    const del = document.createElement('button');
    del.textContent = '삭제'; del.className = 'danger';
    del.addEventListener('click', () => removeServer(x.id));
    act.append(edit, ' ', del);

    tr.append(fb, act);
    tbody.append(tr);
  }
}

function openEditor(server) {
  editingId = server.id;
  $('f-name').value = server.name;
  $('f-kind').value = server.kind;
  $('f-host').value = server.host;
  $('f-port').value = server.port;
  $('f-scheme').value = server.scheme;
  $('f-user').value = server.username;
  $('f-pass').value = server.password;
  $('f-warn').textContent = '';
  $('editor').hidden = false;
  $('f-name').focus();
}

async function removeServer(id) {
  if (!confirm('이 서버를 삭제할까요?')) return;
  const s = await getSettings();
  const servers = s.servers.filter((x) => x.id !== id);
  await saveSettings({
    servers,
    activeId: s.activeId === id ? (servers[0]?.id ?? null) : s.activeId,
    fallbackIds: s.fallbackIds.filter((i) => i !== id),
    enabled: servers.length ? s.enabled : false,
  });
  renderServers();
}

$('addServer').addEventListener('click', () => openEditor(newServer()));
$('cancelEdit').addEventListener('click', () => { $('editor').hidden = true; editingId = null; });

$('saveServer').addEventListener('click', async () => {
  const server = {
    id: editingId,
    name: $('f-name').value.trim() || '이름 없음',
    kind: $('f-kind').value,
    scheme: $('f-scheme').value,
    host: normalizeDomain($('f-host').value),
    port: Number($('f-port').value),
    username: $('f-user').value,
    password: $('f-pass').value,
  };
  if (!server.host) return ($('f-warn').textContent = '호스트를 입력하세요.');
  if (!(server.port >= 1 && server.port <= 65535)) return ($('f-warn').textContent = '포트가 올바르지 않습니다.');
  if (server.scheme === 'HTTPS' && /^\d+\.\d+\.\d+\.\d+$/.test(server.host)) {
    $('f-warn').textContent = '참고: HTTPS 방식은 인증서가 발급된 도메인 이름을 쓰는 것이 일반적입니다.';
  }

  const s = await getSettings();
  const idx = s.servers.findIndex((x) => x.id === server.id);
  const servers = [...s.servers];
  if (idx >= 0) servers[idx] = server; else servers.push(server);
  await saveSettings({ servers, activeId: s.activeId ?? server.id });
  $('editor').hidden = true;
  editingId = null;
  renderServers();
});

function parseList(text) {
  return [...new Set(text.split('\n').map((l) => {
    const t = l.trim().toLowerCase();
    return t.includes('*') ? t : normalizeDomain(t);
  }).filter(Boolean))];
}

async function renderLists() {
  const s = await getSettings();
  $('sites').value = s.sites.join('\n');
  $('bypass').value = s.bypass.join('\n');
  $('blockWebRTC').checked = s.blockWebRTC;
  $('failDirect').checked = s.failDirect;
}

$('saveLists').addEventListener('click', async () => {
  await saveSettings({
    sites: parseList($('sites').value),
    bypass: parseList($('bypass').value),
    blockWebRTC: $('blockWebRTC').checked,
    failDirect: $('failDirect').checked,
  });
  await renderLists();
  $('saved').textContent = '저장됨';
  setTimeout(() => ($('saved').textContent = ''), 1500);
});

renderServers();
renderLists();

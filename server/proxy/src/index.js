// HTTPS 포워드 프록시 서버
//  - 브라우저 ↔ 프록시: TLS (통신사 DPI 는 프록시 도메인만 보게 됨)
//  - HTTPS/WSS 사이트: CONNECT 터널
//  - HTTP 사이트: 절대 URL 요청을 대신 전달
import http from 'node:http';
import https from 'node:https';
import net from 'node:net';
import fs from 'node:fs';
import { loadConfig } from './config.js';
import { createLogger } from './logger.js';
import { createAuth } from './auth.js';
import { resolveTarget, parseHostPort, GuardError } from './netguard.js';

const cfg = loadConfig();
const log = createLogger(cfg.logLevel);
const auth = createAuth(cfg);
const stats = { active: 0, total: 0, startedAt: new Date().toISOString() };

const HOP_BY_HOP = new Set([
  'connection', 'proxy-connection', 'keep-alive', 'proxy-authorization',
  'proxy-authenticate', 'te', 'trailer', 'transfer-encoding', 'upgrade',
]);

function clientIp(sock) {
  return (sock.remoteAddress || '').replace(/^::ffff:/, '');
}

function authFailHeaders(reason) {
  if (reason === 'locked') return { status: 429, headers: {} };
  return { status: 407, headers: { 'Proxy-Authenticate': 'Basic realm="proxy", charset="UTF-8"' } };
}

function rawResponse(sock, status, headers = {}) {
  const text = http.STATUS_CODES[status] || 'Error';
  let out = `HTTP/1.1 ${status} ${text}\r\n`;
  for (const [k, v] of Object.entries(headers)) out += `${k}: ${v}\r\n`;
  out += 'Content-Length: 0\r\nConnection: close\r\n\r\n';
  sock.end(out);
}

// ── CONNECT (https://, wss://) ────────────────────────────────────────
async function handleConnect(req, clientSock, head) {
  const ip = clientIp(clientSock);
  clientSock.on('error', () => {});

  const a = auth.check(req, ip);
  if (!a.ok) {
    if (a.reason !== 'missing') log.warn(`auth ${a.reason} from ${ip}`);
    const { status, headers } = authFailHeaders(a.reason);
    return rawResponse(clientSock, status, headers);
  }

  const target = parseHostPort(req.url, 443);
  if (!target) return rawResponse(clientSock, 400);

  let dest;
  try {
    dest = await resolveTarget(target.host, target.port, cfg);
  } catch (e) {
    const status = e instanceof GuardError ? e.status : 502;
    log.info(`deny ${a.user}@${ip} CONNECT ${req.url}: ${e.message}`);
    return rawResponse(clientSock, status);
  }

  const upstream = net.connect({ host: dest.ip, port: dest.port });
  let established = false;
  stats.active++; stats.total++;

  const connectTimer = setTimeout(() => upstream.destroy(new Error('connect timeout')), cfg.connectTimeoutMs);

  upstream.once('connect', () => {
    clearTimeout(connectTimer);
    established = true;
    clientSock.write('HTTP/1.1 200 Connection Established\r\n\r\n');
    if (head && head.length) upstream.write(head);
    upstream.pipe(clientSock);
    clientSock.pipe(upstream);
    log.debug(`tunnel ${a.user}@${ip} -> ${dest.host}:${dest.port} (${dest.ip})`);
  });

  for (const s of [upstream, clientSock]) {
    s.setTimeout(cfg.idleTimeoutMs, () => s.destroy());
  }

  let closed = false;
  const cleanup = () => {
    if (closed) return;
    closed = true;
    clearTimeout(connectTimer);
    stats.active--;
    upstream.destroy();
    clientSock.destroy();
  };

  upstream.on('error', (e) => {
    if (!established && !clientSock.destroyed) {
      log.info(`upstream fail ${dest.host}:${dest.port}: ${e.message}`);
      rawResponse(clientSock, e.message === 'connect timeout' ? 504 : 502);
    }
    cleanup();
  });
  upstream.on('close', cleanup);
  clientSock.on('close', cleanup);
}

// ── 일반 HTTP 요청 (http:// 사이트, 헬스체크) ──────────────────────────
async function handleRequest(req, res) {
  const ip = clientIp(req.socket);

  // 프록시가 아닌 직접 요청: 헬스체크만 응답
  if (!/^https?:\/\//i.test(req.url)) {
    if (req.url === '/healthz') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ ok: true, node: cfg.nodeName }));
    }
    res.writeHead(404); return res.end();
  }

  const a = auth.check(req, ip);
  if (!a.ok) {
    if (a.reason !== 'missing') log.warn(`auth ${a.reason} from ${ip}`);
    const { status, headers } = authFailHeaders(a.reason);
    res.writeHead(status, headers); return res.end();
  }

  let url;
  try { url = new URL(req.url); } catch { res.writeHead(400); return res.end(); }
  if (url.protocol !== 'http:') { res.writeHead(400); return res.end(); }

  let dest;
  try {
    dest = await resolveTarget(url.hostname, Number(url.port || 80), cfg);
  } catch (e) {
    log.info(`deny ${a.user}@${ip} ${req.method} ${url.host}: ${e.message}`);
    res.writeHead(e instanceof GuardError ? e.status : 502); return res.end();
  }

  // hop-by-hop 헤더 제거 (Connection 헤더에 적힌 것 포함)
  const extra = String(req.headers.connection || '').toLowerCase().split(',').map((s) => s.trim());
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) {
    if (!HOP_BY_HOP.has(k) && !extra.includes(k)) headers[k] = v;
  }
  headers.host = url.host;

  stats.active++; stats.total++;
  let done = false;
  const finish = () => { if (!done) { done = true; stats.active--; } };

  const up = http.request({
    host: dest.ip, port: dest.port, method: req.method,
    path: url.pathname + url.search, headers, timeout: cfg.connectTimeoutMs,
  }, (upRes) => {
    const out = {};
    for (const [k, v] of Object.entries(upRes.headers)) if (!HOP_BY_HOP.has(k)) out[k] = v;
    res.writeHead(upRes.statusCode, out);
    upRes.pipe(res);
    upRes.on('end', finish);
  });
  up.on('timeout', () => up.destroy(new Error('timeout')));
  up.on('error', (e) => {
    log.info(`http upstream fail ${url.host}: ${e.message}`);
    if (!res.headersSent) res.writeHead(502);
    res.end();
    finish();
  });
  res.on('close', () => { up.destroy(); finish(); });
  req.pipe(up);
}

// ── 서버 생성 ─────────────────────────────────────────────────────────
function readTls() {
  return { cert: fs.readFileSync(cfg.tlsCert), key: fs.readFileSync(cfg.tlsKey) };
}

const server = cfg.tls
  ? https.createServer({ ...readTls(), minVersion: 'TLSv1.2' })
  : http.createServer();

server.on('request', handleRequest);
server.on('connect', handleConnect);
server.on('clientError', (err, sock) => { if (sock.writable) rawResponse(sock, 400); else sock.destroy(); });
server.on('tlsClientError', () => {}); // 스캐너 등의 잘못된 TLS 접속은 조용히 무시

// Let's Encrypt 갱신(약 60일마다) 대비: 인증서 파일이 바뀌면 재시작 없이 다시 로드
if (cfg.tls) {
  let last = fs.statSync(cfg.tlsCert).mtimeMs;
  setInterval(() => {
    try {
      const m = fs.statSync(cfg.tlsCert).mtimeMs;
      if (m !== last) { server.setSecureContext(readTls()); last = m; log.info('TLS 인증서 다시 로드함'); }
    } catch (e) { log.error(`인증서 재로드 실패: ${e.message}`); }
  }, 60 * 60_000).unref();
}

server.listen(cfg.port, cfg.host, () => {
  log.info(`[${cfg.nodeName}] ${cfg.tls ? 'HTTPS' : 'HTTP(테스트용)'} 프록시 시작 ${cfg.host}:${cfg.port}`
    + ` | 사용자 ${cfg.users.size}명 | 허용 포트 ${[...cfg.allowedPorts].join(',')}`
    + ` | 사설망 ${cfg.allowPrivate ? '허용' : '차단'}`);
  if (!cfg.tls) log.warn('TLS=false: 통신사가 접속 목적지를 볼 수 있음. 로컬 테스트용으로만 사용할 것.');
});

function shutdown(sig) {
  log.info(`${sig} 수신, 종료 중 (활성 연결 ${stats.active}, 누적 ${stats.total})`);
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 5000).unref();
}
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

// 환경변수에서 설정을 읽어온다. (.env 파일은 `node --env-file=.env` 로 로드)
import fs from 'node:fs';

function bool(v, def) {
  if (v === undefined || v === '') return def;
  return ['1', 'true', 'yes', 'on'].includes(String(v).toLowerCase());
}

function list(v, def = []) {
  if (!v) return def;
  return v.split(',').map((s) => s.trim()).filter(Boolean);
}

function parseUsers(v) {
  // "user1:pass1,user2:pass2"
  const users = new Map();
  for (const pair of list(v)) {
    const idx = pair.indexOf(':');
    if (idx <= 0) throw new Error(`PROXY_USERS 형식 오류: "${pair}" (user:pass 형태여야 함)`);
    users.set(pair.slice(0, idx), pair.slice(idx + 1));
  }
  return users;
}

export function loadConfig(env = process.env) {
  const cfg = {
    // 서버 이름(로그/헬스체크에 표시). 예: "vps-tokyo", "raspberrypi-home"
    nodeName: env.NODE_NAME || 'proxy-node',
    host: env.HOST || '0.0.0.0',
    port: Number(env.PORT || 8443),

    // TLS: 브라우저 ↔ 프록시 구간 암호화. 실제 운영에서는 반드시 true.
    tls: bool(env.TLS, true),
    tlsCert: env.TLS_CERT || '',
    tlsKey: env.TLS_KEY || '',

    users: parseUsers(env.PROXY_USERS),

    // 접속을 허용할 목적지 포트 (기본: 웹만)
    allowedPorts: new Set(list(env.ALLOWED_PORTS, ['80', '443']).map(Number)),

    // 사설망(집 공유기, 192.168.x.x 등) 접근 허용 여부. 라즈베리파이를 집에 둘 때 특히 중요.
    allowPrivate: bool(env.ALLOW_PRIVATE, false),

    // 인증 실패 잠금
    authMaxFails: Number(env.AUTH_MAX_FAILS || 10),
    authLockMinutes: Number(env.AUTH_LOCK_MINUTES || 15),

    idleTimeoutMs: Number(env.IDLE_TIMEOUT_MS || 120_000),
    connectTimeoutMs: Number(env.CONNECT_TIMEOUT_MS || 10_000),
    logLevel: env.LOG_LEVEL || 'info',
  };

  if (cfg.users.size === 0) {
    throw new Error('PROXY_USERS 가 비어 있음. 인증 없는 공개 프록시는 허용하지 않음.');
  }
  if (cfg.tls) {
    if (!cfg.tlsCert || !cfg.tlsKey) throw new Error('TLS=true 인데 TLS_CERT / TLS_KEY 가 없음');
    for (const p of [cfg.tlsCert, cfg.tlsKey]) {
      if (!fs.existsSync(p)) throw new Error(`인증서 파일 없음: ${p}`);
    }
  }
  return cfg;
}

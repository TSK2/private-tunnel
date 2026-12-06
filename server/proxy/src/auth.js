// Proxy-Authorization: Basic 인증 + IP별 실패 잠금
import crypto from 'node:crypto';

function safeEqual(a, b) {
  const ha = crypto.createHash('sha256').update(a).digest();
  const hb = crypto.createHash('sha256').update(b).digest();
  return crypto.timingSafeEqual(ha, hb);
}

export function createAuth({ users, authMaxFails, authLockMinutes }) {
  const fails = new Map(); // ip -> { count, lockedUntil }

  function isLocked(ip) {
    const f = fails.get(ip);
    if (!f) return false;
    if (f.lockedUntil && f.lockedUntil > Date.now()) return true;
    if (f.lockedUntil && f.lockedUntil <= Date.now()) fails.delete(ip);
    return false;
  }

  function recordFail(ip) {
    const f = fails.get(ip) || { count: 0, lockedUntil: 0 };
    f.count += 1;
    if (f.count >= authMaxFails) f.lockedUntil = Date.now() + authLockMinutes * 60_000;
    fails.set(ip, f);
  }

  /**
   * @returns {{ ok: true, user: string } | { ok: false, reason: 'missing'|'invalid'|'locked' }}
   */
  function check(req, ip) {
    if (isLocked(ip)) return { ok: false, reason: 'locked' };
    const header = req.headers['proxy-authorization'];
    if (!header) return { ok: false, reason: 'missing' }; // 첫 요청은 보통 헤더 없이 옴 → 실패로 세지 않음
    const m = /^Basic\s+(.+)$/i.exec(header);
    if (m) {
      const decoded = Buffer.from(m[1], 'base64').toString('utf8');
      const idx = decoded.indexOf(':');
      if (idx > 0) {
        const user = decoded.slice(0, idx);
        const pass = decoded.slice(idx + 1);
        const expected = users.get(user);
        if (expected !== undefined && safeEqual(pass, expected)) {
          fails.delete(ip);
          return { ok: true, user };
        }
      }
    }
    recordFail(ip);
    return { ok: false, reason: 'invalid' };
  }

  // 10분마다 잠금 안 된 실패 기록 / 만료된 잠금 정리
  setInterval(() => {
    const now = Date.now();
    for (const [ip, f] of fails) if (!f.lockedUntil || f.lockedUntil < now) fails.delete(ip);
  }, 10 * 60_000).unref();

  return { check };
}

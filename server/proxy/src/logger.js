const LEVELS = { debug: 10, info: 20, warn: 30, error: 40 };

export function createLogger(level = 'info') {
  const min = LEVELS[level] ?? 20;
  const out = (lvl) => (...args) => {
    if (LEVELS[lvl] < min) return;
    const line = `${new Date().toISOString()} [${lvl.toUpperCase()}] ${args.join(' ')}`;
    (lvl === 'error' || lvl === 'warn' ? console.error : console.log)(line);
  };
  return { debug: out('debug'), info: out('info'), warn: out('warn'), error: out('error') };
}

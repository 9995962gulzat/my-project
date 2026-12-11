// Vercel serverless function: проверка, что сервис и база живы.
// GET /api/health -> 200 {"status":"ok","db":"ok","time":"<ISO>"}
//                 -> 503 {"status":"degraded","db":"error","time":"<ISO>"}, если база не ответила за 3 с или ответила ошибкой
// База проверяется лёгким запросом к Supabase REST с публичным ключом: HEAD к deals с limit=0.
// Строки не возвращаются (limit=0, а для публичного ключа RLS не отдаёт ничьих сделок) — данных пользователей тут нет.

// Публичный ключ рассчитан на браузер и уже есть в index.html (правило 1 CLAUDE.md); секретных ключей здесь нет.
const SUPABASE_URL = process.env.SUPABASE_URL || 'https://ytmrtligzkrtexxxaomx.supabase.co';
const SUPABASE_KEY = process.env.SUPABASE_PUBLISHABLE_KEY || 'sb_publishable_4zmGXK4KJMRRbYZkXTLXjA_R3aaoWVM';
const DB_TIMEOUT_MS = 3000;

async function checkDb() {
  try {
    const r = await fetch(`${SUPABASE_URL}/rest/v1/deals?select=id&limit=0`, {
      method: 'HEAD',
      headers: { apikey: SUPABASE_KEY },
      signal: AbortSignal.timeout(DB_TIMEOUT_MS),
    });
    return r.ok;
  } catch (e) {
    return false; // таймаут, нет сети, DNS
  }
}

module.exports = async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store, max-age=0');
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.setHeader('Allow', 'GET, HEAD');
    res.status(405).json({ error: 'Только GET' });
    return;
  }
  const dbOk = await checkDb();
  res.status(dbOk ? 200 : 503).json({
    status: dbOk ? 'ok' : 'degraded',
    db: dbOk ? 'ok' : 'error',
    time: new Date().toISOString(),
  });
};

module.exports.checkDb = checkDb;

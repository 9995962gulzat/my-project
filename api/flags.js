// Vercel serverless function: фича-флаги.
// GET /api/flags -> 200 {"ownCapitalCost": true|false}
// ownCapitalCost — стоимость собственных денег в точке безубыточности (шаг 12 плана, отзыв 1).
// Включено везде, кроме боевого сайта: VERCEL_ENV = "production" только у Production-деплоя;
// у превью — "preview", у `vercel dev` — "development", локально без Vercel — не задано.
// Страница при ошибке запроса считает все флаги выключенными.

function flags(vercelEnv) {
  return {
    ownCapitalCost: vercelEnv !== 'production',
  };
}

module.exports = function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store, max-age=0');
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.setHeader('Allow', 'GET, HEAD');
    res.status(405).json({ error: 'Только GET' });
    return;
  }
  res.status(200).json(flags(process.env.VERCEL_ENV));
};

module.exports.flags = flags;

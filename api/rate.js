// Vercel serverless function: официальный курс Нацбанка РК.
// GET /api/rate          -> курсы на сегодня (Алматы); если НБ РК ещё не опубликовал — ищет до 7 дней назад
// GET /api/rate?date=DD.MM.YYYY -> курсы на указанную дату
// Сайт НБ РК не разрешает запросы из браузера (нет CORS), поэтому курс берётся через эту функцию.

const CODES = ['USD', 'EUR', 'RUB'];

function almatyDate(offsetDays = 0) {
  const d = new Date(Date.now() + 5 * 3600 * 1000 - offsetDays * 86400 * 1000); // UTC+5
  const dd = String(d.getUTCDate()).padStart(2, '0');
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  return `${dd}.${mm}.${d.getUTCFullYear()}`;
}

function parseRates(xml) {
  const rates = {};
  const items = xml.match(/<item>[\s\S]*?<\/item>/g) || [];
  for (const item of items) {
    const get = (tag) => {
      const m = item.match(new RegExp(`<${tag}>([\\s\\S]*?)</${tag}>`));
      return m ? m[1].trim() : '';
    };
    const code = get('title');
    if (!CODES.includes(code)) continue;
    const value = parseFloat(get('description'));
    const quant = parseFloat(get('quant')) || 1;
    if (!isFinite(value) || value <= 0) continue;
    rates[code] = {
      name: get('fullname'),
      rate: value / quant, // тенге за 1 единицу валюты
      change: parseFloat(get('change')) || 0,
    };
  }
  const dateMatch = xml.match(/<date>([\s\S]*?)<\/date>/);
  return { date: dateMatch ? dateMatch[1].trim() : null, rates };
}

async function fetchDate(date) {
  const url = `https://nationalbank.kz/rss/get_rates.cfm?fdate=${date}`;
  const res = await fetch(url, { headers: { 'User-Agent': 'agro-calc/1.0' } });
  if (!res.ok) throw new Error(`НБ РК ответил ${res.status}`);
  return parseRates(await res.text());
}

module.exports = async function handler(req, res) {
  try {
    const requested = req.query && req.query.date;
    if (requested && !/^\d{2}\.\d{2}\.\d{4}$/.test(requested)) {
      res.status(400).json({ error: 'Формат даты: DD.MM.YYYY' });
      return;
    }
    const dates = requested ? [requested] : [0, 1, 2, 3, 4, 5, 6, 7].map(almatyDate);
    for (const date of dates) {
      const data = await fetchDate(date);
      if (data.rates.USD) {
        res.setHeader('Cache-Control', 's-maxage=3600, stale-while-revalidate=86400');
        res.status(200).json({ source: 'nationalbank.kz', date: data.date || date, rates: data.rates });
        return;
      }
    }
    res.status(404).json({ error: 'Курс НБ РК не найден' });
  } catch (e) {
    res.status(502).json({ error: String(e.message || e) });
  }
};

module.exports.parseRates = parseRates;
module.exports.almatyDate = almatyDate;

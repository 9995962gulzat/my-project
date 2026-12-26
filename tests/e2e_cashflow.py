"""ДДС с кредитом (шаг 11 плана, отзыв 2): расчёт calc() на странице, без входа.

Главная проверка: итог ДДС = собственные средства + чистая прибыль.
Проверки на цифрах из отзыва 2: собственные 50 000, кредит 110 000, ставка 18%,
сделка 45 дн., отсрочка 30.

Запуск (из папки проекта, в Git Bash или через `!`):
    .venv/Scripts/python -X utf8 -m pytest tests/e2e_cashflow.py -v
Другой адрес: --site-url https://… (по умолчанию локальный сервер на :8000).
"""

import pytest

REVIEW2 = {"ownFunds": 50000, "credit": 110000, "creditRate": 18, "dealDays": 45, "deferral": 30}

# Ставит значения поверх значений по умолчанию, считает calc() и возвращает нужное
CALC_JS = """(over) => {
  Object.assign(state, DEFAULTS, over);
  const c = calc();
  return {
    netProfit: c.netProfit, creditInterest: c.creditInterest, roiAnnual: c.roiAnnual, roi: c.roi,
    payDay: c.payDay, creditDays: c.creditDays, creditEarly: c.creditEarly,
    cashFlow: c.cashFlow,
  };
}"""

# Ставит значения, перерисовывает калькулятор и возвращает текст страницы
RENDER_JS = """(over) => {
  Object.assign(state, DEFAULTS, over, { view: 'calc' });
  render();
  return document.getElementById('app').innerText;
}"""

EARLY_WARNING = "Кредит гасится раньше оплаты покупателя — нужен источник погашения"


@pytest.fixture
def app(page, site_url):
    page.goto(site_url + "/")
    page.wait_for_function("typeof calc === 'function' && typeof state === 'object'")
    return page


def calc(app, **over):
    return app.evaluate(CALC_JS, over)


def final_balance(c):
    return c["cashFlow"][-1]["balance"]


def test_review2_default_credit_term(app):
    c = calc(app, **REVIEW2)
    assert c["creditDays"] == 75
    assert c["payDay"] == 75
    assert round(c["creditInterest"]) == 4068
    assert round(final_balance(c)) == 1  # НАРОЧНО СЛОМАНО: проверка красного CI (верно 72432), не сливать
    assert c["creditEarly"] is False
    first = c["cashFlow"][0]
    assert first["day"] == 0 and first["label"] == "Получение кредита" and first["amount"] == 110000
    repay = [r for r in c["cashFlow"] if r["label"].startswith("Погашение кредита")]
    assert len(repay) == 1 and repay[0]["day"] == 75


def test_review2_credit_term_45(app):
    c = calc(app, **REVIEW2, creditDays=45)
    assert round(c["creditInterest"]) == 2441
    assert round(final_balance(c)) == 74059
    assert c["creditEarly"] is True
    repay = next(r for r in c["cashFlow"] if r["label"].startswith("Погашение кредита"))
    assert repay["day"] == 45 and round(repay["balance"]) == -125941
    days = [r["day"] for r in c["cashFlow"]]
    assert days == sorted(days), "строки ДДС не по порядку дней"


@pytest.mark.parametrize("over", [
    {},                                                    # по умолчанию, без кредита
    REVIEW2,
    {**REVIEW2, "creditDays": 45},
    {**REVIEW2, "creditDays": 120},                        # кредит дольше оплаты
    {**REVIEW2, "creditDays": 0},
    {**REVIEW2, "storageMode": "warehouse", "storageRate": 3, "storageTerm": 2},
    {**REVIEW2, "payrollMonthly": 4000, "adminMonthly": 1500},
    {"ownFunds": 0, "credit": 200000, "creditRate": 24, "dealDays": 60, "deferral": 0, "sellPrice": 150},  # убыточная
], ids=["no-credit", "review2", "term45", "term120", "term0", "warehouse", "opex", "loss"])
def test_cashflow_total_equals_own_funds_plus_profit(app, over):
    c = calc(app, **over)
    own = over.get("ownFunds", 50000)
    assert final_balance(c) == pytest.approx(own + c["netProfit"], abs=0.01)


def test_annual_roi_over_days_to_buyer_payment(app):
    c = calc(app, **REVIEW2)
    assert c["roiAnnual"] == pytest.approx(c["roi"] * 365 / 75)


def test_page_shows_warning_and_roi_label(app):
    text = app.evaluate(RENDER_JS, {**REVIEW2, "creditDays": 45})
    assert EARLY_WARNING in text
    assert "за 75 дней" in text
    text = app.evaluate(RENDER_JS, REVIEW2)
    assert EARLY_WARNING not in text
    assert "Получение кредита" in text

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
    cashFlow: c.cashFlow, breakEvenPrice: c.breakEvenPrice, ownCapitalCost: c.ownCapitalCost,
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
    page.wait_for_function("typeof flags === 'object' && flags.loaded")  # /api/flags прочитан (или не удался)
    return page


def set_flag(app, on):
    app.evaluate("(on) => { flags.ownCapitalCost = on; }", on)


def calc(app, **over):
    return app.evaluate(CALC_JS, over)


def final_balance(c):
    return c["cashFlow"][-1]["balance"]


def test_review2_default_credit_term(app):
    c = calc(app, **REVIEW2)
    assert c["creditDays"] == 75
    assert c["payDay"] == 75
    assert round(c["creditInterest"]) == 4068
    assert round(final_balance(c)) == 72432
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


# --- Шаг 12: стоимость собственных денег за фича-флагом ownCapitalCost ---
# По умолчанию (без кредита): расходы 173 500, объём 1 000 т → 173,5/т; с кредитом REVIEW2 + проценты 4 068,49.
# Собственные 50 000 × 12% × 75/365 = 1 232,88 → +1,23/т.
OWN_COST_12 = 50000 * 0.12 * 75 / 365


def test_flag_off_without_flags_endpoint(app):
    """Локальный сервер без /api/flags: запрос не удался — функция выключена."""
    assert app.evaluate("flags.ownCapitalCost") is False


@pytest.mark.parametrize("over, expected", [
    ({}, 173.5),
    ({"ownCapitalRate": 12}, 173.5),  # ставка сохранена в сделке, но флаг выключен
    ({**REVIEW2, "ownCapitalRate": 12}, (173500 + 110000 * 0.18 * 75 / 365) / 1000),
], ids=["default", "rate-saved", "credit"])
def test_flag_off_break_even_unchanged(app, over, expected):
    set_flag(app, False)
    c = calc(app, **over)
    assert c["breakEvenPrice"] == pytest.approx(expected, abs=1e-9)
    assert c["ownCapitalCost"] == 0


def test_flag_off_no_field_no_caption(app):
    set_flag(app, False)
    text = app.evaluate(RENDER_JS, {"ownCapitalRate": 12, "tab": "finance"})
    assert app.evaluate("!document.getElementById('ownCapitalRate')")
    assert "стоимость своих денег" not in text.lower()


def test_flag_on_break_even_includes_own_capital(app):
    set_flag(app, True)
    base = calc(app, ownCapitalRate=0)
    c = calc(app, ownCapitalRate=12)
    assert c["ownCapitalCost"] == pytest.approx(OWN_COST_12)
    assert c["breakEvenPrice"] == pytest.approx(173.5 + OWN_COST_12 / 1000)
    # прибыль и ДДС не меняются
    assert c["netProfit"] == pytest.approx(base["netProfit"])
    assert c["cashFlow"] == base["cashFlow"]


def test_flag_on_field_and_caption(app):
    set_flag(app, True)
    text = app.evaluate(RENDER_JS, {"ownCapitalRate": 12, "tab": "finance"})
    assert app.evaluate("!!document.getElementById('ownCapitalRate')")
    assert "в т.ч. стоимость своих денег: $1,2/т" in text

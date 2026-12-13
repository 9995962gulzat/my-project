"""Сквозной тест: сохранение сделки из калькулятора (путь из урока 6).

1. Вход тестовым пользователем по email и паролю — через Supabase Auth клиентом самой страницы
   (публичный ключ, интерфейс сайта не меняется).
2. В калькуляторе — сделка с уникальным названием «E2E-<время>», «Сохранить сделку».
3. Тест падает, если запрос сохранения в Supabase не произошёл или вернул не 2xx.
4. Перезагрузка, «Мои сделки» — сделка на месте с тем же названием.
5. В конце тестовая сделка удаляется (и при падении теста тоже).

Запуск (Python 3.13 из .venv; -X utf8 — чтобы русский текст читался в консоли Windows):
  .venv/Scripts/python -X utf8 -m pytest tests/e2e_save_deal.py -v [--site-url https://…] [--headed]
  (в PowerShell и cmd слэши можно и обратные: .venv\\Scripts\\python …; в bash и через «!» в Claude Code — только прямые)
"""
from datetime import datetime

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect

from conftest import load_credentials, redact

APP_READY = "() => typeof sb !== 'undefined' && sb !== null && typeof auth !== 'undefined'"
LOGGED_IN = "() => typeof auth !== 'undefined' && !!auth.user"

SIGN_IN_JS = """async ([email, password]) => {
  const { data, error } = await sb.auth.signInWithPassword({ email, password });
  return error ? { error: error.message } : { ok: !!(data && data.session) };
}"""

DELETE_BY_TITLE_JS = """async (title) => {
  const { data, error } = await sb.from('deals').delete().eq('title', title).select('id');
  return error ? { error: error.message } : { deleted: (data || []).length };
}"""


def is_save_request(response):
    return "/rest/v1/deals" in response.url and response.request.method == "POST"


def sign_in(page):
    """Вход тестовым пользователем. Логин и пароль читаются здесь, а не приходят аргументом теста;
    ошибка Playwright переподнимается без цепочки вызовов, где пароль был бы среди аргументов."""
    creds = load_credentials()
    try:
        result = page.evaluate(SIGN_IN_JS, [creds.email, creds.password])
    except Exception as e:
        raise AssertionError(f"Вход тестовым пользователем не удался: {redact(str(e))[:300]}") from None
    if not result.get("ok"):
        raise AssertionError(f"Вход тестовым пользователем не удался: {redact(str(result.get('error')))}")


def open_logged_in(page, url):
    page.goto(url)
    page.wait_for_function(LOGGED_IN)
    expect(page.locator("#saveDeal")).to_be_visible()


@pytest.fixture
def deal_title(page):
    """Уникальное название; после теста сделка с ним удаляется через Supabase с сессией тестового пользователя."""
    title = "E2E-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    yield title
    try:
        page.wait_for_function(LOGGED_IN, timeout=5_000)
    except PlaywrightTimeout:
        return  # вход не удался — сохранять было нечем, удалять нечего
    result = page.evaluate(DELETE_BY_TITLE_JS, title)
    assert "error" not in result, f"Не удалось удалить тестовую сделку «{title}»: {result['error']}"


def test_save_deal_survives_reload(page, site_url, deal_title):
    # 1. Вход: клиент Supabase самой страницы, публичный ключ (логин и пароль — в sign_in, не аргументом)
    page.goto(site_url)
    page.wait_for_function(APP_READY)
    sign_in(page)
    open_logged_in(page, site_url)  # перезагрузка: сессия должна сохраниться

    # 2. Сделка с уникальным названием (остальные поля — значения калькулятора по умолчанию)
    page.fill("#dealTitle", deal_title)

    # 3. Запрос сохранения должен уйти в Supabase и вернуть 2xx
    try:
        with page.expect_response(is_save_request, timeout=15_000) as saved:
            page.click("#saveDeal")
    except PlaywrightTimeout:
        pytest.fail("После «Сохранить сделку» запрос сохранения в Supabase (POST /rest/v1/deals) не произошёл")
    response = saved.value
    assert 200 <= response.status < 300, (
        f"Сохранение вернуло HTTP {response.status}: {response.text()[:300]}")
    assert response.json().get("title") == deal_title
    expect(page.locator(".toast.ok")).to_contain_text(deal_title)

    # 4. После перезагрузки сделка на месте в «Мои сделки»
    open_logged_in(page, site_url)
    page.click("button[data-view='deals']")
    row_title = page.locator(".deal-row .deal-title").filter(has_text=deal_title)
    expect(row_title).to_have_count(1)
    expect(row_title).to_have_text(deal_title)
    # 5. Удаление — в фикстуре deal_title

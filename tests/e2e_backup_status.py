"""Строка «Последняя успешная копия» внизу «Мои сделки» (docs/backup.md), без входа и без базы.

Проверяется backupStatus() и вывод dealsView() с подставленным состоянием: время — по Алматы (UTC+5)
независимо от часового пояса устройства, старше 2 суток — предупреждение, нет копий — «копий пока нет».

Запуск (из папки проекта):
    .venv/Scripts/python -X utf8 -m pytest tests/e2e_backup_status.py -v
"""

import pytest

NOW = "2026-12-27T07:00:00Z"  # 12:00 по Алматы

STATUS_JS = """([last, now, failed]) => backupStatus(last, new Date(now).getTime(), failed)"""

# Список сделок пустой и «загружен», журнал «загружен» — dealsView() не ходит в сеть
DEALS_VIEW_JS = """([last, failed]) => {
  deals.list = []; deals.loaded = true; deals.loading = false; deals.error = '';
  backup.loaded = true; backup.loading = false; backup.last = last; backup.error = failed;
  const el = document.createElement('div');
  el.innerHTML = dealsView();
  const line = el.querySelector('#backupLine');
  return line ? { text: line.innerText || line.textContent, cls: line.className } : null;
}"""


@pytest.fixture
def app(page, site_url):
    page.goto(site_url + "/")
    page.wait_for_function("typeof backupStatus === 'function' && typeof dealsView === 'function'")
    return page


def status(app, last, failed=False):
    return app.evaluate(STATUS_JS, [last, NOW, failed])


def test_fresh_copy_in_almaty_time(app):
    s = status(app, "2026-12-26T22:04:00Z")  # 03:04 по Алматы
    assert s["text"] == "Последняя успешная копия: 27.12.2026, 03:04 (Алматы)"
    assert s["cls"] == ""


def test_no_copies_yet(app):
    s = status(app, None)
    assert s["text"] == "Последняя успешная копия: копий пока нет"
    assert s["cls"] == ""


@pytest.mark.parametrize("last, stale", [
    ("2026-12-25T07:01:00Z", False),  # 47 ч 59 мин — ещё нет
    ("2026-12-25T07:00:00Z", False),  # ровно 2 суток — ещё нет
    ("2026-12-25T06:59:00Z", True),   # больше 2 суток
    ("2026-12-01T22:00:00Z", True),
])
def test_older_than_two_days_is_warning(app, last, stale):
    s = status(app, last)
    assert (s["cls"] == "warning") is stale
    assert ("больше 2 суток назад" in s["text"]) is stale


def test_almaty_time_does_not_depend_on_device_timezone(page, site_url):
    browser = page.context.browser  # основной контекст — Asia/Almaty; проверяем другие пояса
    for tz in ("UTC", "America/New_York", "Asia/Tokyo"):
        ctx = browser.new_context(timezone_id=tz)
        p = ctx.new_page()
        p.goto(site_url + "/")
        p.wait_for_function("typeof backupStatus === 'function'")
        s = p.evaluate(STATUS_JS, ["2026-12-26T22:04:00Z", NOW, False])
        assert s["text"].endswith("27.12.2026, 03:04 (Алматы)"), tz
        ctx.close()


def test_lookup_error_is_not_shown_as_no_copies(app):
    s = status(app, None, failed=True)
    assert "не удалось проверить" in s["text"]


@pytest.mark.parametrize("last, failed, text, warn", [
    ("2026-12-26T22:04:00Z", False, "27.12.2026, 03:04 (Алматы)", False),
    (None, False, "копий пока нет", False),
    ("2026-12-20T22:04:00Z", False, "больше 2 суток назад", True),
])
def test_line_at_bottom_of_my_deals(app, last, failed, text, warn):
    line = app.evaluate(DEALS_VIEW_JS, [last, failed])
    assert line is not None, "строки о резервной копии нет в «Мои сделки»"
    assert text in line["text"]
    assert ("warning" in line["cls"].split()) is warn


def test_stale_line_is_highlighted(app):
    """Предупреждение должно выглядеть как .warning (оранжевый), а не серой подписью."""
    colors = app.evaluate("""() => {
      const box = document.createElement('div'); box.className = 'card'; document.body.appendChild(box);
      const paint = (cls) => { box.innerHTML = `<div class="backup-line ${cls}">x</div>`; return getComputedStyle(box.firstChild).color; };
      const res = { normal: paint(''), stale: paint('warning') };
      box.innerHTML = '<div class="warning">x</div>'; res.warning = getComputedStyle(box.firstChild).color;
      box.remove(); return res;
    }""")
    assert colors["stale"] == colors["warning"]
    assert colors["stale"] != colors["normal"]


def test_line_hidden_until_loaded(app):
    html = app.evaluate("""() => {
      deals.list = []; deals.loaded = true; deals.loading = false;
      backup.loaded = false;
      return dealsView();
    }""")
    assert 'id="backupLine"' not in html

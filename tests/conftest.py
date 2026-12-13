"""Общие настройки сквозных тестов (Playwright для Python).

Адрес сайта: --site-url или переменная E2E_SITE_URL, по умолчанию http://localhost:8000.
Если адрес локальный и на порту никого нет, тест сам поднимает статический сервер из корня репозитория.
Логин и пароль тестового пользователя — только в .env (E2E_EMAIL, E2E_PASSWORD), .env в git не попадает.
"""
import os
import socket
import threading
from dataclasses import dataclass, field
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE_URL = "http://localhost:8000"


def pytest_addoption(parser):
    parser.addoption("--site-url", default=os.environ.get("E2E_SITE_URL", DEFAULT_SITE_URL),
                     help="адрес сайта (по умолчанию http://localhost:8000)")
    parser.addoption("--headed", action="store_true", help="показать окно браузера")


def load_env():
    """Читает .env из корня репозитория. Переменные окружения важнее файла."""
    values = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("E2E_EMAIL", "E2E_PASSWORD"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


# Пароль никогда не должен попасть в вывод pytest. Три защиты:
#  1) тест не получает логин и пароль аргументом — pytest печатает аргументы упавших функций;
#  2) Credentials не показывает пароль в repr (виден при --showlocals);
#  3) перед выводом отчёта пароль вырезается из текста падения и захваченного вывода (на случай,
#     если он окажется в аргументах внутренних функций Playwright или в тексте ошибки).
_SECRETS = set()


@dataclass(frozen=True)
class Credentials:
    """Логин и пароль тестового пользователя; пароль не попадает в repr."""
    email: str
    password: str = field(repr=False)


def load_credentials():
    env = load_env()
    if not env.get("E2E_EMAIL") or not env.get("E2E_PASSWORD"):
        pytest.fail("Заполните E2E_EMAIL и E2E_PASSWORD в .env (корень репозитория)", pytrace=False)
    _SECRETS.add(env["E2E_PASSWORD"])
    return Credentials(env["E2E_EMAIL"], env["E2E_PASSWORD"])


def redact(text):
    for secret in _SECRETS:
        if secret:
            text = text.replace(secret, "***")
    return text


def pytest_configure(config):
    password = load_env().get("E2E_PASSWORD")
    if password:
        _SECRETS.add(password)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if not _SECRETS:
        return
    if report.longrepr is not None:
        text = str(report.longrepr)
        if redact(text) != text:
            report.longrepr = redact(text)
    report.sections = [(title, redact(content)) for title, content in report.sections]


class _StaticHandler(SimpleHTTPRequestHandler):
    """Отдаёт файлы репозитория, но не скрытые (.env, .git и т. п.)."""

    def send_head(self):
        if any(part.startswith(".") for part in urlparse(self.path).path.split("/") if part):
            self.send_error(404)
            return None
        return super().send_head()

    def log_message(self, *args):  # без шума в выводе pytest
        pass


def _port_open(host, port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


@pytest.fixture(scope="session")
def site_url(pytestconfig):
    url = pytestconfig.getoption("--site-url").rstrip("/")
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1")
    port = parsed.port or 80
    server = None
    if local and not _port_open("127.0.0.1", port):
        handler = partial(_StaticHandler, directory=str(ROOT))
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    yield url
    if server:
        server.shutdown()
        server.server_close()


@pytest.fixture
def page(pytestconfig):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not pytestconfig.getoption("--headed"))
        context = browser.new_context(locale="ru-RU", timezone_id="Asia/Almaty")
        pg = context.new_page()
        pg.set_default_timeout(15_000)
        yield pg
        context.close()
        browser.close()

"""
Автоподбор данных Яндекса для вкладки «Данные»: User ID, список сайтов (поддомены),
счётчики Метрики, путь к sitemap, «слово из страницы контактов».

Всё работает только с аккаунтом пользователя и его токеном; токен нигде не отправляется, кроме серверов Яндекса.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

WEBMASTER_API = "https://api.webmaster.yandex.net/v4"
METRIKA_API = "https://api-metrika.yandex.net/management/v1"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ShahZodikLauncher"

COMMON_CONTACT_PATHS = ["kontakty", "contacts", "kontakt", "contact", "kontakti"]
SECOND_LEVEL = {"com.ru", "org.ru", "net.ru", "spb.ru", "msk.ru", "pp.ru", "co.uk", "com.ua", "org.ua"}


class AutofillError(Exception):
    """Понятная пользователю ошибка"""


class InvalidToken(AutofillError):
    """Токен не принят Яндексом"""


# -----------------------------------------------------------------------------
# Сетевые вызовы
# -----------------------------------------------------------------------------

def _http_get(url, token=None, timeout=20):
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"OAuth {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(), resp.status
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and token:
            raise InvalidToken("Яндекс не принял токен или у него нет нужных доступов.")
        raise AutofillError(f"Ошибка Яндекса {e.code} при запросе {urllib.parse.urlparse(url).netloc}")
    except urllib.error.URLError as e:
        raise AutofillError(f"Нет связи с {urllib.parse.urlparse(url).netloc}: {e.reason}")
    except Exception as e:
        raise AutofillError(f"Не удалось выполнить запрос: {e}")


def api_get(url, token):
    body, _ = _http_get(url, token)
    try:
        return json.loads(body.decode("utf-8"))
    except Exception:
        raise AutofillError("Яндекс вернул непонятный ответ.")


def get_user_id(token):
    data = api_get(f"{WEBMASTER_API}/user", token)
    if "user_id" not in data:
        raise AutofillError("Яндекс не вернул User ID.")
    return str(data["user_id"])


def get_hosts(token, user_id):
    return parse_hosts(api_get(f"{WEBMASTER_API}/user/{user_id}/hosts", token))


def get_counters(token):
    """Счётчики Метрики; если доступа к Метрике нет — пустой список и пояснение"""
    try:
        data = api_get(f"{METRIKA_API}/counters?per_page=1000", token)
    except InvalidToken:
        return [], "У токена нет доступа к Метрике."
    except AutofillError as e:
        return [], str(e)
    return parse_counters(data), None


def get_sitemap_path(token, user_id, hosts, sample=8):
    """Самый частый путь sitemap среди подтверждённых сайтов"""
    paths = Counter()
    checked = 0
    for h in hosts:
        if checked >= sample:
            break
        if h.get("verified") is False or not h.get("host_id"):
            continue
        checked += 1
        host_id = urllib.parse.quote(h["host_id"], safe=":")
        try:
            data = api_get(f"{WEBMASTER_API}/user/{user_id}/hosts/{host_id}/sitemaps", token)
        except AutofillError:
            continue
        for sm in data.get("sitemaps", []):
            url = sm.get("sitemap_url") or ""
            path = urllib.parse.urlparse(url).path
            if path:
                paths[path] += 1
    return paths.most_common(1)[0][0] if paths else None


def fetch_text(url, timeout=8):
    try:
        body, _ = _http_get(url, None, timeout)
        return body.decode("utf-8", errors="replace")
    except AutofillError:
        return None


def detect_contact_word(hosts, sample=3):
    """Ищет на главной странице ссылку «Контакты» и берёт последний кусок её адреса (kontakty)"""
    found = Counter()
    checked = 0
    for h in hosts:
        if checked >= sample:
            break
        if h.get("verified") is False:
            continue
        checked += 1
        base = h.get("url") or f"https://{h['host']}"
        html = fetch_text(base + "/")
        word = extract_contact_word(html, base + "/") if html else None
        if not word:
            for path in COMMON_CONTACT_PATHS:
                if fetch_text(f"{base}/{path}/", timeout=6):
                    word = path
                    break
        if word:
            found[word] += 1
    return found.most_common(1)[0][0] if found else None


# -----------------------------------------------------------------------------
# Разбор данных (без сети — легко проверять)
# -----------------------------------------------------------------------------

def _clean_host(url):
    return re.sub(r"^https?://", "", (url or "").strip().lower()).strip("/")


def parse_hosts(data):
    """Список сайтов аккаунта: [{'host','verified','host_id','url'}], без дублей http/https"""
    best = {}
    for item in data.get("hosts", []):
        url = item.get("ascii_host_url") or item.get("unicode_host_url") or ""
        host = _clean_host(url)
        if not host:
            continue
        rec = {"host": host, "verified": item.get("verified"), "host_id": item.get("host_id", ""),
               "url": url.rstrip("/") or f"https://{host}"}
        prev = best.get(host)
        better = prev is None or (bool(rec["verified"]) and not bool(prev["verified"])) or (
            bool(rec["verified"]) == bool(prev["verified"]) and rec["url"].startswith("https")
            and not prev["url"].startswith("https"))
        if better:
            best[host] = rec
    return sorted(best.values(), key=lambda r: r["host"])


def parse_counters(data):
    out = []
    for c in data.get("counters", []):
        site = c.get("site") or (c.get("site2") or {}).get("site") or ""
        out.append({"id": str(c.get("id", "")), "name": c.get("name") or "", "site": site})
    return out


def extract_contact_word(html, base_url):
    """Из HTML главной страницы: ссылка с текстом «Контакты» -> последний сегмент адреса"""
    if not html:
        return None
    links = re.findall(r"<a\b[^>]*?href\s*=\s*[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", html, re.I | re.S)
    candidates = []
    for href, inner in links:
        text = re.sub(r"<[^>]+>", " ", inner).strip().lower()
        if "контакт" in text:
            candidates.append(href)
    if not candidates:
        for href, _ in links:
            if re.search(r"kontakt|contact", href, re.I):
                candidates.append(href)
    for href in candidates:
        path = urllib.parse.urlparse(urllib.parse.urljoin(base_url, href)).path
        segments = [s for s in path.split("/") if s]
        if segments:
            return segments[-1]
    return None


def base_domain(host):
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def collect(token, progress=lambda text: None):
    """Собирает всё нужное одним проходом. Бросает InvalidToken / AutofillError."""
    progress("Проверяю токен и получаю User ID…")
    user_id = get_user_id(token)

    progress("Загружаю список сайтов из Вебмастера…")
    hosts = get_hosts(token, user_id)

    progress("Ищу счётчики Метрики…")
    counters, counters_note = get_counters(token)

    progress("Определяю путь к sitemap…")
    sitemap_path = get_sitemap_path(token, user_id, hosts)

    progress("Ищу страницу контактов на сайте…")
    contact_word = detect_contact_word(hosts)

    return {
        "token": token, "user_id": user_id, "hosts": hosts, "counters": counters,
        "counters_note": counters_note, "sitemap_path": sitemap_path, "contact_word": contact_word,
    }
# prydwen_parser.py
"""
Парсер рекомендаций реликвий.
Приоритет:
  1. Ручной JSON (data/relic_recommendations.json).
  2. Кэш Prydwen (data/prydwen_cache/{slug}.json) — до 7 дней.
  3. None.

Используется cloudscraper (если установлен) — обходит базовую защиту
Cloudflare без браузера, поэтому подходит для сборки в .exe.
"""

import os
import json
import time
import re

from bs4 import BeautifulSoup

CACHE_DIR = "data/prydwen_cache"
MANUAL_FILE = "data/relic_recommendations.json"

BASE_URL = "https://www.prydwen.gg/star-rail/characters"


# ============================================================
# Ручные slug-и для нестандартных имён
# ============================================================
SLUG_OVERRIDES = {
    # --- Первопроходцы ---
    "Первопроходец": "trailblazer",
    "Первопроходец (Разрушение)": "trailblazer",
    "Первопроходец (Сохранение)": "trailblazer",
    "Первопроходец (Гармония)": "trailblazer",
    "Первопроходец (Память)": "trailblazer",
    # --- Fate collab ---
    "Архер": "archer",
    "Арчер": "archer",
    "Сейбер": "saber",
    "Себер": "saber",
    # --- 5★ ---
    "Великая Герта": "the-herta",
    "Герта": "herta",
    "Дань Хэн": "dan-heng",
    "Дань Хэн: Пожиратель Луны": "dan-heng-imbibitor-lunae",
    "Дань Хэн: Освобождение": "dan-heng-imbibitor-lunae",
    "Госпожа": "phantylia",
    "Воскресенье": "sunday",
    "Госпожа Тени": "dominicus",
    "Тень Фэйсяо": "feixiao",
    "Мортенакс Блэйд": "blade",
    "Химеко: Нова": "himeko",
    "Зарянка: Яснопея": "sparkle",
    "Зарянка": "sparkle",
    "Авантюрин: Прибой": "aventurine",
    "Авантюрин": "aventurine",
    "Чёрный Лебедь": "black-swan",
    "Черный Лебедь": "black-swan",
    "Фу Сюань": "fu-xuan",
    "Цзин Юань": "jing-yuan",
    "Аргенти": "argenti",
    "Тинъюнь": "tingyun",
    "Гуйнайфэнь": "guinaifen",
    "Юйкун": "yukong",
    "Ханья": "hanya",
    "Сюэи": "xueyi",
    "Миша": "misha",
    "Галлахер": "gallagher",
    "Зеле": "seele",
    "Броня": "bronya",
    "Гепард": "gepard",
    "Клара": "clara",
    "Лоча": "luocha",
    "Хук": "hook",
    "Пела": "pela",
    "Сампо": "sampo",
    "Наташа": "natasha",
    "Сервал": "serval",
    "Яньцин": "yanqing",
    "Байлу": "bailu",
    "Вельт": "welt",
    "Кафка": "kafka",
    "Блэйд": "blade",
    "Светлячок": "firefly",
    "Ахерон": "acheron",
    "Рацио": "dr-ratio",
    "Доктор Рацио": "dr-ratio",
    "Топаз": "topaz",
    "Цзинлю": "jingliu",
    "Искорка": "sparkle",
    "Робин": "robin",
    "Мидей": "mydei",
    "Аглая": "aglaea",
    "Кастория": "castorice",
    "Анакса": "anaxa",
    "Гиацина": "hyacine",
    "Сайфер": "cipher",
    "Фаенон": "phaenon",
    "Керидра": "cerydra",
    "Гисиленса": "hysilens",
    "Темень": "dark",
    "Кирена": "cyrene",
    "Трибби": "tribbie",
    "Март 7: Охотница": "march-7th-the-hunt",
    "Март 7": "march-7th",
}


def slugify(name: str) -> str:
    if name in SLUG_OVERRIDES:
        return SLUG_OVERRIDES[name]
    s = name.lower()
    s = s.replace("'", "").replace(":", "").replace("•", "")
    # NB: кириллица остаётся → slug будет неверным, но это только fallback.
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^a-z0-9\-]", "", s)
    return s


# ============================================================
# Ручной JSON
# ============================================================
def load_manual_recommendations() -> dict:
    if not os.path.exists(MANUAL_FILE):
        return {}
    try:
        with open(MANUAL_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_manual_recommendations(data: dict):
    os.makedirs(os.path.dirname(MANUAL_FILE), exist_ok=True)
    with open(MANUAL_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_manual_recommendation(name: str) -> dict | None:
    manual = load_manual_recommendations()
    if name in manual:
        return manual[name]
    slug = slugify(name)
    for key in manual:
        if slugify(key) == slug:
            return manual[key]
    return None


# ============================================================
# Кэш Prydwen
# ============================================================
def _cache_path(slug: str) -> str:
    return os.path.join(CACHE_DIR, f"{slug}.json")


def load_prydwen_cache(name: str, max_age_days: int = 7) -> dict | None:
    slug = slugify(name)
    path = _cache_path(slug)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if time.time() - cached.get("_ts", 0) < max_age_days * 86400:
            return cached.get("data")
    except Exception:
        pass
    return None


def save_prydwen_cache(name: str, data: dict):
    slug = slugify(name)
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(_cache_path(slug), "w", encoding="utf-8") as f:
        json.dump({"_ts": time.time(), "data": data}, f,
                  ensure_ascii=False, indent=2)


# ============================================================
# Публичный API
# ============================================================
def get_relic_recommendations(name: str) -> dict | None:
    manual = get_manual_recommendation(name)
    if manual:
        manual["_source"] = "manual"
        return manual

    cached = load_prydwen_cache(name)
    if cached:
        cached["_source"] = "prydwen"
        return cached

    return None


# ============================================================
# HTTP-клиент: cloudscraper → requests
# ============================================================
def _make_http_client():
    """Возвращает (client, kind) — предпочитаем cloudscraper."""
    try:
        import cloudscraper
        s = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "mobile": False}
        )
        return s, "cloudscraper"
    except Exception as e:
        print(f"[Prydwen] cloudscraper недоступен ({e}), fallback на requests")
        import requests
        return requests.Session(), "requests"


def _common_headers() -> dict:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.prydwen.gg/star-rail/characters",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "no-cache",
    }


# ============================================================
# ПАРСЕР PRYDWEN через Playwright (с поддержкой .exe)
# ============================================================
def parse_prydwen_with_playwright(name: str) -> dict | None:
    """
    Открывает страницу Prydwen в headless Chromium,
    выполняет JavaScript и собирает рекомендации реликвий.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[Prydwen] Playwright не установлен.")
        print("  pip install playwright")
        print("  playwright install chromium")
        return None

    slug = slugify(name)
    url = f"{BASE_URL}/{slug}"
    print(f"[Prydwen] Загружаю через Playwright: {url}")

    result = {
        "sets": [],
        "main_stats": {},
        "substats": [],
    }

    try:
        with sync_playwright() as p:
            # В .exe Chromium лежит рядом — используем локальный путь
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1920, "height": 1080},
            )
            page = context.new_page()
            # networkidle для Prydwen не работает — там вечная активность
            page.goto(url, timeout=45000, wait_until="domcontentloaded")

            # Ждём конкретный селектор, а не "тишину в сети"
            for sel in ("h1", "text=Best Relic Sets", "text=Relics"):
                try:
                    page.wait_for_selector(sel, timeout=15000)
                    break
                except Exception:
                    continue

            # Дополнительная пауза на догрузку React-компонентов
            page.wait_for_timeout(2500)

            html = page.content()
            browser.close()

        return _parse_rendered_html(html, result)

    except Exception as e:
        print(f"[Prydwen] Playwright error: {e}")
        return None


# Алиасы
parse_prydwen_via_requests = parse_prydwen_with_playwright
parse_prydwen = parse_prydwen_with_playwright
# data_updater.py
"""
Автоматическое обновление данных о материалах возвышения
из репозитория StarRailRes.
"""

import os
import json
import requests
from datetime import datetime

BASE_URL = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master/index_min"
CACHE_DIR = "data/wiki_cache"
CACHE_FILE = os.path.join(CACHE_DIR, "materials_data.json")
META_FILE = os.path.join(CACHE_DIR, "meta.json")
UPDATE_INTERVAL_HOURS = 24

# ID, которые точно не boss-материалы
COMMON_MATERIAL_IDS = {"2", "111011", "111012", "111013"}


class DataUpdater:
    def __init__(self, lang="ru"):
        self.lang = lang
        os.makedirs(CACHE_DIR, exist_ok=True)

    # ------------------------------------------------------------------
    def _needs_update(self) -> bool:
        if not os.path.exists(META_FILE):
            return True
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                meta = json.load(f)
            last = datetime.fromisoformat(meta.get("last_update", "1970-01-01"))
            return (datetime.now() - last).total_seconds() / 3600 >= UPDATE_INTERVAL_HOURS
        except Exception:
            return True

    def _save_meta(self):
        with open(META_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "last_update": datetime.now().isoformat(),
                "lang": self.lang,
            }, f, ensure_ascii=False, indent=2)

    def _fetch_json(self, path: str):
        url = f"{BASE_URL}/{self.lang}/{path}"
        print(f"[DataUpdater] GET {url}")
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        return r.json()

    # ------------------------------------------------------------------
    def get_materials_data(self, force=False) -> dict:
        # КЛЮЧЕВОЕ ИСПРАВЛЕНИЕ: проверяем, что кэш не пуст
        if not force and not self._needs_update() and os.path.exists(CACHE_FILE):
            cached = self._load_cache()
            if cached:
                print(f"[DataUpdater] Из кэша: {len(cached)} материалов")
                return cached
            print("[DataUpdater] Кэш пуст — принудительное обновление")

        print("[DataUpdater] Обновляю данные с StarRailRes...")
        try:
            data = self._build_data()
            if not data:
                print("[DataUpdater] ⚠ Парсер вернул пустой результат!")
                return {}
            self._save_cache(data)
            self._save_meta()
            print(f"[DataUpdater] ✓ Найдено boss-материалов: {len(data)}")
            return data
        except Exception as e:
            import traceback
            print(f"[DataUpdater] ❌ Ошибка: {e}")
            traceback.print_exc()
            return {}

    # ------------------------------------------------------------------
    def _build_data(self) -> dict:
        items = self._fetch_json("items.json")
        characters = self._fetch_json("characters.json")
        promotions = self._fetch_json("character_promotions.json")

        print(f"[DataUpdater] Загружено: items={len(items)}, "
              f"characters={len(characters)}, promotions={len(promotions)}")

        materials_usage = {}
        total_boss_ids = set()

                # Русские названия путей
        PATH_RU = {
            "Warrior": "Разрушение",
            "Rogue": "Охота",
            "Mage": "Эрудиция",
            "Shaman": "Гармония",
            "Warlock": "Небытие",
            "Knight": "Сохранение",
            "Priest": "Изобилие",
            "Memory": "Память",
            "Elation": "Радость",
        }

        for char_id, promo in promotions.items():
            mats_stages = promo.get("materials", [])
            char_info = characters.get(str(char_id), {})
            char_name = char_info.get("name", f"ID:{char_id}")
            char_path = char_info.get("path", "")

            # Первопроходец в StarRailRes разбит на несколько форм с
            # разными ID, но это один персонаж. Объединяем в одну запись.
            is_tb = (not char_name or "NICKNAME" in char_name
                     or char_name == "{NICKNAME}" or str(char_id).startswith("80"))

            if is_tb:
                display_name = "Первопроходец"
                unique_key = "trailblazer"
            else:
                display_name = char_name
                unique_key = str(char_id)

            char_rarity = int(char_info.get("rarity", 4))

            boss_ids = set()
            for stage in mats_stages:
                for m in stage:
                    mid = str(m["id"])
                    if mid.startswith("1104"):
                        boss_ids.add(mid)
                        total_boss_ids.add(mid)

            for mid in boss_ids:
                if mid not in materials_usage:
                    item_info = items.get(mid, {})
                    materials_usage[mid] = {
                        "id": mid,
                        "name": item_info.get("name", f"Материал {mid}"),
                        "icon": item_info.get("icon", ""),
                        "rarity": int(item_info.get("rarity", 4)),
                        "characters": [],
                    }
                # Уникальный ключ — чтобы не задваивать одну форму
                already = any(c["id"] == unique_key
                              for c in materials_usage[mid]["characters"])
                if not already:
                    materials_usage[mid]["characters"].append({
                        "id": unique_key,
                        "name": display_name,
                        "rarity": char_rarity,
                    })

        print(f"[DataUpdater] Уникальных boss ID (1104xxx): {len(total_boss_ids)}")

        result = {mid: m for mid, m in materials_usage.items() if m["characters"]}
        print(f"[DataUpdater] Итог: {len(result)} материалов")

        for mid, m in sorted(result.items()):
            print(f"  • {m['name']} (ID {mid}, {m['rarity']}★) — "
                  f"{len(m['characters'])} персонажей")

        return result
    # ------------------------------------------------------------------
    def _save_cache(self, data: dict):
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load_cache(self) -> dict:
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}


if __name__ == "__main__":
    updater = DataUpdater(lang="ru")
    data = updater.get_materials_data(force=True)
    print(f"\nИтого материалов: {len(data)}")
    for mid, m in list(data.items())[:5]:
        print(f"\n{m['name']} (ID {mid}, {m['rarity']}★)")
        for c in m["characters"][:3]:
            print(f"  - {c['name']} ({c['rarity']}★)")
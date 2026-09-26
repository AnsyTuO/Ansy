# farm_data.py
"""
Данные для страницы «План фарма»:
материалы возвышения (с учётом текущего уровня) + следов для персонажа.
"""

import os
import json
import requests
from collections import defaultdict

BASE_URL = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master/index_min"
CACHE_DIR = "data/wiki_cache"

# в начале файла, рядом с BASE_URL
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
    "Remembrance": "Память",
}

ELEMENT_RU = {
    "Physical": "Физический",
    "Fire": "Огонь",
    "Ice": "Лёд",
    "Lightning": "Электрический",
    "Wind": "Ветряной",
    "Quantum": "Квантовый",
    "Imaginary": "Мнимый",
}

class FarmData:
    def __init__(self, lang="ru"):
        self.lang = lang
        os.makedirs(CACHE_DIR, exist_ok=True)
        self._items = None
        self._characters = None
        self._promotions = None
        self._skill_trees = None

    # --------------------------------------------------------------
    def _load_json(self, name):
        path = os.path.join(CACHE_DIR, f"{name}.json")
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        url = f"{BASE_URL}/{self.lang}/{name}.json"
        print(f"[FarmData] GET {url}")
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return data

    @property
    def items(self):
        if self._items is None:
            self._items = self._load_json("items")
        return self._items

    @property
    def characters(self):
        if self._characters is None:
            self._characters = self._load_json("characters")
        return self._characters

    @property
    def promotions(self):
        if self._promotions is None:
            self._promotions = self._load_json("character_promotions")
        return self._promotions

    @property
    def skill_trees(self):
        if self._skill_trees is None:
            try:
                self._skill_trees = self._load_json("character_skill_trees")
            except Exception as e:
                print(f"[FarmData] skill_trees недоступны: {e}")
                self._skill_trees = {}
        return self._skill_trees

    # --------------------------------------------------------------
    def get_character_info(self, cid) -> dict:
        c = self.characters.get(str(cid), {})
        raw_path = c.get("path", "")
        raw_element = c.get("element", "")
        return {
            "id": str(cid),
            "name": c.get("name", "?"),
            "rarity": int(c.get("rarity", 4)),
            "path": PATH_RU.get(raw_path, raw_path),
            "element": ELEMENT_RU.get(raw_element, raw_element),
        }

    def get_item_info(self, item_id) -> dict:
        it = self.items.get(str(item_id), {})
        return {
            "id": str(item_id),
            "name": it.get("name", f"ID:{item_id}"),
            "icon": it.get("icon", ""),
            "rarity": int(it.get("rarity", 3)),
            "type": it.get("type", ""),
        }

    # --------------------------------------------------------------
    # Реликвии
    # --------------------------------------------------------------
    @property
    def relic_sets(self):
        """RU-версия наборов (для отображения)."""
        if getattr(self, "_relic_sets", None) is None:
            try:
                self._relic_sets = self._load_json("relic_sets")
            except Exception as e:
                print(f"[FarmData] relic_sets error: {e}")
                self._relic_sets = {}
        return self._relic_sets

    @property
    def relic_sets_en(self):
        """EN-версия — для матчинга имён из Prydwen."""
        if getattr(self, "_relic_sets_en", None) is None:
            try:
                self._relic_sets_en = self._load_json_en("relic_sets")
            except Exception as e:
                print(f"[FarmData] relic_sets_en error: {e}")
                self._relic_sets_en = {}
        return self._relic_sets_en

    def _load_json_en(self, name):
        """Загружает JSON из index_min/en/..."""
        path = os.path.join(CACHE_DIR, f"{name}_en.json")
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        url = f"{BASE_URL}/en/{name}.json"
        print(f"[FarmData] GET {url}")
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return data

    def get_relic_set_info_by_name(self, set_name: str) -> dict:
        """
        Ищет набор реликвий по имени.
        Порядок: точное RU → точное EN → частичное RU → частичное EN.
        Возвращает {"id": str, "name": str, "icon": str}.
        """
        if not set_name:
            return {"id": "", "name": set_name, "icon": ""}

        # Пропускаем комбинированные строки типа "2pc FUA + 2pc ATK"
        low = set_name.lower().strip()
        if "+" in low and "pc" in low:
            return {"id": "", "name": set_name, "icon": ""}

        def _fmt(sid, info, fallback_name):
            return {
                "id": str(sid),
                "name": info.get("name", fallback_name),
                "icon": info.get("icon", ""),
            }

        # 1. Точное совпадение в RU
        for sid, info in self.relic_sets.items():
            if info.get("name", "").lower().strip() == low:
                return _fmt(sid, info, set_name)

        # 2. Точное совпадение в EN (Prydwen даёт английские имена)
        try:
            en = self.relic_sets_en
        except Exception:
            en = {}
        for sid, info in en.items():
            if info.get("name", "").lower().strip() == low:
                return _fmt(sid, info, set_name)

        # 3. Частичное совпадение RU
        for sid, info in self.relic_sets.items():
            n = info.get("name", "").lower().strip()
            if n and (low in n or n in low):
                return _fmt(sid, info, set_name)

        # 4. Частичное совпадение EN
        for sid, info in en.items():
            n = info.get("name", "").lower().strip()
            if n and (low in n or n in low):
                return _fmt(sid, info, set_name)

        # Ничего не нашли
        return {"id": "", "name": set_name, "icon": ""}

    # --------------------------------------------------------------
    def get_promotion_materials(self, cid, from_stage: int = 0) -> dict:
        """
        Возвращает {item_id: total_num} для возвышения.
        from_stage: с какого этапа считать (0 = с нуля, 3 = с 3→4).
        Если from_stage >= 6 — пустой словарь.
        """
        cid = str(cid)
        promo = self.promotions.get(cid, {})
        stages = promo.get("materials", [])

        if from_stage >= len(stages):
            return {}

        totals = defaultdict(int)
        for stage_idx, stage in enumerate(stages):
            if stage_idx < from_stage:
                continue
            for m in stage:
                totals[str(m["id"])] += int(m.get("num", 0))
        return dict(totals)

    def get_trace_materials(self, cid) -> dict:
        cid = str(cid)
        tree = self.skill_trees.get(cid, {})
        totals = defaultdict(int)

        def walk(obj):
            if isinstance(obj, dict):
                if "materials" in obj and isinstance(obj["materials"], list):
                    for m in obj["materials"]:
                        if isinstance(m, dict) and "id" in m and "num" in m:
                            totals[str(m["id"])] += int(m["num"])
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v)

        walk(tree)
        return dict(totals)

    # --------------------------------------------------------------
    def get_full_farm_plan(self, cid, current_promo: int = 0) -> dict:
        """
        Полный план прокачки:
          promotion — только оставшиеся материалы возвышения
          traces    — материалы следов (полная стоимость)
        """
        info = self.get_character_info(cid)

        # Возвышение — только оставшееся с текущего уровня
        promo_mats = self.get_promotion_materials(cid, from_stage=current_promo)

        # Следы — полная стоимость (уровень следов API не отдаёт)
        trace_mats = self.get_trace_materials(cid)

        promo_list = []
        for mid, num in sorted(promo_mats.items()):
            it = self.get_item_info(mid)
            it["num"] = num
            promo_list.append(it)

        trace_list = []
        for mid, num in sorted(trace_mats.items()):
            it = self.get_item_info(mid)
            it["num"] = num
            trace_list.append(it)

        return {
            "info": info,
            "promotion": promo_list,
            "traces": trace_list,
        }
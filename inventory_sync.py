# inventory_sync.py
"""
Синхронизация данных аккаунта HSR через simnet.
Полный список персонажей + расчёт потребности в материалах
+ ноты (смола, Эхо войны, экспедиции).
"""

import os
import json
import asyncio

CACHE_DIR = "data/account_cache"
ROSTER_FILE = os.path.join(CACHE_DIR, "roster.json")
INVENTORY_FILE = os.path.join(CACHE_DIR, "inventory.json")


# ==============================================================
# Стоимость boss-материалов за каждое возвышение
# ==============================================================
BOSS_COST_4 = [0, 0, 0, 2, 5, 15, 28]   # 4★
BOSS_COST_5 = [0, 0, 0, 3, 7, 20, 35]   # 5★


def remaining_boss_mats(current_promo: int, rarity: int) -> int:
    """Сколько boss-материалов ещё нужно с текущего возвышения до MAX."""
    if current_promo >= 6:
        return 0
    table = BOSS_COST_5 if rarity == 5 else BOSS_COST_4
    return sum(table[current_promo + 1:7])


class InventorySync:
    def __init__(self, uid: str = "", ltoken: str = "", ltuid: str = ""):
        self.uid = str(uid)
        self.ltoken = ltoken
        self.ltuid = ltuid
        os.makedirs(CACHE_DIR, exist_ok=True)
        self._roster_cache = None

    # ==============================================================
    # Полный список персонажей (через simnet)
    # ==============================================================
    def get_full_roster(self) -> list:
        if self._roster_cache is not None:
            return self._roster_cache

        if self.ltoken and self.ltuid and self.uid:
            try:
                chars = self._fetch_via_simnet()
                if chars:
                    self._save_json(ROSTER_FILE, chars)
                    self._roster_cache = chars
                    print(f"[InventorySync] simnet: {len(chars)} персонажей")
                    return chars
            except Exception as e:
                print(f"[InventorySync] simnet error: {e}")
                cached = self._load_json(ROSTER_FILE, default=[])
                if cached:
                    print(f"[InventorySync] Кэш ростера: {len(cached)}")
                    self._roster_cache = cached
                    return cached

        print("[InventorySync] Нет cookie — ростер пуст")
        return []

    def _fetch_via_simnet(self) -> list:
        return asyncio.run(self._fetch_via_simnet_async())

    async def _fetch_via_simnet_async(self) -> list:
        import simnet

        cookies = {
            "ltoken_v2": self.ltoken,
            "ltuid_v2": self.ltuid,
            "ltoken": self.ltoken,
            "ltuid": self.ltuid,
        }

        async with simnet.StarRailClient(
            cookies, player_id=int(self.uid)
        ) as client:
            data = await client.get_starrail_characters(lang="ru")
            result = []
            for c in data.avatar_list:
                level = int(c.level)
                result.append({
                    "id": str(c.id),
                    "name": c.name,
                    "level": level,
                    "rarity": int(c.rarity),
                    "rank": int(c.rank),
                    "promotion": self._level_to_promotion(level),
                })
            return result

    @staticmethod
    def _level_to_promotion(level: int) -> int:
        if level >= 80: return 6
        if level >= 70: return 5
        if level >= 60: return 4
        if level >= 50: return 3
        if level >= 40: return 2
        if level >= 30: return 1
        return 0

    # ==============================================================
    # Ноты аккаунта (смола, Эхо войны, экспедиции)
    # ==============================================================
    def get_notes(self) -> dict:
        """
        Возвращает:
          {
            "current_stamina": int,
            "max_stamina": 300,
            "stamina_recover_time": "HH:MM:SS",
            "accepted_epedition_num": int,
            "total_expedition_num": int,
            "current_train_score": int,
            "max_train_score": int,
            "current_rogue_score": int,
            "max_rogue_score": int,
            "remaining_weekly_discounts": int,
            "max_weekly_discounts": int,
            "current_reserve_stamina": int,
            "is_reserve_stamina_full": bool,
          }
        """
        if not (self.ltoken and self.ltuid and self.uid):
            print("[InventorySync] get_notes: нет cookie/uid")
            return {}

        try:
            return asyncio.run(self._fetch_notes_async())
        except Exception as e:
            import traceback
            print(f"[InventorySync] get_notes error: {e}")
            traceback.print_exc()
            return {}

    # ==============================================================
    # Авто-детект использованных Эхо войны
    # ==============================================================
    def check_weekly_boss_use(self) -> dict:
        """
        Сравнивает remaining_weekly_discounts с сохранённым в
        data/weekly_state.json.
        Возвращает:
          {
            "delta": N,         # сколько боссов прошли с прошлой проверки
            "reset": bool,      # неделя сбросилась
            "current": int,     # текущее значение
            "prev": int,        # сохранённое значение
          }
        При delta > 0 — обновляет файл с новым значением.
        """
        state_path = os.path.join("data", "weekly_state.json")
        os.makedirs("data", exist_ok=True)

        prev_data = {}
        if os.path.exists(state_path):
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    prev_data = json.load(f)
            except Exception:
                prev_data = {}

        prev_value = int(prev_data.get("remaining", -1))

        notes = self.get_notes()
        cur_value = int(notes.get("remaining_weekly_discounts", -1))

        if cur_value < 0:
            return {"delta": 0, "reset": False,
                    "current": cur_value, "prev": prev_value}

        result = {"delta": 0, "reset": False,
                  "current": cur_value, "prev": prev_value}

        if prev_value == -1:
            # Первый запуск — просто сохраняем
            pass
        elif cur_value < prev_value:
            # Использовали N наград
            result["delta"] = prev_value - cur_value
        elif cur_value > prev_value:
            # Неделя сбросилась
            result["reset"] = True

        # Сохраняем актуальное значение
        try:
            from datetime import datetime
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump({
                    "remaining": cur_value,
                    "last_check": datetime.now().isoformat(timespec="seconds"),
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[WeeklyState] save error: {e}")

        return result

    async def _fetch_notes_async(self) -> dict:
        import simnet

        cookies = {
            "ltoken_v2": self.ltoken,
            "ltuid_v2": self.ltuid,
            "ltoken": self.ltoken,
            "ltuid": self.ltuid,
        }

        async with simnet.StarRailClient(
            cookies, player_id=int(self.uid)
        ) as client:
            print(f"[InventorySync] Запрашиваю ноты для UID {self.uid}")
            notes = await client.get_starrail_notes()
            print(f"[InventorySync] Сырой объект: {type(notes).__name__}")

            def g(name, default=0):
                return getattr(notes, name, default)

            rec = g("stamina_recover_time", None)
            if rec is not None and hasattr(rec, "total_seconds"):
                total = int(rec.total_seconds())
                h = total // 3600
                m = (total % 3600) // 60
                s = total % 60
                rec_str = f"{h:02d}:{m:02d}:{s:02d}"
            else:
                rec_str = str(rec) if rec else ""

            return {
                "current_stamina": int(g("current_stamina", 0)),
                "max_stamina": int(g("max_stamina", 300)),
                "stamina_recover_time": rec_str,
                "accepted_epedition_num": int(g("accepted_epedition_num", 0)),
                "total_expedition_num": int(g("total_expedition_num", 0)),
                "current_train_score": int(g("current_train_score", 0)),
                "max_train_score": int(g("max_train_score", 500)),
                "current_rogue_score": int(g("current_rogue_score", 0)),
                "max_rogue_score": int(g("max_rogue_score", 18000)),
                "remaining_weekly_discounts": int(g("remaining_weekly_discounts", 0)),
                "max_weekly_discounts": int(g("max_weekly_discounts", 3)),
                "current_reserve_stamina": int(g("current_reserve_stamina", 0)),
                "is_reserve_stamina_full": bool(g("is_reserve_stamina_full", False)),
            }

    # ==============================================================
    # Хелперы
    # ==============================================================
    def get_owned_character_ids(self) -> set:
        return {c["id"] for c in self.get_full_roster()}

    def get_character_info(self) -> dict:
        """{id: {level, rarity, rank, promotion, name}}"""
        return {c["id"]: c for c in self.get_full_roster()}

    # ==============================================================
    # Инвентарь (ручной ввод)
    # ==============================================================
    def load_inventory(self) -> dict:
        return self._load_json(INVENTORY_FILE, default={})

    def save_inventory(self, inventory: dict):
        self._save_json(INVENTORY_FILE, inventory)

    def set_material_count(self, material_id: str, count: int):
        inv = self.load_inventory()
        inv[str(material_id)] = int(count)
        self.save_inventory(inv)

    # ==============================================================
    # Расчёт потребности
    # ==============================================================
    def calculate_needs(self, materials_data: dict) -> dict:
        inventory = self.load_inventory()
        roster = self.get_full_roster()
        owned_info = {c["id"]: c for c in roster}

        has_trailblazer = any(
            str(cid).startswith("80") for cid in owned_info.keys()
        )

        result = {}
        for mid, m in materials_data.items():
            total = 0
            owned_required = 0
            enriched = []

            for c in m["characters"]:
                full_need = 65 if c["rarity"] == 5 else 50
                total += full_need

                cid = c["id"]
                is_tb = (cid == "trailblazer")

                if is_tb:
                    info = None
                    if has_trailblazer:
                        for rid, rinfo in owned_info.items():
                            if str(rid).startswith("80"):
                                info = rinfo
                                break
                    owned = has_trailblazer
                else:
                    info = owned_info.get(cid)
                    owned = info is not None

                if owned and info:
                    promotion = info["promotion"]
                    need_display = remaining_boss_mats(promotion, c["rarity"])
                    need_for_user = need_display
                else:
                    need_display = full_need
                    need_for_user = 0

                owned_required += need_for_user

                enriched.append({
                    "id": cid,
                    "name": c["name"],
                    "rarity": c["rarity"],
                    "owned": owned,
                    "level": info["level"] if info else None,
                    "promotion": info["promotion"] if info else None,
                    "need": need_display,
                    "full_need": full_need,
                })

            have = int(inventory.get(str(mid), 0))
            need_more = max(0, owned_required - have)

            result[mid] = {
                "name": m["name"],
                "have": have,
                "required_by_owned": owned_required,
                "total_required": total,
                "effective_required": owned_required,
                "need_more": need_more,
                "characters": enriched,
                "rarity": m["rarity"],
                "icon": m.get("icon", ""),
            }
        return result

    def fetch_profile(self) -> dict:
        """
        Профиль с Mihomo. ВАЖНО: и parsed-, и raw-API отдают
        только «витрину» игрока (до 8 персонажей).
        Полный ростер через них не получить.
        """
        import requests

        # 1. Parsed — приоритет, там уже готовые поля
        url = f"https://api.mihomo.me/sr_info_parsed/{self.uid}?lang=ru"
        try:
            r = requests.get(url, timeout=15)
            if r.status_code == 200:
                data = r.json()
                detail = data.get("detailInfo", {})
                avatars = detail.get("avatarDetailList", [])
                if avatars:
                    print(f"[InventorySync] sr_info_parsed: "
                          f"{len(avatars)} персонажей в витрине")
                    return data
                print("[InventorySync] sr_info_parsed пуст — fallback")
        except Exception as e:
            print(f"[InventorySync] sr_info_parsed error: {e}")

        # 2. Raw — тот же набор персонажей, но другая структура
        url = f"https://api.mihomo.me/sr_info/{self.uid}?lang=ru"
        try:
            r = requests.get(url, timeout=15)
            if r.status_code == 200:
                raw = r.json()
                # Приводим к тому же виду, что и parsed
                detail = raw.get("detailInfo", {})
                avatars = detail.get("avatarDetailList", [])
                if not avatars:
                    # иногда raw кладёт в "avatars"
                    avatars = raw.get("avatars") or raw.get("characters") or []
                    detail = {"avatarDetailList": avatars}
                if avatars:
                    print(f"[InventorySync] sr_info (raw): "
                          f"{len(avatars)} персонажей в витрине")
                    return {"detailInfo": detail}
                print("[InventorySync] sr_info (raw) тоже пуст")
        except Exception as e:
            print(f"[InventorySync] sr_info error: {e}")

        return {}

    # ==============================================================
    # Текущие реликвии персонажа (из Mihomo)
    # ==============================================================
    def get_character_relics(self, cid: str) -> dict:
        """
        Возвращает информацию о надетых реликвиях персонажа.
        {
          "relic_set_ids": [...],       # ID наборов
          "relic_set_names": [...],
          "ornament_set_ids": [...],
          "ornament_set_names": [...],
        }
        """
        profile = self.fetch_profile()
        detail = profile.get("detailInfo", {})
        avatars = detail.get("avatarDetailList", [])

        target = None
        for a in avatars:
            # avatarId может быть int
            if str(a.get("avatarId")) == str(cid):
                target = a
                break

        if not target:
            print(f"[InventorySync] Персонаж {cid} не найден в профиле "
                  f"(доступно: {[a.get('avatarId') for a in avatars][:5]}...)")
            return {
                "relic_set_ids": [],
                "relic_set_names": [],
                "ornament_set_ids": [],
                "ornament_set_names": [],
            }

        relic_ids, relic_names = [], []
        for r in target.get("relicList", []):
            sid = self._extract_set_id(r)
            if sid:
                relic_ids.append(str(sid))
                relic_names.append(self._get_relic_set_name(sid))

        ornament_ids, ornament_names = [], []
        for o in target.get("ornamentList", []):
            sid = self._extract_set_id(o)
            if sid:
                ornament_ids.append(str(sid))
                ornament_names.append(self._get_relic_set_name(sid))

        print(f"[InventorySync] {cid} — реликвии: {relic_ids}, "
              f"орнаменты: {ornament_ids}")

        return {
            "relic_set_ids": relic_ids,
            "relic_set_names": relic_names,
            "ornament_set_ids": ornament_ids,
            "ornament_set_names": ornament_names,
        }

    @staticmethod
    def _extract_set_id(relic: dict):
        """
        Достаёт ID набора из объекта реликвии.
        HoYoLab/Mihomo отдают либо 'setId', либо 'tid' (item_id).
        Формула Star Rail: setId = (tid // 100) % 1000.
        """
        sid = relic.get("setId")
        if sid:
            return str(sid)

        tid = relic.get("tid") or relic.get("item_id")
        if tid:
            try:
                return str((int(tid) // 100) % 1000)
            except Exception:
                return str(tid)
        return None

    def _get_relic_set_name(self, set_id) -> str:
        """Название набора по ID (из StarRailRes RU-кэша)."""
        try:
            cache_path = os.path.join("data", "wiki_cache", "relic_sets.json")
            if os.path.exists(cache_path):
                with open(cache_path, "r", encoding="utf-8") as f:
                    sets = json.load(f)
                info = sets.get(str(set_id), {})
                return info.get("name", f"Set {set_id}")
        except Exception:
            pass
        return f"Set {set_id}"

    # ==============================================================
    # JSON-хелперы
    # ==============================================================
    @staticmethod
    def _save_json(path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _load_json(path, default=None):
        if default is None:
            default = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
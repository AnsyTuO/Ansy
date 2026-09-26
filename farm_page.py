# farm_page.py
"""
Страница «План фарма»:
- выбор персонажа по иконке
- сплеш-арт + статус на аккаунте
- материалы возвышения (с учётом текущего уровня)
- материалы следов
- ручной ввод инвентаря с поиском → сигнал inventoryChanged
"""

import os
import json

import requests

from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QGraphicsDropShadowEffect, QMessageBox, QDialog,
                               QLineEdit, QCompleter)
from PySide6.QtGui import QPixmap, QColor
from PySide6.QtCore import Qt, Signal, QThread, QStringListModel


ICON_BASE = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master"
SPLASH_BASE = ("https://raw.githubusercontent.com/Mar-7th/StarRailRes/"
               "master/image/character_portrait")


# ============================================================
# Загрузчики картинок
# ============================================================
class SplashDownloader(QThread):
    loaded = Signal(str, QPixmap)

    def __init__(self, cid: str, max_size: int = 400):
        super().__init__()
        self.cid = cid
        self.max_size = max_size

    def run(self):
        url = f"{SPLASH_BASE}/{self.cid}.png"
        try:
            r = requests.get(url, timeout=20)
            if r.status_code != 200:
                return
            pix = QPixmap()
            pix.loadFromData(r.content)
            if pix.isNull():
                return
            scaled = pix.scaled(self.max_size, self.max_size,
                                Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.loaded.emit(self.cid, scaled)
        except Exception as e:
            print(f"[Splash] {url}: {e}")


class MatIconDownloader(QThread):
    loaded = Signal(QPixmap)

    def __init__(self, item_id: str, icon_path: str, size: int = 64):
        super().__init__()
        self.item_id = item_id
        self.icon_path = icon_path
        self.size = size

    def run(self):
        if not self.icon_path:
            return
        url = f"{ICON_BASE}/{self.icon_path}"
        try:
            r = requests.get(url, timeout=10)
            if r.status_code != 200:
                return
            pix = QPixmap()
            pix.loadFromData(r.content)
            if pix.isNull():
                return
            scaled = pix.scaled(self.size, self.size,
                                Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.loaded.emit(scaled)
        except Exception as e:
            print(f"[MatIcon] {url}: {e}")


_MAT_ICON_CACHE = {}
_MAT_ICON_PENDING = {}
_MAT_ICON_THREADS = set()


def get_mat_icon(item_id, icon_path, callback, size: int = 64):
    """Загружает иконку материала и передаёт её во все ожидающие виджеты."""
    key = f"{item_id}__{size}"

    if key in _MAT_ICON_CACHE:
        try:
            callback(_MAT_ICON_CACHE[key])
        except RuntimeError:
            pass
        return

    if key in _MAT_ICON_PENDING:
        _MAT_ICON_PENDING[key].append(callback)
        return

    _MAT_ICON_PENDING[key] = [callback]
    t = MatIconDownloader(str(item_id), icon_path, size=size)

    def _on(pm, k=key):
        _MAT_ICON_CACHE[k] = pm
        for cb in _MAT_ICON_PENDING.pop(k, []):
            try:
                cb(pm)
            except RuntimeError:
                pass

    def _cleanup(thread=t):
        _MAT_ICON_THREADS.discard(thread)
        try:
            thread.deleteLater()
        except RuntimeError:
            pass

    t.loaded.connect(_on)
    t.finished.connect(_cleanup)          # ← важно: убираем из set при завершении
    _MAT_ICON_THREADS.add(t)              # ← set вместо list
    t.start()


def shutdown_icon_threads(timeout_ms: int = 3000):
    """Дожидается завершения всех качающих потоков иконок."""
    for t in list(_MAT_ICON_THREADS):
        try:
            if t.isRunning():
                t.quit()
                t.wait(timeout_ms)
        except RuntimeError:
            pass
    _MAT_ICON_THREADS.clear()
    _MAT_ICON_PENDING.clear()

def material_source_text(item_id: str) -> str:
    sid = str(item_id)
    if sid == "2":
        return "Calyx (золотой)"
    if sid.startswith("1104"):
        return "Эхо войны"
    if sid.startswith("111"):
        return "Calyx следов"
    if sid.startswith("1101"):
        return "Обычные враги"
    return "Фарм"


def material_group(item_id: str) -> str:
    """Возвращает ключ группы для сортировки."""
    sid = str(item_id)
    if sid.startswith("1104"):
        return "boss"          # возвышение
    if sid.startswith("111"):
        return "trace"         # следы
    if sid == "2":
        return "common"        # кредиты
    if sid.startswith("110"):
        return "ascension"
    return "other"


# ============================================================
# Диалог ручного ввода инвентаря с поиском
# ============================================================
class InventoryInputDialog(QDialog):
    """Ручной ввод количества материалов с поиском и группировкой."""

    def __init__(self, parent=None, materials_data=None, current_inv=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedSize(640, 740)

        self._current_inv = current_inv or {}
        self._inputs = {}          # mid -> QLineEdit
        self._rows = []            # [(row_widget, name_lower, source_lower, mid)]
        self._headers = []         # [(header_widget, group_key)]
        self._group_of = {}        # mid -> group_key

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("UIDContainer")
        container.setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(container)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(0, 0, 0, 200))
        shadow.setOffset(0, 10)
        container.setGraphicsEffect(shadow)

        root = QVBoxLayout(container)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # -------------------- Заголовок --------------------
        title_bar = QFrame()
        title_bar.setObjectName("UIDTitleBar")
        title_bar.setAttribute(Qt.WA_StyledBackground, True)
        title_bar.setFixedHeight(40)
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(14, 0, 8, 0)

        title_lbl = QLabel("Инвентарь материалов")
        title_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 13px; font-weight: bold; "
            "background: transparent;"
        )
        tb.addWidget(title_lbl)
        tb.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(38, 28)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent; color: #E2E8F0;
                border: none; font-size: 14px; font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #C75C5C; color: #FFFFFF; }
        """)
        close_btn.clicked.connect(self.reject)
        tb.addWidget(close_btn)
        root.addWidget(title_bar)

        # -------------------- Панель поиска --------------------
        search_wrap = QWidget()
        search_wrap.setStyleSheet("background: transparent;")
        sw = QVBoxLayout(search_wrap)
        sw.setContentsMargins(20, 12, 20, 6)
        sw.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "🔍  Поиск по названию или источнику…"
        )
        self.search_input.setStyleSheet("""
            QLineEdit {
                background: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 10px;
                padding: 10px 14px;
                color: #FFFFFF;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #F4E8C1;
                background: rgba(255, 255, 255, 0.14);
            }
        """)
        self.search_input.textChanged.connect(self._apply_filter)
        sw.addWidget(self.search_input)

        # Подсказка с количеством
        self.hint_lbl = QLabel("")
        self.hint_lbl.setStyleSheet(
            "color: #5A6A7A; font-size: 10px; font-style: italic; "
            "background: transparent;"
        )
        sw.addWidget(self.hint_lbl)

        root.addWidget(search_wrap)

        # -------------------- Список материалов --------------------
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.05); width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: rgba(244, 232, 193, 0.55);
                border-radius: 4px; min-height: 30px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        content = QWidget()
        content.setAttribute(Qt.WA_TranslucentBackground)
        cl = QVBoxLayout(content)
        cl.setContentsMargins(20, 4, 20, 12)
        cl.setSpacing(4)

        # Соберём материалы, сгруппируем
        grouped = {"boss": [], "trace": [], "common": [],
                   "ascension": [], "other": []}
        for mid, m in (materials_data or {}).items():
            g = material_group(mid)
            grouped[g].append((mid, m))

        # Сортируем внутри групп по имени
        for g in grouped:
            grouped[g].sort(key=lambda x: x[1].get("name", "").lower())

        # Заголовки групп
        GROUP_TITLES = {
            "boss":      "МАТЕРИАЛЫ ВОЗВЫШЕНИЯ (ЭХО ВОЙНЫ)",
            "trace":     "МАТЕРИАЛЫ СЛЕДОВ (CALYX)",
            "common":    "ОБЩИЕ МАТЕРИАЛЫ",
            "ascension": "МАТЕРИАЛЫ ВОЗВЫШЕНИЯ (ОБЫЧНЫЕ)",
            "other":     "ПРОЧЕЕ",
        }

        for g in ("boss", "trace", "common", "ascension", "other"):
            items = grouped[g]
            if not items:
                continue

            header = QLabel(GROUP_TITLES[g])
            header.setStyleSheet(
                "color: #F4E8C1; font-size: 10px; font-weight: bold; "
                "letter-spacing: 2px; background: transparent; "
                "padding: 10px 2px 4px 2px;"
            )
            cl.addWidget(header)
            self._headers.append((header, g))

            for mid, m in items:
                row_w = self._make_row(mid, m)
                cl.addWidget(row_w)
                self._group_of[str(mid)] = g

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll, stretch=1)

        # -------------------- Кнопки --------------------
        btn_wrap = QWidget()
        btn_wrap.setStyleSheet("background: transparent;")
        bw = QHBoxLayout(btn_wrap)
        bw.setContentsMargins(20, 8, 20, 16)
        bw.setSpacing(8)

        clear_btn = QPushButton("Очистить всё")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet("""
            QPushButton {
                background: transparent; color: #FF9A9A;
                border: 1px solid rgba(255, 154, 154, 0.35);
                border-radius: 8px; padding: 8px 16px; font-size: 12px;
            }
            QPushButton:hover {
                background: rgba(255, 154, 154, 0.15);
                border: 1px solid rgba(255, 154, 154, 0.7);
            }
        """)
        clear_btn.clicked.connect(self._clear_all)
        bw.addWidget(clear_btn)

        bw.addStretch()

        cancel = QPushButton("Отмена")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setStyleSheet("""
            QPushButton {
                background: transparent; color: #8A9BA8;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 8px; padding: 8px 20px; font-size: 12px;
            }
            QPushButton:hover { color: #E2E8F0; }
        """)
        cancel.clicked.connect(self.reject)
        bw.addWidget(cancel)

        save = QPushButton("Сохранить")
        save.setCursor(Qt.PointingHandCursor)
        save.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.20);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.45);
                border-radius: 8px; padding: 8px 24px;
                font-size: 13px; font-weight: bold;
            }
            QPushButton:hover { background: rgba(244, 232, 193, 0.35); }
        """)
        save.clicked.connect(self.accept)
        bw.addWidget(save)

        root.addWidget(btn_wrap)

        container.setStyleSheet("""
            QFrame#UIDContainer {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1a2942, stop:1 #0d1524);
                border-radius: 16px;
                border: 1px solid rgba(255, 255, 255, 0.10);
            }
            QFrame#UIDTitleBar {
                background: rgba(20, 30, 45, 0.62);
                border-bottom: 1px solid rgba(255, 255, 255, 0.10);
                border-top-left-radius: 16px;
                border-top-right-radius: 16px;
            }
        """)

        # Обновим счётчик
        self._apply_filter()

    # ------------------------------------------------------------
    def _make_row(self, mid, m) -> QWidget:
        row_w = QWidget()
        row_w.setStyleSheet("background: transparent;")
        h = QHBoxLayout(row_w)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(8)

        # ---------- Иконка ----------
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(28, 28)
        icon_lbl.setStyleSheet("background: transparent;")
        icon_lbl.setAlignment(Qt.AlignCenter)
        h.addWidget(icon_lbl)
        icon_path = m.get("icon", "")
        if icon_path:
            def apply(pm, lbl=icon_lbl):
                try:
                    lbl.setPixmap(pm)
                except RuntimeError:
                    pass
            get_mat_icon(str(mid), icon_path, apply, size=28)

        # ---------- Название ----------
        name = m.get("name", "?")
        name_lbl = QLabel(name[:48])
        name_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 13px; background: transparent;"
        )
        name_lbl.setFixedWidth(240)
        h.addWidget(name_lbl)

        # ---------- Источник ----------
        src = QLabel(material_source_text(mid))
        src.setStyleSheet(
            "color: #5A6A7A; font-size: 10px; background: transparent;"
        )
        h.addWidget(src, stretch=1)

        # ---------- Кнопка «−» ----------
        step_btn_style = """
            QPushButton {
                background: rgba(244, 232, 193, 0.10);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.35);
                border-radius: 6px;
                font-size: 17px;
                font-weight: bold;
                padding: 0;
                padding-bottom: 2px;
            }
            QPushButton:hover {
                background: rgba(244, 232, 193, 0.28);
                border: 1px solid rgba(244, 232, 193, 0.75);
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background: rgba(244, 232, 193, 0.48);
                color: #1A2942;
            }
        """

        minus_btn = QPushButton("−")
        minus_btn.setFixedSize(28, 28)
        minus_btn.setCursor(Qt.PointingHandCursor)
        minus_btn.setStyleSheet(step_btn_style)
        minus_btn.setToolTip("−1\nShift: −10\nCtrl: −100")
        h.addWidget(minus_btn)

        # ---------- Поле ввода ----------
        inp = QLineEdit(str(self._current_inv.get(str(mid), 0)))
        inp.setFixedWidth(80)
        inp.setAlignment(Qt.AlignRight)
        inp.setStyleSheet("""
            QLineEdit {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 6px;
                padding: 4px 8px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 1px solid #F4E8C1;
                background: rgba(255, 255, 255, 0.12);
            }
        """)
        h.addWidget(inp)

        # ---------- Кнопка «+» ----------
        plus_btn = QPushButton("+")
        plus_btn.setFixedSize(28, 28)
        plus_btn.setCursor(Qt.PointingHandCursor)
        plus_btn.setStyleSheet(step_btn_style)
        plus_btn.setToolTip("+1\nShift: +10\nCtrl: +100")
        h.addWidget(plus_btn)

        # ---------- Логика шага ----------
        from PySide6.QtWidgets import QApplication

        def step(delta: int, line: QLineEdit = inp):
            try:
                cur = int(line.text() or 0)
            except ValueError:
                cur = 0
            mods = QApplication.keyboardModifiers()
            if mods & Qt.ControlModifier:
                mult = 100
            elif mods & Qt.ShiftModifier:
                mult = 10
            else:
                mult = 1
            new = max(0, cur + delta * mult)
            line.setText(str(new))
            self._apply_filter()          # обновить счётчик "заполнено"

        minus_btn.clicked.connect(lambda _, d=-1: step(d))
        plus_btn.clicked.connect(lambda _, d=+1: step(d))

        # Колесо мыши на поле — шаг без кнопок
        def on_wheel(event, line=inp):
            delta = 1 if event.angleDelta().y() > 0 else -1
            mods = QApplication.keyboardModifiers()
            if mods & Qt.ControlModifier:
                delta *= 100
            elif mods & Qt.ShiftModifier:
                delta *= 10
            try:
                cur = int(line.text() or 0)
            except ValueError:
                cur = 0
            line.setText(str(max(0, cur + delta)))
            self._apply_filter()

        inp.wheelEvent = on_wheel

        self._inputs[str(mid)] = inp
        self._rows.append((row_w, name.lower(),
                           material_source_text(mid).lower(), str(mid)))
        return row_w

    # ------------------------------------------------------------
    def _apply_filter(self):
        """Скрывает строки, не соответствующие поисковому запросу."""
        query = self.search_input.text().strip().lower()
        visible_count = 0
        total = 0
        per_group_visible = {}

        for row_w, name, src, mid in self._rows:
            total += 1
            if not query or query in name or query in src:
                row_w.setVisible(True)
                visible_count += 1
                g = self._group_of.get(mid, "other")
                per_group_visible[g] = per_group_visible.get(g, 0) + 1
            else:
                row_w.setVisible(False)

        # Заголовки — скрываем, если в группе пусто
        for header, g in self._headers:
            header.setVisible(per_group_visible.get(g, 0) > 0)

        if query:
            self.hint_lbl.setText(
                f"Показано {visible_count} из {total} материалов"
            )
        else:
            filled = sum(1 for mid, inp in self._inputs.items()
                         if inp.text().strip() not in ("", "0"))
            self.hint_lbl.setText(
                f"Всего {total} материалов, "
                f"заполнено ненулевых: {filled}"
            )

    # ------------------------------------------------------------
    def _clear_all(self):
        for inp in self._inputs.values():
            inp.setText("0")
        self._apply_filter()

    # ------------------------------------------------------------
    def get_values(self) -> dict:
        out = {}
        for mid, inp in self._inputs.items():
            try:
                out[mid] = int(inp.text() or 0)
            except ValueError:
                out[mid] = 0
        return out


# ============================================================
# Страница «План фарма»
# ============================================================
class FarmPage(QWidget):
    inventoryChanged = Signal(dict)

    def __init__(self, farm_data, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.farm_data = farm_data

        self.roster = []
        self.selected_cid = None
        self._char_buttons = {}
        self._splash_thread = None
        self._inventory = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # ---------- Полоса выбора персонажа ----------
        self.selector_frame = QFrame()
        self.selector_frame.setObjectName("SummaryPanel")
        self.selector_frame.setAttribute(Qt.WA_StyledBackground, True)
        self.selector_frame.setFixedHeight(140)

        sel_shadow = QGraphicsDropShadowEffect(self)
        sel_shadow.setBlurRadius(30)
        sel_shadow.setColor(QColor(0, 0, 0, 180))
        sel_shadow.setOffset(0, 8)
        self.selector_frame.setGraphicsEffect(sel_shadow)

        sel_layout = QVBoxLayout(self.selector_frame)
        sel_layout.setContentsMargins(14, 8, 14, 8)
        sel_layout.setSpacing(4)

        sel_title = QLabel("ВЫБЕРИТЕ ПЕРСОНАЖА")
        sel_title.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 2px; background: transparent;"
        )
        sel_layout.addWidget(sel_title)

        self.selector_scroll = QScrollArea()
        self.selector_scroll.setWidgetResizable(True)
        self.selector_scroll.setFrameShape(QFrame.NoFrame)
        self.selector_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.selector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.selector_scroll.setAttribute(Qt.WA_TranslucentBackground)
        self.selector_scroll.viewport().setAutoFillBackground(False)
        self.selector_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }

            QScrollBar:horizontal {
                background: transparent;
                height: 6px;
                margin: 4px 8px 0 8px;
                border: none;
            }
            QScrollBar::handle:horizontal {
                background: rgba(244, 232, 193, 0.35);
                border-radius: 3px;
                min-width: 50px;
            }
            QScrollBar::handle:horizontal:hover {
                background: rgba(244, 232, 193, 0.75);
            }
            QScrollBar::add-line:horizontal,
            QScrollBar::sub-line:horizontal {
                width: 0px; height: 0px; background: transparent;
            }
            QScrollBar::add-page:horizontal,
            QScrollBar::sub-page:horizontal {
                background: transparent;
            }
        """)

        self.selector_content = QWidget()
        self.selector_content.setAttribute(Qt.WA_TranslucentBackground)
        self.selector_layout = QHBoxLayout(self.selector_content)
        self.selector_layout.setContentsMargins(4, 4, 4, 4)
        self.selector_layout.setSpacing(8)
        self.selector_layout.setAlignment(Qt.AlignLeft)

        self.selector_scroll.setWidget(self.selector_content)
        sel_layout.addWidget(self.selector_scroll)
        root.addWidget(self.selector_frame)

        # ---------- Основная область ----------
        self.main_area = QFrame()
        self.main_area.setObjectName("MaterialColumn")
        self.main_area.setAttribute(Qt.WA_StyledBackground, True)

        main_shadow = QGraphicsDropShadowEffect(self)
        main_shadow.setBlurRadius(24)
        main_shadow.setColor(QColor(0, 0, 0, 160))
        main_shadow.setOffset(0, 6)
        self.main_area.setGraphicsEffect(main_shadow)

        main_layout = QHBoxLayout(self.main_area)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(18)

        # ---------- Левая колонка ----------
        left_wrap = QWidget()
        left_wrap.setFixedWidth(400)
        left_wrap.setStyleSheet("background: transparent;")

        left_col = QVBoxLayout(left_wrap)
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(12)

        # Сплеш
        self.splash_wrap = QFrame()
        self.splash_wrap.setAttribute(Qt.WA_StyledBackground, True)
        self.splash_wrap.setStyleSheet("""
            background: qradialgradient(
                cx:0.5, cy:0.5, radius:0.8,
                fx:0.5, fy:0.5,
                stop:0 rgba(244, 232, 193, 0.10),
                stop:1 rgba(0, 0, 0, 0)
            );
            border-radius: 20px;
        """)

        sw_layout = QVBoxLayout(self.splash_wrap)
        sw_layout.setContentsMargins(8, 8, 8, 8)

        self.splash_label = QLabel()
        self.splash_label.setAlignment(Qt.AlignCenter)
        self.splash_label.setStyleSheet(
            "background: transparent; color: #5A6A7A; font-size: 13px;"
        )
        self.splash_label.setText("Выберите персонажа")
        self.splash_label.setMinimumHeight(360)
        sw_layout.addWidget(self.splash_label)
        left_col.addWidget(self.splash_wrap, stretch=1)

        # Панель статуса
        self.status_panel = QFrame()
        self.status_panel.setObjectName("SummaryPanel")
        self.status_panel.setAttribute(Qt.WA_StyledBackground, True)
        self.status_panel.setFixedHeight(140)

        sp = QVBoxLayout(self.status_panel)
        sp.setContentsMargins(16, 12, 16, 12)
        sp.setSpacing(4)

        self.status_title = QLabel("СТАТУС НА АККАУНТЕ")
        self.status_title.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        sp.addWidget(self.status_title)

        self.status_owned = QLabel("Не выбран")
        self.status_owned.setStyleSheet(
            "color: #E2E8F0; font-size: 15px; font-weight: bold; "
            "background: transparent;"
        )
        sp.addWidget(self.status_owned)

        self.status_level = QLabel("Уровень: —")
        self.status_level.setStyleSheet(
            "color: #8A9BA8; font-size: 12px; background: transparent;"
        )
        sp.addWidget(self.status_level)

        self.status_promo = QLabel("Возвышение: —")
        self.status_promo.setStyleSheet(
            "color: #8A9BA8; font-size: 12px; background: transparent;"
        )
        sp.addWidget(self.status_promo)

        self.status_eidolon = QLabel("Эйдолон: —")
        self.status_eidolon.setStyleSheet(
            "color: #8A9BA8; font-size: 12px; background: transparent;"
        )
        sp.addWidget(self.status_eidolon)

        left_col.addWidget(self.status_panel)

        main_layout.addWidget(left_wrap)

        # ---------- Правая колонка ----------
        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.right_scroll.setAttribute(Qt.WA_TranslucentBackground)
        self.right_scroll.viewport().setAutoFillBackground(False)
        self.right_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.04); width: 10px;
                margin: 4px 2px; border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: rgba(244, 232, 193, 0.55);
                border-radius: 5px; min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(244, 232, 193, 0.85);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        self.right_content = QWidget()
        self.right_content.setAttribute(Qt.WA_TranslucentBackground)
        self.right_content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        self.right_layout = QVBoxLayout(self.right_content)
        self.right_layout.setContentsMargins(4, 4, 4, 4)
        self.right_layout.setSpacing(10)

        self.right_scroll.setWidget(self.right_content)

        # Кнопки + скролл
        right_col = QVBoxLayout()
        right_col.setSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.inv_btn = QPushButton("✎  Редактировать инвентарь")
        self.inv_btn.setCursor(Qt.PointingHandCursor)
        self.inv_btn.setFixedHeight(34)
        self.inv_btn.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.15);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.35);
                border-radius: 8px;
                padding: 4px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: rgba(244, 232, 193, 0.30); }
        """)
        self.inv_btn.clicked.connect(self._open_inventory_dialog)
        btn_row.addWidget(self.inv_btn)

        btn_row.addStretch()
        right_col.addLayout(btn_row)
        right_col.addWidget(self.right_scroll, stretch=1)

        main_layout.addLayout(right_col, stretch=1)

        root.addWidget(self.main_area, stretch=1)

    def shutdown_threads(self, timeout_ms: int = 2000):
        """Останавливает фоновые потоки страницы перед закрытием."""
        if self._splash_thread is not None:
            try:
                if self._splash_thread.isRunning():
                    self._splash_thread.quit()
                    self._splash_thread.wait(timeout_ms)
            except RuntimeError:
                pass
        from farm_page import shutdown_icon_threads
        shutdown_icon_threads(timeout_ms)

    # ============================================================
    def _open_inventory_dialog(self):
        try:
            materials = self.farm_data.items
        except Exception:
            materials = {}

        if not materials:
            QMessageBox.warning(self, "Инвентарь", "Кэш материалов пуст.")
            return

        # Оставляем только материалы возвышения/следов/кредиты
        filtered = {}
        for mid, m in materials.items():
            sid = str(mid)
            if sid == "2" or sid.startswith("110") or sid.startswith("111"):
                filtered[mid] = m

        from inventory_sync import InventorySync
        from main import get_saved_data
        d = get_saved_data()
        if not d.get("uid"):
            QMessageBox.warning(self, "Инвентарь",
                                "Сначала сохраните UID в настройках.")
            return

        sync = InventorySync(d["uid"], d["ltoken"], d["ltuid"])
        current = sync.load_inventory()

        dlg = InventoryInputDialog(
            self,
            materials_data=filtered,
            current_inv=current,
        )
        if dlg.exec() != QDialog.Accepted:
            return

        values = dlg.get_values()
        sync.save_inventory(values)
        self._inventory = values

        # Сигнал наверх — MaterialsPage пересчитает колонки
        self.inventoryChanged.emit(values)

        # Перерисовка плана
        if self.selected_cid:
            promo_lvl = 0
            info = next((c for c in self.roster
                         if c["id"] == self.selected_cid), None)
            if info:
                promo_lvl = info.get("promotion", 0)
            plan = self.farm_data.get_full_farm_plan(
                self.selected_cid, current_promo=promo_lvl
            )
            self._render_plan(plan)

    # ============================================================
    # Внешние данные
    # ============================================================
    def set_roster(self, roster: list):
        self.roster = roster or []

        for btn in self._char_buttons.values():
            btn.deleteLater()
        self._char_buttons.clear()

        while self.selector_layout.count():
            item = self.selector_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        roster_sorted = sorted(
            self.roster,
            key=lambda c: (-c.get("rarity", 4), c.get("name", ""))
        )

        for c in roster_sorted:
            btn = self._make_char_button(c)
            self._char_buttons[c["id"]] = btn
            self.selector_layout.addWidget(btn)

        self.selector_layout.addStretch(1)

        if roster_sorted and self.selected_cid is None:
            self.select_character(roster_sorted[0]["id"])
        elif self.selected_cid:
            for cid, btn in self._char_buttons.items():
                btn._update_style(cid == self.selected_cid)
            self._update_status(self.selected_cid)

    def set_inventory(self, inventory: dict):
        self._inventory = inventory or {}
        if self.selected_cid:
            promo_lvl = 0
            info = next((c for c in self.roster if c["id"] == self.selected_cid), None)
            if info:
                promo_lvl = info.get("promotion", 0)
            plan = self.farm_data.get_full_farm_plan(
                self.selected_cid, current_promo=promo_lvl
            )
            self._render_plan(plan)

    # ============================================================
    def _make_char_button(self, char: dict) -> QPushButton:
        cid = char["id"]
        name = char.get("name", "?")
        level = char.get("level", 0)
        rarity = char.get("rarity", 4)

        btn = QPushButton()
        btn.setFixedSize(72, 90)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(f"{name} · ур. {level}")

        layout = QVBoxLayout(btn)
        layout.setContentsMargins(2, 4, 2, 4)
        layout.setSpacing(2)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(48, 48)
        icon_lbl.setStyleSheet("background: transparent;")
        icon_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_lbl, alignment=Qt.AlignHCenter)

        name_lbl = QLabel(name)
        name_lbl.setAlignment(Qt.AlignCenter)
        name_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 10px; font-weight: bold; "
            "background: transparent;"
        )
        if len(name) > 12:
            name_lbl.setText(name[:11] + "…")
        layout.addWidget(name_lbl)

        border_color = "#F4D98C" if rarity == 5 else "#C5A8F0"

        def update_style(selected=False):
            bg = ("rgba(244, 232, 193, 0.25)" if selected
                  else "rgba(255,255,255,0.06)")
            border = ("rgba(244, 232, 193, 0.95)" if selected
                      else border_color + "66")
            width = 2 if selected else 1
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    border: {width}px solid {border};
                    border-radius: 10px;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background-color: rgba(244, 232, 193, 0.18);
                }}
            """)

        update_style(False)
        btn._update_style = update_style

        from main import CHAR_ICONS
        def apply_icon(pixmap, lbl=icon_lbl):
            try:
                lbl.setPixmap(pixmap)
            except RuntimeError:
                pass
        CHAR_ICONS.get(cid, apply_icon)

        btn.clicked.connect(lambda _, c=cid: self.select_character(c))
        return btn

    # ============================================================
    def select_character(self, cid: str):
        for c, btn in self._char_buttons.items():
            btn._update_style(c == cid)
        self.selected_cid = cid

        # Сплеш
        self.splash_label.setText("Загрузка портрета…")
        self.splash_label.setPixmap(QPixmap())

        # Дожидаемся предыдущего потока, чтобы он не удалился «на ходу»
        if self._splash_thread is not None:
            try:
                if self._splash_thread.isRunning():
                    self._splash_thread.quit()
                    self._splash_thread.wait(1500)
            except RuntimeError:
                pass

        self._splash_thread = SplashDownloader(cid, max_size=380)
        self._splash_thread.loaded.connect(self._on_splash_loaded)
        self._splash_thread.start()

        self._update_status(cid)

        promo_lvl = 0
        info = next((c for c in self.roster if c["id"] == cid), None)
        if info:
            promo_lvl = info.get("promotion", 0)

        plan = self.farm_data.get_full_farm_plan(cid, current_promo=promo_lvl)
        self._render_plan(plan)

    def _on_splash_loaded(self, cid, pixmap):
        if cid != self.selected_cid:
            return
        try:
            self.splash_label.setText("")
            self.splash_label.setPixmap(pixmap)
        except RuntimeError:
            pass

    # ============================================================
    def _update_status(self, cid):
        info = next((c for c in self.roster if c["id"] == cid), None)
        if not info:
            self.status_owned.setText("✕ Не получен")
            self.status_owned.setStyleSheet(
                "color: #8A9BA8; font-size: 15px; font-weight: bold; "
                "background: transparent;"
            )
            self.status_level.setText("Уровень: —")
            self.status_promo.setText("Возвышение: —")
            self.status_eidolon.setText("Эйдолон: —")
            return

        self.status_owned.setText("✓ На аккаунте")
        self.status_owned.setStyleSheet(
            "color: #A8F0C5; font-size: 15px; font-weight: bold; "
            "background: transparent;"
        )

        level = info.get("level", 0)
        promo = info.get("promotion", 0)
        rank = info.get("rank", 0)

        self.status_level.setText(f"Уровень: {level}")
        self.status_promo.setText(f"Возвышение: {promo} / 6")
        self.status_eidolon.setText(f"Эйдолон: E{rank}")

    # ============================================================
    def _clear_right(self):
        while self.right_layout.count():
            item = self.right_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

    # ============================================================
    # Отрисовка плана
    # ============================================================
    def _render_plan(self, plan: dict):
        self._clear_right()
        info = plan["info"]

        # Заголовок
        header = QFrame()
        header.setAttribute(Qt.WA_StyledBackground, True)
        header.setStyleSheet(
            "background: rgba(255, 255, 255, 0.05); border-radius: 10px;"
        )
        hl = QVBoxLayout(header)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(2)

        name_lbl = QLabel(f"{info['name']}   {'★' * info['rarity']}")
        color = "#F4D98C" if info["rarity"] == 5 else "#C5A8F0"
        name_lbl.setStyleSheet(
            f"color: {color}; font-size: 22px; font-weight: bold; "
            f"background: transparent;"
        )
        hl.addWidget(name_lbl)

        meta_lbl = QLabel(f"{info['path']} · {info['element']}")
        meta_lbl.setStyleSheet(
            "color: #8A9BA8; font-size: 12px; background: transparent;"
        )
        hl.addWidget(meta_lbl)
        self.right_layout.addWidget(header)

        # ---- Сводка по прогрессу ----
        summary = self._make_summary(plan)
        if summary:
            self.right_layout.addWidget(summary)

        # ВОЗВЫШЕНИЕ
        self.right_layout.addWidget(self._section_title("ВОЗВЫШЕНИЕ"))
        if plan["promotion"]:
            for item in plan["promotion"]:
                self.right_layout.addWidget(self._material_row(item))
        else:
            done = QLabel("✓ Возвышение завершено")
            done.setStyleSheet(
                "color: #A8F0C5; font-size: 13px; font-weight: bold; "
                "background: transparent; padding: 12px 4px;"
            )
            done.setAlignment(Qt.AlignCenter)
            self.right_layout.addWidget(done)

        # СЛЕДЫ
        if plan["traces"]:
            self.right_layout.addWidget(self._section_title("СЛЕДЫ"))
            for item in plan["traces"]:
                self.right_layout.addWidget(self._material_row(item))

        self.right_layout.addStretch(1)

    def _make_summary(self, plan: dict) -> QFrame | None:
        all_items = list(plan.get("promotion", [])) + list(plan.get("traces", []))
        if not all_items:
            return None

        total_need = sum(int(i.get("num", 0)) for i in all_items)
        if total_need == 0:
            return None

        total_have = 0
        for i in all_items:
            have = int(self._inventory.get(str(i.get("id")), 0))
            need = int(i.get("num", 0))
            total_have += min(have, need)

        progress = total_have / total_need
        color = ("#A8F0C5" if progress >= 0.999
                 else "#FFE0B0" if progress >= 0.5
                 else "#E2E8F0")

        # Внешний блок — без рамки, только лёгкий фон
        wrap = QFrame()
        wrap.setAttribute(Qt.WA_StyledBackground, True)
        wrap.setStyleSheet("""
            background: rgba(244, 232, 193, 0.05);
            border: none;
            border-radius: 10px;
        """)
        l = QVBoxLayout(wrap)
        l.setContentsMargins(14, 12, 14, 12)
        l.setSpacing(8)

        title = QLabel("ОБЩИЙ ПРОГРЕСС ПРОКАЧКИ")
        title.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        l.addWidget(title)

        text = QLabel(f"{total_have} / {total_need}  ({int(progress*100)}%)")
        text.setStyleSheet(
            f"color: {color}; font-size: 18px; font-weight: bold; "
            f"background: transparent;"
        )
        l.addWidget(text)

        # Настоящий прогресс-бар без рамок
        from PySide6.QtWidgets import QProgressBar
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setValue(int(progress * 1000))
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        bar.setStyleSheet(f"""
            QProgressBar {{
                background: rgba(255, 255, 255, 0.08);
                border: none;
                border-radius: 3px;
                padding: 0;
            }}
            QProgressBar::chunk {{
                background: {color};
                border-radius: 3px;
            }}
        """)
        l.addWidget(bar)

        return wrap

    def _section_title(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #F4E8C1; font-size: 12px; font-weight: bold; "
            "letter-spacing: 2px; background: transparent; "
            "padding: 10px 0 2px 0;"
        )
        return lbl

    # ============================================================
    # Строка материала
    # ============================================================
    def _material_row(self, item: dict) -> QFrame:
        row = QFrame()
        row.setAttribute(Qt.WA_StyledBackground, True)
        row.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.setFixedHeight(64)
        row.setStyleSheet("""
            QFrame {
                background: rgba(255, 255, 255, 0.04);
                border-radius: 10px;
            }
        """)

        h = QHBoxLayout(row)
        h.setContentsMargins(10, 8, 14, 8)
        h.setSpacing(12)

        item_id = item.get("id", "")
        icon_path = item.get("icon", "")

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(48, 48)
        icon_lbl.setStyleSheet("background: transparent;")
        icon_lbl.setAlignment(Qt.AlignCenter)
        h.addWidget(icon_lbl)

        if icon_path:
            def apply_big(pm, lbl=icon_lbl):
                try:
                    lbl.setPixmap(pm)
                except RuntimeError:
                    pass
            get_mat_icon(item_id, icon_path, apply_big, size=48)

        name_col = QVBoxLayout()
        name_col.setSpacing(2)
        name_col.setContentsMargins(0, 0, 0, 0)

        name_lbl = QLabel(item.get("name", "?"))
        name_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 14px; background: transparent;"
        )
        name_col.addWidget(name_lbl)

        src_text = QLabel(material_source_text(item_id))
        src_text.setStyleSheet(
            "color: #5A6A7A; font-size: 11px; background: transparent;"
        )
        name_col.addWidget(src_text)

        h.addLayout(name_col, stretch=1)

        have = int(self._inventory.get(str(item_id), 0))
        need = int(item.get("num", 0))

        if need == 0:
            color = "#5A6A7A"
        elif have >= need:
            color = "#A8F0C5"
        elif have > 0:
            color = "#FFE0B0"
        else:
            color = "#E2E8F0"

        cnt_lbl = QLabel(f"{have} / {need}")
        cnt_lbl.setStyleSheet(
            f"color: {color}; font-size: 16px; font-weight: bold; "
            f"background: transparent;"
        )
        cnt_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        cnt_lbl.setFixedWidth(120)
        h.addWidget(cnt_lbl)

        return row
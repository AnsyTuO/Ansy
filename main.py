# main.py
"""
HSR Material Tracker — главное приложение.
"""
import sys
import os
import json
import requests
from datetime import datetime, timedelta
from farm_data import FarmData
from farm_page import FarmPage, InventoryInputDialog
from calendar_page import CalendarPage, NotesThread
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QFrame, QScrollArea, QGraphicsDropShadowEffect,
                               QSizePolicy, QDialog, QLineEdit, QCheckBox)
from PySide6.QtGui import QPixmap, QPainter, QColor, QCursor, QFontMetrics
from PySide6.QtCore import Qt, Signal, QThread, QTimer, QObject, QEvent


SETTINGS_FILE = "settings.json"

# ============================================================
# QLabel с авто-обрезкой и многоточием
# ============================================================
class ElidedLabel(QLabel):
    """QLabel, который обрезает текст и добавляет '…' по ширине."""
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setToolTip(text)   # полный текст в подсказке при наведении
        super().setText(text)

    def setText(self, text):
        self._full_text = text
        self.setToolTip(text)
        self._update_elided()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self):
        if not self._full_text:
            super().setText("")
            return
        fm = QFontMetrics(self.font())
        avail = max(0, self.width() - 4)
        elided = fm.elidedText(self._full_text, Qt.ElideRight, avail)
        super().setText(elided)

# ============================================================
# Хелпер для путей (важно для .exe)
# ============================================================
def resource_path(rel: str) -> str:
    """Путь к ресурсу, который может лежать внутри exe (--add-data)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def load_settings() -> dict:
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data: dict):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Settings] Ошибка: {e}")


def get_saved_data() -> dict:
    d = load_settings()
    return {
        "uid": d.get("uid", ""),
        "ltoken": d.get("ltoken", ""),
        "ltuid": d.get("ltuid", ""),
        "remember": d.get("remember_uid", False),
    }


# ============================================================
# Поток загрузки данных
# ============================================================
class LoadDataThread(QThread):
    loaded = Signal(dict, dict, set)

    def __init__(self, uid, ltoken="", ltuid=""):
        super().__init__()
        self.uid = uid
        self.ltoken = ltoken
        self.ltuid = ltuid

    def run(self):
        try:
            from data_updater import DataUpdater
            from inventory_sync import InventorySync

            updater = DataUpdater(lang="ru")
            materials = updater.get_materials_data()

            sync = InventorySync(self.uid, self.ltoken, self.ltuid)
            needs = sync.calculate_needs(materials)
            owned = sync.get_owned_character_ids()

            self.loaded.emit(materials, needs, owned)
        except Exception as e:
            print(f"[LoadData] Ошибка: {e}")
            import traceback
            traceback.print_exc()
            self.loaded.emit({}, {}, set())


# ============================================================
# Диалог ввода UID + cookie
# ============================================================
class UIDDialog(QDialog):
    def __init__(self, parent=None, initial_uid="",
                 initial_ltoken="", initial_ltuid=""):
        super().__init__(parent)
        self.setWindowTitle("Введите данные аккаунта")
        self.setFixedSize(460, 460)
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._drag_pos = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.container = QFrame()
        self.container.setObjectName("UIDContainer")
        self.container.setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(self.container)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(0, 0, 0, 200))
        shadow.setOffset(0, 10)
        self.container.setGraphicsEffect(shadow)

        root = QVBoxLayout(self.container)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Верхняя панель
        self.title_bar = QFrame()
        self.title_bar.setObjectName("UIDTitleBar")
        self.title_bar.setAttribute(Qt.WA_StyledBackground, True)
        self.title_bar.setFixedHeight(40)

        tb = QHBoxLayout(self.title_bar)
        tb.setContentsMargins(14, 0, 8, 0)
        tb.setSpacing(4)

        tb_title = QLabel("HSR Material Tracker")
        tb_title.setStyleSheet(
            "color: #E2E8F0; font-size: 13px; font-weight: bold; "
            "background: transparent;"
        )
        tb.addWidget(tb_title)
        tb.addStretch()

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(38, 28)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #E2E8F0;
                border: none;
                font-size: 14px;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #C75C5C; color: #FFFFFF; }
            QPushButton:pressed { background-color: #A04040; }
        """)
        self.close_btn.clicked.connect(self.reject)
        tb.addWidget(self.close_btn)
        root.addWidget(self.title_bar)

        # Содержимое
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(8)

        self._add_label(layout, "UID Honkai: Star Rail")
        self.uid_input = self._add_input(layout, "Например: 702012861", initial_uid)

        self._add_label(layout, "ltoken_v2 (для полного списка персонажей)")
        self.ltoken_input = self._add_input(
            layout, "Из cookie hoyolab.com", initial_ltoken, password=True
        )

        self._add_label(layout, "ltuid_v2")
        self.ltuid_input = self._add_input(
            layout, "Из cookie hoyolab.com", initial_ltuid, password=True
        )

        hint = QLabel(
            "Без cookie будет видна только витрина профиля (6–8 персонажей).\n"
            "С cookie — все персонажи аккаунта (через simnet)."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(
            "color: #5A6A7A; font-size: 10px; font-style: italic; "
            "background: transparent;"
        )
        layout.addWidget(hint)

        self.remember_cb = QCheckBox("Запомнить меня")
        self.remember_cb.setChecked(True)
        self.remember_cb.setCursor(Qt.PointingHandCursor)
        self.remember_cb.setStyleSheet("""
            QCheckBox { color: #B8C4D8; font-size: 12px;
                        spacing: 8px; background: transparent; }
            QCheckBox::indicator {
                width: 14px; height: 14px; border-radius: 4px;
                border: 1px solid rgba(255, 255, 255, 0.35);
                background: rgba(255, 255, 255, 0.08);
            }
            QCheckBox::indicator:checked {
                background: #F4E8C1; border: 1px solid #F4E8C1;
            }
        """)
        layout.addWidget(self.remember_cb, alignment=Qt.AlignCenter)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet(
            "color: #FF9A9A; font-size: 11px; background: transparent;"
        )
        self.error_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.error_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.skip_btn = QPushButton("Только UID")
        self.skip_btn.setCursor(Qt.PointingHandCursor)
        self.skip_btn.setStyleSheet("""
            QPushButton {
                background: transparent; color: #8A9BA8;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 10px; padding: 10px 18px; font-size: 12px;
            }
            QPushButton:hover {
                color: #E2E8F0;
                border: 1px solid rgba(255, 255, 255, 0.35);
            }
        """)
        self.skip_btn.clicked.connect(self._on_skip)

        self.ok_btn = QPushButton("Продолжить")
        self.ok_btn.setCursor(Qt.PointingHandCursor)
        self.ok_btn.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.18);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.45);
                border-radius: 10px; padding: 10px 22px;
                font-size: 13px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(244, 232, 193, 0.30);
                border: 1px solid #F4E8C1;
            }
        """)
        self.ok_btn.clicked.connect(self._on_accept)

        btn_row.addWidget(self.skip_btn)
        btn_row.addWidget(self.ok_btn)
        layout.addLayout(btn_row)

        root.addWidget(content)

        self.container.setStyleSheet("""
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

        self._uid = ""
        self._ltoken = ""
        self._ltuid = ""
        self._remember = False
        QTimer.singleShot(50, self.uid_input.setFocus)

    def _add_label(self, layout, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        layout.addWidget(lbl)

    def _add_input(self, layout, placeholder, initial="", password=False):
        inp = QLineEdit(initial)
        inp.setPlaceholderText(placeholder)
        if password:
            inp.setEchoMode(QLineEdit.Password)
        inp.setStyleSheet("""
            QLineEdit {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 8px;
                padding: 8px 12px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 1px solid #F4E8C1;
                background: rgba(255, 255, 255, 0.12);
            }
        """)
        layout.addWidget(inp)
        return inp

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.title_bar.geometry().contains(e.position().toPoint()):
                self._drag_pos = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = e.globalPosition().toPoint()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None

    def _validate_uid(self):
        uid = self.uid_input.text().strip()
        if not uid:
            self.error_label.setText("Введите UID")
            return None
        if not uid.isdigit() or not (6 <= len(uid) <= 12):
            self.error_label.setText("UID должен быть от 6 до 12 цифр")
            return None
        return uid

    def _on_accept(self):
        uid = self._validate_uid()
        if uid is None:
            return
        self._uid = uid
        self._ltoken = self.ltoken_input.text().strip()
        self._ltuid = self.ltuid_input.text().strip()
        self._remember = self.remember_cb.isChecked()
        self.accept()

    def _on_skip(self):
        uid = self._validate_uid()
        if uid is None:
            return
        self._uid = uid
        self._ltoken = ""
        self._ltuid = ""
        self._remember = self.remember_cb.isChecked()
        self.accept()

    def get_uid(self) -> str:
        return self._uid

    def get_ltoken(self) -> str:
        return self._ltoken

    def get_ltuid(self) -> str:
        return self._ltuid

    def get_remember(self) -> bool:
        return self._remember


# ============================================================
# Фон
# ============================================================
class BackgroundLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setScaledContents(True)
        pix = QPixmap(resource_path("background.jpg"))
        if pix.isNull():
            self.setStyleSheet("background: #0A1118;")
        else:
            darkened = QPixmap(pix.size())
            darkened.fill(Qt.transparent)
            p = QPainter(darkened)
            p.drawPixmap(0, 0, pix)
            p.fillRect(darkened.rect(), QColor(0, 0, 0, 130))
            p.end()
            self.setPixmap(darkened)


# ============================================================
# Верхняя панель
# ============================================================
class TitleBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.setFixedHeight(40)
        self.setObjectName("TitleBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            QFrame#TitleBar {
                background: rgba(20, 30, 45, 0.62);
                border-bottom: 1px solid rgba(255, 255, 255, 0.10);
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(4)

        title = QLabel("HSR Material Tracker")
        title.setStyleSheet(
            "color: #E2E8F0; font-size: 13px; font-weight: bold; "
            "background: transparent; padding-left: 4px;"
        )
        layout.addWidget(title)
        layout.addStretch()

        btn_style = """
            QPushButton {
                background-color: transparent; color: #E2E8F0;
                border: none; font-size: 15px; font-weight: bold;
                border-radius: 6px; padding: 4px 12px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.18); color: #FFFFFF;
            }
        """
        close_style = """
            QPushButton {
                background-color: transparent; color: #E2E8F0;
                border: none; font-size: 15px; font-weight: bold;
                border-radius: 6px; padding: 4px 12px;
            }
            QPushButton:hover { background-color: #C75C5C; color: #FFFFFF; }
        """

        self.btn_min = QPushButton("—")
        self.btn_max = QPushButton("□")
        self.btn_close = QPushButton("✕")
        for b in (self.btn_min, self.btn_max):
            b.setStyleSheet(btn_style)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedSize(42, 30)
        self.btn_close.setStyleSheet(close_style)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFixedSize(42, 30)

        self.btn_min.clicked.connect(self.parent_window.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self.parent_window.close)

        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_max)
        layout.addWidget(self.btn_close)

        self._drag_active = False
        self._snap_zone = 20

    def _toggle_max(self):
        if self.parent_window.isMaximized():
            self.parent_window.showNormal()
            self.btn_max.setText("□")
        else:
            self.parent_window.showMaximized()
            self.btn_max.setText("❐")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.parent_window.drag_pos = e.globalPosition().toPoint()
            self._drag_active = True

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and self.parent_window.drag_pos:
            delta = e.globalPosition().toPoint() - self.parent_window.drag_pos
            new_pos = self.parent_window.pos() + delta
            self.parent_window.move(new_pos)
            self.parent_window.drag_pos = e.globalPosition().toPoint()

            if self.parent_window._snapped is not None:
                self.parent_window._snapped = None
                self.parent_window._prev_geometry = None
                self.btn_max.setText("□")

    def mouseReleaseEvent(self, e):
        self.parent_window.drag_pos = None

        if not self._drag_active:
            return
        self._drag_active = False

        cursor = e.globalPosition().toPoint()
        x = cursor.x()
        y = cursor.y()

        screen = QApplication.primaryScreen().availableGeometry()

        if x <= screen.left() + self._snap_zone:
            self.parent_window.snap_to_left_half()
            self.btn_max.setText("❐")
            return

        if x >= screen.right() - self._snap_zone:
            self.parent_window.snap_to_right_half()
            self.btn_max.setText("❐")
            return

        if y <= screen.top() + self._snap_zone:
            self.parent_window.snap_to_maximized()
            self.btn_max.setText("❐")
            return

# ============================================================
# SVG-иконки для сайдбара (в стиле HSR)
# ============================================================
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QByteArray, QSize


SIDEBAR_ICONS = {
    "materials": """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path d="M12 2 L4 9 L12 22 L20 9 Z"
                stroke="currentColor" stroke-width="1.6"
                fill="none" stroke-linejoin="round"/>
          <path d="M4 9 L20 9" stroke="currentColor"
                stroke-width="1" opacity="0.55"/>
          <path d="M12 2 L12 22" stroke="currentColor"
                stroke-width="1" opacity="0.35"/>
          <path d="M8 5.5 L12 9 L16 5.5" stroke="currentColor"
                stroke-width="1" opacity="0.55" fill="none"/>
        </svg>
    """,
    "plan": """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <rect x="4" y="3" width="16" height="18" rx="2"
                stroke="currentColor" stroke-width="1.6" fill="none"/>
          <path d="M8 9 L10 11 L14 7" stroke="currentColor"
                stroke-width="1.6" fill="none"
                stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M8 15 L10 17 L14 13" stroke="currentColor"
                stroke-width="1.6" fill="none"
                stroke-linecap="round" stroke-linejoin="round"
                opacity="0.55"/>
        </svg>
    """,
    "calendar": """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <rect x="3" y="5" width="18" height="16" rx="2"
                stroke="currentColor" stroke-width="1.6" fill="none"/>
          <path d="M3 10 L21 10" stroke="currentColor" stroke-width="1.4"/>
          <path d="M8 3 L8 7 M16 3 L16 7"
                stroke="currentColor" stroke-width="1.6"
                stroke-linecap="round"/>
          <circle cx="8" cy="14" r="1.1" fill="currentColor"/>
          <circle cx="12" cy="14" r="1.1" fill="currentColor" opacity="0.55"/>
          <circle cx="16" cy="14" r="1.1" fill="currentColor"/>
          <circle cx="8" cy="18" r="1.1" fill="currentColor" opacity="0.55"/>
          <circle cx="12" cy="18" r="1.1" fill="currentColor"/>
        </svg>
    """,
    "settings": """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <circle cx="12" cy="12" r="3.2"
                  stroke="currentColor" stroke-width="1.6" fill="none"/>
          <path d="M12 2.5 L12 5.5 M12 18.5 L12 21.5
                   M2.5 12 L5.5 12 M18.5 12 L21.5 12
                   M5 5 L7.1 7.1 M16.9 16.9 L19 19
                   M5 19 L7.1 16.9 M16.9 7.1 L19 5"
                stroke="currentColor" stroke-width="1.6"
                stroke-linecap="round"/>
        </svg>
    """,
}


def svg_icon_pixmap(svg: str, color: str, size: int = 28) -> QPixmap:
    """Рендерит SVG-строку с заданным цветом в QPixmap."""
    colored = svg.replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(colored.encode("utf-8")))
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p)
    p.end()
    return pix


# ============================================================
# Сайдбар
# ============================================================
class Sidebar(QWidget):
    pageRequested = Signal(int)

    # (ключ иконки, подсказка)
    ITEMS = [
        ("materials", "Материалы"),
        ("plan",      "План фарма"),
        ("calendar",  "Календарь"),
        ("settings",  "Настройки"),
    ]

    COLOR_ACTIVE   = "#F4E8C1"     # золотистый (активная страница)
    COLOR_INACTIVE = "#B8C4D8"     # холодный серо-белый
    COLOR_HOVER    = "#FFE9A8"     # светлое золото при наведении

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(80)
        self.setStyleSheet("""
            background: rgba(255, 255, 255, 0.25);
            border-right: 1px solid rgba(255, 255, 255, 0.35);
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 15, 0, 15)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignTop | Qt.AlignHCenter)

        self.buttons = []
        self._icons = {}      # index -> svg-строка
        self._active_index = 0

        for idx, (key, tip) in enumerate(self.ITEMS):
            svg = SIDEBAR_ICONS[key]
            self._icons[idx] = svg

            btn = QPushButton()
            btn.setFixedSize(60, 60)
            btn.setToolTip(tip)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(QSize(30, 30))
            btn._svg = svg
            btn._index = idx
            btn._hovered = False

            # Переопределяем enter/leave, чтобы менять цвет иконки
            btn.enterEvent = self._make_enter(btn)
            btn.leaveEvent = self._make_leave(btn)

            btn.clicked.connect(lambda _, i=idx: self.pageRequested.emit(i))
            layout.addWidget(btn, alignment=Qt.AlignHCenter)
            self.buttons.append(btn)

        layout.addStretch()
        self.set_active(0)

    # ------------------------------------------------------------
    def _make_enter(self, btn):
        def _enter(event):
            btn._hovered = True
            self._refresh_btn(btn)
            super(QPushButton, btn).enterEvent(event)
        return _enter

    def _make_leave(self, btn):
        def _leave(event):
            btn._hovered = False
            self._refresh_btn(btn)
            super(QPushButton, btn).leaveEvent(event)
        return _leave

    # ------------------------------------------------------------
    def _refresh_btn(self, btn):
        """Пересобирает иконку и фон кнопки по её состоянию."""
        idx = btn._index
        is_active = (idx == self._active_index)
        hovered = getattr(btn, "_hovered", False)

        if is_active:
            icon_color = self.COLOR_ACTIVE
        elif hovered:
            icon_color = self.COLOR_HOVER
        else:
            icon_color = self.COLOR_INACTIVE

        pix = svg_icon_pixmap(btn._svg, icon_color, size=30)
        from PySide6.QtGui import QIcon
        btn.setIcon(QIcon(pix))

        if is_active:
            bg     = "rgba(244, 232, 193, 0.55)"
            border = "rgba(244, 232, 193, 0.95)"
        elif hovered:
            bg     = "rgba(244, 232, 193, 0.28)"
            border = "rgba(244, 232, 193, 0.55)"
        else:
            bg     = "rgba(255, 255, 255, 0.10)"
            border = "rgba(255, 255, 255, 0.25)"

        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 14px;
                padding: 0;
            }}
        """)

    # ------------------------------------------------------------
    def set_active(self, index):
        self._active_index = index
        for btn in self.buttons:
            self._refresh_btn(btn)

# ============================================================
# Загрузчик иконок персонажей (с глобальным кэшем)
# ============================================================
ICON_BASE = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master"
SPLASH_BASE = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master/image/character_portrait"

TRAILBLAZER_ICON_MAP = {
    "trailblazer_Warrior":      "8001",
    "trailblazer_Preservation": "8002",
    "trailblazer_Harmony":      "8003",
    "trailblazer_Memory":       "8004",
    "trailblazer_Elation":      "8005",
    "trailblazer_Rogue":        "8006",
}


def char_icon_id(cid: str) -> str:
    if cid.startswith("trailblazer_"):
        return TRAILBLAZER_ICON_MAP.get(cid, "8001")
    if cid == "trailblazer":
        return "8001"
    return cid


class _CharIconLoader(QThread):
    """Скачивает одну иконку персонажа."""
    loaded = Signal(str, QPixmap)

    def __init__(self, cid: str, size: int = 44):
        super().__init__()
        self.cid = cid
        self.size = size

    def run(self):
        real_id = char_icon_id(self.cid)
        url = f"{ICON_BASE}/icon/avatar/{real_id}.png"
        try:
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                pix = QPixmap()
                pix.loadFromData(r.content)
                if not pix.isNull():
                    scaled = pix.scaled(
                        self.size, self.size,
                        Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                    self.loaded.emit(self.cid, scaled)
        except Exception as e:
            print(f"[CharIcon] {url}: {e}")


class CharacterIconManager(QObject):
    """Кэширует иконки — одна загрузка на уникального персонажа."""
    def __init__(self):
        super().__init__()
        self.cache = {}
        self.pending = {}
        self.threads = {}

    def get(self, cid: str, callback):
        if cid in self.cache:
            try:
                callback(self.cache[cid])
            except RuntimeError:
                pass
            return

        if cid in self.pending:
            self.pending[cid].append(callback)
            return

        self.pending[cid] = [callback]
        t = _CharIconLoader(cid, size=44)
        t.loaded.connect(self._on_loaded)
        self.threads[cid] = t
        t.start()

    def _on_loaded(self, cid: str, pixmap: QPixmap):
        self.cache[cid] = pixmap
        for cb in self.pending.get(cid, []):
            try:
                cb(pixmap)
            except RuntimeError:
                pass
        self.pending.pop(cid, None)
        self.threads.pop(cid, None)

    def shutdown(self):
        for key, thread in list(self.threads.items()):
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(1500)
            except RuntimeError:
                pass
        self.threads.clear()
        self.pending.clear()


CHAR_ICONS = CharacterIconManager()


# ============================================================
# Загрузчик иконок материалов
# ============================================================
class IconDownloader(QThread):
    """Асинхронно скачивает иконку материала."""
    loaded = Signal(QPixmap)

    def __init__(self, icon_path: str, size: int = 80):
        super().__init__()
        self.icon_path = icon_path
        self.size = size

    def run(self):
        if not self.icon_path:
            return
        try:
            url = f"{ICON_BASE}/{self.icon_path}"
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                pix = QPixmap()
                pix.loadFromData(r.content)
                if not pix.isNull():
                    scaled = pix.scaled(
                        self.size, self.size,
                        Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                    self.loaded.emit(scaled)
        except Exception as e:
            print(f"[Icon] Ошибка загрузки {self.icon_path}: {e}")


# ============================================================
# Колонка материала
# ============================================================
class MaterialColumn(QFrame):
    BASE_WIDTH        = 300
    BASE_ICON_MAT     = 80
    BASE_ICON_CHAR    = 44
    BASE_FONT_TITLE   = 16
    BASE_FONT_HEADER  = 14
    BASE_FONT_NAME    = 15
    BASE_FONT_PROMO   = 13
    BASE_FONT_NEED    = 16
    BASE_FONT_TOTAL   = 14
    BASE_FONT_VAL     = 15
    BASE_HEIGHT_TOTAL = 34

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("MaterialColumn")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.setAttribute(Qt.WA_StyledBackground, True)

        self._char_rows = []

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)

        # Иконка материала
        self.icon_wrap = QFrame()
        self.icon_wrap.setAttribute(Qt.WA_StyledBackground, True)
        self.icon_wrap.setStyleSheet("""
            background: qradialgradient(
                cx:0.5, cy:0.5, radius:0.7,
                fx:0.5, fy:0.5,
                stop:0 rgba(244, 232, 193, 0.20),
                stop:1 rgba(0, 0, 0, 0)
            );
            border-radius: 48px;
        """)
        iw = QVBoxLayout(self.icon_wrap)
        iw.setContentsMargins(0, 0, 0, 0)

        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setText("💠")
        self.icon_label.setStyleSheet(
            "background: transparent; font-size: 48px;"
        )
        self._icon_pixmap_original = None
        iw.addWidget(self.icon_label)
        layout.addWidget(self.icon_wrap)

        icon_path = data.get("icon", "")
        if icon_path:
            self._icon_thread = IconDownloader(icon_path, size=80)
            self._icon_thread.loaded.connect(self._set_icon)
            self._icon_thread.start()
        else:
            self._icon_thread = None

        # Название материала
        self.title_lbl = QLabel(data["name"])
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet(
            f"color: #F4E8C1; font-size: {self.BASE_FONT_TITLE}px; "
            f"font-weight: bold; background: transparent;"
        )
        layout.addWidget(self.title_lbl)

        # Заголовки таблицы
        header = QFrame()
        header.setAttribute(Qt.WA_StyledBackground, True)
        header.setStyleSheet(
            "background: rgba(255, 255, 255, 0.06); border-radius: 6px;"
        )
        h = QHBoxLayout(header)
        h.setContentsMargins(8, 5, 8, 5)

        self.header_l = QLabel("Персонаж")
        self.header_l.setStyleSheet(
            f"color: #F4E8C1; font-size: {self.BASE_FONT_HEADER}px; "
            f"font-weight: bold; background: transparent;"
        )
        h.addWidget(self.header_l, stretch=1)

        self.header_r = QLabel("Нужно")
        self.header_r.setStyleSheet(
            f"color: #F4E8C1; font-size: {self.BASE_FONT_HEADER}px; "
            f"font-weight: bold; background: transparent;"
        )
        self.header_r.setAlignment(Qt.AlignRight)
        h.addWidget(self.header_r)
        layout.addWidget(header)

        # Персонажи
        for c in data["characters"]:
            row = QHBoxLayout()
            row.setContentsMargins(4, 5, 4, 5)
            row.setSpacing(8)

            icon_lbl = QLabel()
            icon_lbl.setFixedSize(self.BASE_ICON_CHAR, self.BASE_ICON_CHAR)
            icon_lbl.setStyleSheet("background: transparent;")
            icon_lbl._original_pixmap = None
            row.addWidget(icon_lbl)

            def apply_icon(pixmap, lbl=icon_lbl):
                try:
                    lbl._original_pixmap = pixmap
                    lbl.setPixmap(pixmap)
                except RuntimeError:
                    pass
            CHAR_ICONS.get(c["id"], apply_icon)

            owned = c["owned"]
            promo = c.get("promotion")

            if owned:
                name_color = "#F4D98C" if c["rarity"] == 5 else "#C5A8F0"
            else:
                name_color = "#6A7A8A"

            owned_mark = "✓ " if owned else ""

            if owned and promo is not None and promo >= 6:
                promo_text = "MAX"
                promo_color = "#A8F0C5"
                need_color = "#5A6A7A"
                need_weight = "normal"
            elif owned and promo is not None:
                promo_text = f"{promo}/6"
                promo_color = "#8A9BA8"
                need_color = "#E2E8F0" if c.get("need", 0) > 0 else "#5A6A7A"
                need_weight = "bold" if c.get("need", 0) > 0 else "normal"
            else:
                promo_text = ""
                promo_color = "transparent"
                need_color = "#5A6A7A"
                need_weight = "normal"

            name_lbl = ElidedLabel(f"{owned_mark}{c['name']}")
            name_lbl.setStyleSheet(
                f"color: {name_color}; font-size: {self.BASE_FONT_NAME}px; "
                f"background: transparent;"
            )
            row.addWidget(name_lbl, stretch=1)

            if promo_text:
                promo_lbl = QLabel(promo_text)
                promo_lbl.setStyleSheet(
                    f"color: {promo_color}; font-size: {self.BASE_FONT_PROMO}px; "
                    f"font-weight: bold; background: transparent; "
                    f"padding: 0 6px;"
                )
                row.addWidget(promo_lbl)
            else:
                spacer = QLabel("")
                spacer.setFixedWidth(34)
                row.addWidget(spacer)
                promo_lbl = None

            cnt = QLabel(str(c.get("need", 0)))
            cnt.setStyleSheet(
                f"color: {need_color}; font-size: {self.BASE_FONT_NEED}px; "
                f"font-weight: {need_weight}; background: transparent;"
            )
            cnt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            cnt.setFixedWidth(46)
            row.addWidget(cnt)

            layout.addLayout(row)

            self._char_rows.append({
                "icon": icon_lbl,
                "name": name_lbl,
                "name_color": name_color,
                "promo": promo_lbl,
                "promo_color": promo_color,
                "need": cnt,
                "need_color": need_color,
                "need_weight": need_weight,
            })

        layout.addStretch(1)

        div = QFrame()
        div.setFixedHeight(1)
        div.setStyleSheet("background: rgba(255, 255, 255, 0.12);")
        layout.addWidget(div)

        # Итоги
        self.row_have = self._row("Имеется", data["have"])
        self.row_total = self._row("Всего", data["total_required"], "total")
        need_more = data["need_more"]
        style = "req_pos" if need_more > 0 else "req_ok"
        self.row_need = self._row("Требуется", need_more, style)

        layout.addWidget(self.row_have)
        layout.addWidget(self.row_total)
        layout.addWidget(self.row_need)

        self.apply_scale(1.0)

    def _set_icon(self, pixmap):
        self._icon_pixmap_original = pixmap
        self.icon_label.setText("")
        self.icon_label.setPixmap(pixmap)

    def _row(self, label, value, style="normal"):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(10, 4, 10, 4)

        if style == "total":
            row.setStyleSheet(
                "background: rgba(255, 255, 255, 0.10); border-radius: 6px;"
            )
            color = "#E2E8F0"
        elif style == "req_pos":
            row.setStyleSheet(
                "background: rgba(200, 130, 60, 0.55); border-radius: 6px;"
            )
            color = "#FFE0B0"
        elif style == "req_ok":
            row.setStyleSheet(
                "background: rgba(80, 180, 130, 0.45); border-radius: 6px;"
            )
            color = "#A8F0C5"
        else:
            row.setStyleSheet("background: transparent;")
            color = "#8A9BA8"

        lbl = QLabel(label)
        lbl.setStyleSheet(
            f"color: {color}; font-size: {self.BASE_FONT_TOTAL}px; "
            f"font-weight: bold; background: transparent;"
        )
        h.addWidget(lbl, stretch=1)

        val = QLabel(str(value))
        val.setStyleSheet(
            f"color: {color}; font-size: {self.BASE_FONT_VAL}px; "
            f"font-weight: bold; background: transparent;"
        )
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(val)

        row._lbl = lbl
        row._val = val
        row._color = color
        return row

    # ============================================================
    # МАСШТАБИРОВАНИЕ
    # ============================================================
    def apply_scale(self, scale: float):
        new_width = int(self.BASE_WIDTH * scale)
        self.setFixedWidth(new_width)

        icon_mat_size = int(self.BASE_ICON_MAT * scale)
        self.icon_wrap.setFixedHeight(int(icon_mat_size * 1.2))
        self.icon_wrap.setStyleSheet(f"""
            background: qradialgradient(
                cx:0.5, cy:0.5, radius:0.7,
                fx:0.5, fy:0.5,
                stop:0 rgba(244, 232, 193, 0.20),
                stop:1 rgba(0, 0, 0, 0)
            );
            border-radius: {icon_mat_size // 2}px;
        """)
        self.icon_label.setStyleSheet(
            f"background: transparent; font-size: {int(48 * scale)}px;"
        )
        if self._icon_pixmap_original is not None:
            scaled_pix = self._icon_pixmap_original.scaled(
                icon_mat_size, icon_mat_size,
                Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.icon_label.setPixmap(scaled_pix)

        self.title_lbl.setStyleSheet(
            f"color: #F4E8C1; font-size: {int(self.BASE_FONT_TITLE * scale)}px; "
            f"font-weight: bold; background: transparent;"
        )

        self.header_l.setStyleSheet(
            f"color: #F4E8C1; font-size: {int(self.BASE_FONT_HEADER * scale)}px; "
            f"font-weight: bold; background: transparent;"
        )
        self.header_r.setStyleSheet(
            f"color: #F4E8C1; font-size: {int(self.BASE_FONT_HEADER * scale)}px; "
            f"font-weight: bold; background: transparent;"
        )

        icon_char_size = int(self.BASE_ICON_CHAR * scale)
        for r in self._char_rows:
            r["icon"].setFixedSize(icon_char_size, icon_char_size)
            if r["icon"]._original_pixmap is not None:
                scaled = r["icon"]._original_pixmap.scaled(
                    icon_char_size, icon_char_size,
                    Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                r["icon"].setPixmap(scaled)

            r["name"].setStyleSheet(
                f"color: {r['name_color']}; "
                f"font-size: {int(self.BASE_FONT_NAME * scale)}px; "
                f"background: transparent;"
            )
            r["name"]._update_elided()

            if r["promo"] is not None:
                r["promo"].setStyleSheet(
                    f"color: {r['promo_color']}; "
                    f"font-size: {int(self.BASE_FONT_PROMO * scale)}px; "
                    f"font-weight: bold; background: transparent; "
                    f"padding: 0 6px;"
                )

            r["need"].setStyleSheet(
                f"color: {r['need_color']}; "
                f"font-size: {int(self.BASE_FONT_NEED * scale)}px; "
                f"font-weight: {r['need_weight']}; background: transparent;"
            )
            r["need"].setFixedWidth(int(46 * scale))

        for row in (self.row_have, self.row_total, self.row_need):
            row.setFixedHeight(int(self.BASE_HEIGHT_TOTAL * scale))
            row._lbl.setStyleSheet(
                f"color: {row._color}; "
                f"font-size: {int(self.BASE_FONT_TOTAL * scale)}px; "
                f"font-weight: bold; background: transparent;"
            )
            row._val.setStyleSheet(
                f"color: {row._color}; "
                f"font-size: {int(self.BASE_FONT_VAL * scale)}px; "
                f"font-weight: bold; background: transparent;"
            )


# ============================================================
# Страница «Материалы»
# ============================================================
class MaterialsPage(QWidget):
    notesReady = Signal(object)
    rosterReady = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Данные последней загрузки — для пересчёта при обновлении инвентаря
        self._last_materials = {}
        self._last_owned = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        self.header = QFrame()
        self.header.setObjectName("SummaryPanel")
        self.header.setAttribute(Qt.WA_StyledBackground, True)
        self.header.setFixedHeight(70)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 8)
        self.header.setGraphicsEffect(shadow)

        h = QHBoxLayout(self.header)
        h.setContentsMargins(24, 12, 24, 12)

        self.uid_label = QLabel("UID не указан")
        self.uid_label.setStyleSheet(
            "color: #F4E8C1; font-size: 18px; font-weight: bold; "
            "background: transparent;"
        )
        h.addWidget(self.uid_label)
        h.addStretch()

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(
            "color: #8A9BA8; font-size: 12px; background: transparent;"
        )
        h.addWidget(self.status_label)

        # Кнопка «Инвентарь» прямо здесь
        self.inv_btn = QPushButton("✎  Инвентарь")
        self.inv_btn.setCursor(Qt.PointingHandCursor)
        self.inv_btn.setFixedHeight(32)
        self.inv_btn.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.15);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.35);
                border-radius: 8px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: rgba(244, 232, 193, 0.30); }
        """)
        self.inv_btn.clicked.connect(self._open_inventory_dialog)
        h.addWidget(self.inv_btn)

        root.addWidget(self.header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll.setAttribute(Qt.WA_TranslucentBackground)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:horizontal {
                background: rgba(255, 255, 255, 0.04); height: 14px;
                margin: 4px 6px 2px 6px; border-radius: 7px;
                border: 1px solid rgba(255, 255, 255, 0.08);
            }
            QScrollBar::handle:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(244, 232, 193, 0.85),
                    stop:1 rgba(180, 160, 110, 0.75));
                border-radius: 7px; min-width: 60px; margin: 2px;
            }
            QScrollBar::handle:horizontal:hover {
                background: rgba(255, 245, 200, 1.0);
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                width: 0px; height: 0px; background: transparent;
            }
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
                background: transparent;
            }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.04); width: 12px;
                margin: 6px 2px 6px 2px; border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 0.08);
            }
            QScrollBar::handle:vertical {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(244, 232, 193, 0.85),
                    stop:1 rgba(180, 160, 110, 0.75));
                border-radius: 6px; min-height: 40px; margin: 2px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(255, 245, 200, 1.0);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px; width: 0px; background: transparent;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: transparent;
            }
        """)

        self.columns_container = QWidget()
        self.columns_container.setAttribute(Qt.WA_TranslucentBackground)
        self.columns_layout = QHBoxLayout(self.columns_container)
        self.columns_layout.setContentsMargins(4, 4, 4, 4)
        self.columns_layout.setSpacing(14)
        self.columns_layout.setAlignment(Qt.AlignTop)

        self.scroll.setWidget(self.columns_container)
        root.addWidget(self.scroll, stretch=1)

        self.load_thread = None

        self.columns = []
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(50)
        self._resize_timer.timeout.connect(self._apply_scale_all)

    # ------------------------------------------------------------
    def _current_scale(self) -> float:
        BASE_SCREEN_WIDTH = 1920
        win = self.window()
        w = win.width() if win else self.width()
        if w <= 0:
            return 1.0
        scale = w / BASE_SCREEN_WIDTH
        return max(0.75, min(1.6, scale))

    def _apply_scale_all(self):
        scale = self._current_scale()
        for col in self.columns:
            try:
                col.apply_scale(scale)
            except RuntimeError:
                pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_timer.start()

    def update_uid(self, uid: str):
        self.uid_label.setText(f"UID: {uid}" if uid else "UID не указан")

    # ------------------------------------------------------------
    def load_data(self, uid: str, ltoken: str = "", ltuid: str = ""):
        self.status_label.setText("Загрузка данных...")
        self._clear_columns()

        self.load_thread = LoadDataThread(uid, ltoken, ltuid)
        self.load_thread.loaded.connect(self._on_loaded)
        self.load_thread.start()

    def _clear_columns(self):
        self.columns.clear()
        while self.columns_layout.count():
            item = self.columns_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    # ------------------------------------------------------------
    def _on_loaded(self, materials: dict, needs: dict, owned: set):
        # Сохраняем состояние для возможного пересчёта
        self._last_materials = materials or {}
        self._last_owned = owned or set()

        self._render_columns(needs, owned)

        # Загружаем полный roster для страницы FarmPage
        try:
            from inventory_sync import InventorySync
            sync = InventorySync(self.load_thread.uid, self.load_thread.ltoken,
                                 self.load_thread.ltuid) if self.load_thread else None
            if sync:
                self.rosterReady.emit(sync.get_full_roster())
        except Exception as e:
            print(f"[MaterialsPage] roster emit: {e}")

        # Передаём инвентарь материалов в FarmPage
        def _load_inventory_for_farm():
            try:
                from inventory_sync import InventorySync
                d = get_saved_data()
                if d["uid"]:
                    sync = InventorySync(d["uid"], d["ltoken"], d["ltuid"])
                    self.farm_page.set_inventory(sync.load_inventory())
            except Exception as e:
                print(f"[MainWindow] inventory for farm: {e}")

        # Загружаем ноты (смола, weekly discounts) в фоне
        try:
            if self.load_thread:
                notes_thread = NotesThread(
                    self.load_thread.uid,
                    self.load_thread.ltoken,
                    self.load_thread.ltuid,
                )
                self.notesReady.emit(notes_thread)
        except Exception as e:
            print(f"[MaterialsPage] notes emit: {e}")

    # ------------------------------------------------------------
    def _render_columns(self, needs: dict, owned: set):
        """Рисует колонки материалов по готовому словарю needs."""
        self._clear_columns()

        if not needs:
            self.status_label.setText("Нет данных")
            msg = QLabel(
                "Не удалось загрузить данные.\n"
                "Проверьте UID, cookie и подключение к интернету."
            )
            msg.setStyleSheet(
                "color: #8A9BA8; font-size: 14px; background: transparent;"
            )
            msg.setAlignment(Qt.AlignCenter)
            self.columns_layout.addWidget(msg)
            return

        for mid, data in sorted(needs.items(), key=lambda x: x[1]["name"]):
            col = MaterialColumn(data)
            self.columns_layout.addWidget(col)
            self.columns.append(col)

        self.columns_layout.addStretch(1)

        self._apply_scale_all()

        # Включаем mouse tracking для новых виджетов
        win = self.window()
        if win and hasattr(win, "_enable_mouse_tracking_recursive"):
            win._enable_mouse_tracking_recursive(self)

        self.status_label.setText(
            f"Материалов: {len(needs)}  •  Персонажей: {len(owned)}"
        )

    # ------------------------------------------------------------
    def refresh_inventory(self, *_args):
        """Пересчитывает колонки с учётом обновлённого инвентаря."""
        if not self._last_materials:
            print("[MaterialsPage] refresh_inventory: нет исходных материалов")
            return
        try:
            from inventory_sync import InventorySync
            d = get_saved_data()
            if not d["uid"]:
                return
            sync = InventorySync(d["uid"], d["ltoken"], d["ltuid"])
            needs = sync.calculate_needs(self._last_materials)
            self._render_columns(needs, self._last_owned)
            print("[MaterialsPage] Инвентарь обновлён — колонки пересчитаны")
        except Exception as e:
            print(f"[MaterialsPage] refresh_inventory error: {e}")

    # ------------------------------------------------------------
    def _load_items_cache(self) -> dict:
        """Возвращает {id: item_info} из кэша StarRailRes."""
        path = os.path.join("data", "wiki_cache", "items.json")
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[MaterialsPage] load items.json error: {e}")
        try:
            from farm_data import FarmData
            return FarmData(lang="ru").items
        except Exception as e:
            print(f"[MaterialsPage] FarmData.items error: {e}")
            return {}

    def _open_inventory_dialog(self):
        items = self._load_items_cache()
        if not items:
            print("[MaterialsPage] Нет кэша items — нечего вводить")
            return

        # Оставляем только материалы возвышения/следов
        filtered = {}
        for mid, m in items.items():
            sid = str(mid)
            if sid == "2" or sid.startswith("110") or sid.startswith("111"):
                filtered[mid] = m

        if not filtered:
            return

        from inventory_sync import InventorySync
        d = get_saved_data()
        if not d["uid"]:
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

        # Пересчёт колонок
        self.refresh_inventory(values)

        # Синхронизируем FarmPage, если она есть
        win = self.window()
        if hasattr(win, "farm_page"):
            try:
                win.farm_page.set_inventory(values)
            except Exception as e:
                print(f"[MaterialsPage] sync farm_page error: {e}")


# ============================================================
# Страница «Настройки»
# ============================================================
class SettingsPage(QWidget):
    uidChanged = Signal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 25, 30, 30)
        root.setSpacing(15)

        panel = QFrame()
        panel.setObjectName("GlassPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(28, 24, 28, 24)
        pl.setSpacing(12)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 10)
        panel.setGraphicsEffect(shadow)

        title = QLabel("Настройки аккаунта")
        title.setStyleSheet(
            "color: #F4E8C1; font-size: 20px; font-weight: bold; "
            "background: transparent;"
        )
        pl.addWidget(title)

        div = QFrame()
        div.setFixedHeight(1)
        div.setStyleSheet("background: rgba(255, 255, 255, 0.12);")
        pl.addWidget(div)

        pl.addWidget(self._lbl("UID Honkai: Star Rail"))
        self.uid_input = self._inp("Например: 702012861")
        pl.addWidget(self.uid_input)

        pl.addWidget(self._lbl("ltoken_v2"))
        self.ltoken_input = self._inp("Из cookie hoyolab.com", password=True)
        pl.addWidget(self.ltoken_input)

        pl.addWidget(self._lbl("ltuid_v2"))
        self.ltuid_input = self._inp("Из cookie hoyolab.com", password=True)
        pl.addWidget(self.ltuid_input)

        hint = QLabel(
            "Cookie нужны для получения полного списка персонажей через simnet.\n"
            "Без них видна только витрина профиля (6–8 персонажей).\n"
            "Как получить: hoyolab.com → F12 → Application → Cookies."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(
            "color: #5A6A7A; font-size: 10px; font-style: italic; "
            "background: transparent;"
        )
        pl.addWidget(hint)

        self.save_btn = QPushButton("Сохранить")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.18);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.45);
                border-radius: 10px; padding: 10px;
                font-size: 14px; font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(244, 232, 193, 0.30);
                border: 1px solid #F4E8C1;
            }
        """)
        self.save_btn.clicked.connect(self._on_save)
        pl.addWidget(self.save_btn)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(
            "color: #A8F0C5; font-size: 12px; background: transparent;"
        )
        pl.addWidget(self.status_label)

        pl.addStretch()
        root.addWidget(panel)
        root.addStretch()

        data = load_settings()
        if data.get("uid"):
            self.uid_input.setText(data["uid"])
        if data.get("ltoken"):
            self.ltoken_input.setText(data["ltoken"])
        if data.get("ltuid"):
            self.ltuid_input.setText(data["ltuid"])

    @staticmethod
    def _lbl(text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        return lbl

    @staticmethod
    def _inp(placeholder, password=False):
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        if password:
            inp.setEchoMode(QLineEdit.Password)
        inp.setStyleSheet("""
            QLineEdit {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 10px;
                padding: 10px 16px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 1px solid #F4E8C1;
                background: rgba(255, 255, 255, 0.12);
            }
        """)
        return inp

    def _on_save(self):
        uid = self.uid_input.text().strip()
        ltoken = self.ltoken_input.text().strip()
        ltuid = self.ltuid_input.text().strip()

        if not uid or not uid.isdigit() or not (6 <= len(uid) <= 12):
            self.status_label.setText("Некорректный UID")
            self.status_label.setStyleSheet(
                "color: #FF9A9A; font-size: 12px;"
            )
            return

        data = load_settings()
        data["uid"] = uid
        data["remember_uid"] = True
        data["ltoken"] = ltoken
        data["ltuid"] = ltuid
        save_settings(data)

        self.status_label.setText("✓ Настройки сохранены")
        self.status_label.setStyleSheet("color: #A8F0C5; font-size: 12px;")
        self.uidChanged.emit(uid, ltoken, ltuid)


class PlaceholderPage(QWidget):
    def __init__(self, title, hint, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 25, 30, 30)

        panel = QFrame()
        panel.setObjectName("GlassPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(25, 25, 25, 25)

        sh = QGraphicsDropShadowEffect(self)
        sh.setBlurRadius(30)
        sh.setColor(QColor(0, 0, 0, 180))
        sh.setOffset(0, 10)
        panel.setGraphicsEffect(sh)

        t = QLabel(title)
        t.setStyleSheet(
            "color: #F4E8C1; font-size: 22px; font-weight: bold; "
            "background: transparent;"
        )
        pl.addWidget(t)

        h = QLabel(hint)
        h.setWordWrap(True)
        h.setStyleSheet(
            "color: #8A9BA8; font-size: 14px; background: transparent;"
        )
        pl.addWidget(h)
        pl.addStretch()
        layout.addWidget(panel)


# ============================================================
# Главное окно
# ============================================================
class MainWindow(QMainWindow):
    def __init__(self, uid: str = "", ltoken: str = "", ltuid: str = ""):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.setMinimumSize(800, 500)

        self.drag_pos = None
        self.uid = uid
        self.ltoken = ltoken
        self.ltuid = ltuid

        # --- Ресайз ---
        self._resize_margin = 8
        self._resizing = False
        self._resize_dir = None
        self._resize_start_pos = None
        self._resize_start_geom = None
        self.setMouseTracking(True)

        # --- Снап к краям ---
        self._snap_zone = 20
        self._snapped = None
        self._prev_geometry = None

        self.bg_label = BackgroundLabel(self)
        self.bg_label.setGeometry(0, 0, self.width(), self.height())
        self.bg_label.lower()

        container = QWidget()
        container.setAttribute(Qt.WA_TranslucentBackground)
        self.setCentralWidget(container)

        main = QVBoxLayout(container)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        self.title_bar = TitleBar(self)
        main.addWidget(self.title_bar)

        body = QWidget()
        body.setStyleSheet("background-color: transparent;")
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.sidebar = Sidebar(self)
        self.sidebar.pageRequested.connect(self.switch_page)
        body_layout.addWidget(self.sidebar)

        content = QWidget()
        content.setStyleSheet("background-color: transparent;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)

        self.stacked = QStackedWidget()
        self.stacked.setAttribute(Qt.WA_TranslucentBackground)
        self.stacked.setStyleSheet("background: transparent;")

        self.materials_page = MaterialsPage()
        self.materials_page.update_uid(uid)

        self.settings_page = SettingsPage()
        self.settings_page.uidChanged.connect(self._on_settings_changed)

        self.stacked.addWidget(self.materials_page)

        # --- FarmPage ---
        self.farm_data = FarmData(lang="ru")
        self.farm_page = FarmPage(self.farm_data)

        # roster → FarmPage и сразу загружаем инвентарь
        def _on_roster_ready(roster):
            self.farm_page.set_roster(roster)
            self._load_inventory_for_farm()

        self.materials_page.rosterReady.connect(_on_roster_ready)
        self.materials_page.notesReady.connect(self._start_notes_thread)

        # Связь: изменение инвентаря в FarmPage → пересчёт в MaterialsPage
        self.farm_page.inventoryChanged.connect(self.materials_page.refresh_inventory)

        self.stacked.addWidget(self.farm_page)

        self.calendar_page = CalendarPage()
        self.stacked.addWidget(self.calendar_page)
        self.stacked.addWidget(self.settings_page)

        self.stacked.currentChanged.connect(self.sidebar.set_active)

        content_layout.addWidget(self.stacked)
        body_layout.addWidget(content, stretch=1)
        main.addWidget(body)

        QApplication.instance().installEventFilter(self)
        self._enable_mouse_tracking_recursive(self)

        if uid:
            self.materials_page.load_data(uid, ltoken, ltuid)

    # ------------------------------------------------------------
    def _start_notes_thread(self, notes_thread):
        """Запускает поток загрузки нот и подключает его к CalendarPage."""
        notes_thread.loaded.connect(self.calendar_page.update_notes)
        notes_thread.boss_used.connect(self.calendar_page.on_weekly_boss_used)
        notes_thread.start()
        if not hasattr(self, "_notes_threads"):
            self._notes_threads = []
        self._notes_threads.append(notes_thread)

    def _load_inventory_for_farm(self):
        """Загружает инвентарь и передаёт его в FarmPage."""
        try:
            from inventory_sync import InventorySync
            d = get_saved_data()
            if d["uid"]:
                sync = InventorySync(d["uid"], d["ltoken"], d["ltuid"])
                self.farm_page.set_inventory(sync.load_inventory())
        except Exception as e:
            print(f"[MainWindow] inventory for farm: {e}")

    def switch_page(self, i):
        self.stacked.setCurrentIndex(i)

    def _on_settings_changed(self, uid, ltoken, ltuid):
        self.uid = uid
        self.ltoken = ltoken
        self.ltuid = ltuid
        self.materials_page.update_uid(uid)
        self.materials_page.load_data(uid, ltoken, ltuid)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.bg_label.setGeometry(0, 0, self.width(), self.height())

    # ============================================================
    # Курсор-индикация для ресайза
    # ============================================================
    def _enable_mouse_tracking_recursive(self, widget):
        try:
            widget.setMouseTracking(True)
        except Exception:
            pass
        for child in widget.findChildren(QWidget):
            try:
                child.setMouseTracking(True)
            except Exception:
                pass

    def eventFilter(self, obj, event):
        etype = event.type()

        # ------------------------------------------------------------
        # MouseMove — ресайз или индикация курсора
        # ------------------------------------------------------------
        if etype == QEvent.Type.MouseMove:
            global_pos = event.globalPosition().toPoint()
            local_pos = self.mapFromGlobal(global_pos)

            if self._resizing and self._resize_start_pos is not None:
                delta = global_pos - self._resize_start_pos
                x, y, w, h = self._resize_start_geom
                nx, ny, nw, nh = x, y, w, h

                if 'l' in self._resize_dir:
                    nw = w - delta.x()
                    nx = x + delta.x()
                if 'r' in self._resize_dir:
                    nw = w + delta.x()
                if 't' in self._resize_dir:
                    nh = h - delta.y()
                    ny = y + delta.y()
                if 'b' in self._resize_dir:
                    nh = h + delta.y()

                minw = self.minimumWidth()
                minh = self.minimumHeight()
                if nw < minw:
                    if 'l' in self._resize_dir:
                        nx = x + w - minw
                    nw = minw
                if nh < minh:
                    if 't' in self._resize_dir:
                        ny = y + h - minh
                    nh = minh

                self.setGeometry(nx, ny, nw, nh)
                return True

            if not self.rect().contains(local_pos):
                self.unsetCursor()
                return False

            d = self._get_resize_dir(local_pos)
            cursor = self._cursor_for_dir(d)
            self.setCursor(cursor)

            widget_under = QApplication.widgetAt(global_pos)
            if widget_under is not None and widget_under is not self:
                try:
                    widget_under.setCursor(cursor)
                except RuntimeError:
                    pass
            return False

        # ------------------------------------------------------------
        # MouseButtonPress — старт ресайза
        # ------------------------------------------------------------
        if etype == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.LeftButton:
                global_pos = event.globalPosition().toPoint()
                local_pos = self.mapFromGlobal(global_pos)

                if self.rect().contains(local_pos):
                    widget_under = QApplication.widgetAt(global_pos)
                    if isinstance(widget_under, QPushButton):
                        return False

                    d = self._get_resize_dir(local_pos)
                    if d:
                        self._resizing = True
                        self._resize_dir = d
                        self._resize_start_pos = global_pos
                        self._resize_start_geom = self.geometry().getRect()
                        return True

        # ------------------------------------------------------------
        # MouseButtonRelease — конец ресайза
        # ------------------------------------------------------------
        if etype == QEvent.Type.MouseButtonRelease:
            if self._resizing:
                self._resizing = False
                self._resize_dir = None
                self._resize_start_pos = None
                self._resize_start_geom = None
                self._prev_geometry = None
                self._snapped = None
                return True

        return False

    # ============================================================
    # РЕСАЙЗ ЗА КРАЯ
    # ============================================================
    def _get_resize_dir(self, pos):
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        m = self._resize_margin
        left = x < m
        right = x > w - m
        top = y < m
        bottom = y > h - m

        if left and top:     return 'tl'
        if right and top:    return 'tr'
        if left and bottom:  return 'bl'
        if right and bottom: return 'br'
        if left:   return 'l'
        if right:  return 'r'
        if top:    return 't'
        if bottom: return 'b'
        return None

    def _cursor_for_dir(self, d):
        return {
            'l': Qt.SizeHorCursor,
            'r': Qt.SizeHorCursor,
            't': Qt.SizeVerCursor,
            'b': Qt.SizeVerCursor,
            'tl': Qt.SizeFDiagCursor,
            'br': Qt.SizeFDiagCursor,
            'tr': Qt.SizeBDiagCursor,
            'bl': Qt.SizeBDiagCursor,
        }.get(d, Qt.ArrowCursor)

    # ============================================================
    # СНАП К КРАЯМ
    # ============================================================
    def snap_to_left_half(self):
        screen = QApplication.primaryScreen().availableGeometry()
        if self._prev_geometry is None:
            self._prev_geometry = self.geometry().getRect()
        self.setGeometry(
            screen.left(),
            screen.top(),
            screen.width() // 2,
            screen.height(),
        )
        self._snapped = 'left'

    def snap_to_right_half(self):
        screen = QApplication.primaryScreen().availableGeometry()
        if self._prev_geometry is None:
            self._prev_geometry = self.geometry().getRect()
        self.setGeometry(
            screen.left() + screen.width() // 2,
            screen.top(),
            screen.width() // 2,
            screen.height(),
        )
        self._snapped = 'right'

    def snap_to_maximized(self):
        screen = QApplication.primaryScreen().availableGeometry()
        if self._prev_geometry is None:
            self._prev_geometry = self.geometry().getRect()
        self.setGeometry(screen)
        self._snapped = 'top'

    def unsnap(self):
        if self._prev_geometry is not None:
            self.setGeometry(*self._prev_geometry)
        self._prev_geometry = None
        self._snapped = None
        self.title_bar.btn_max.setText("□")

    def closeEvent(self, event):
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass

        # Останавливаем все качающие потоки
        try:
            CHAR_ICONS.shutdown()
        except Exception as e:
            print(f"[Close] CHAR_ICONS shutdown: {e}")

        try:
            # Иконки материалов в MaterialColumn
            for col in getattr(self.materials_page, "columns", []):
                th = getattr(col, "_icon_thread", None)
                if th is not None and th.isRunning():
                    th.quit()
                    th.wait(2000)
        except Exception as e:
            print(f"[Close] material icon threads: {e}")

        # Потоки FarmPage
        try:
            if hasattr(self, "farm_page"):
                self.farm_page.shutdown_threads()
        except Exception as e:
            print(f"[Close] farm_page shutdown: {e}")

        # NotesThread'ы (если ещё живы)
        try:
            for th in getattr(self, "_notes_threads", []):
                if th.isRunning():
                    th.quit()
                    th.wait(1500)
        except Exception as e:
            print(f"[Close] notes threads: {e}")

        event.accept()


# ============================================================
# Запуск
# ============================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Иконка окна и панели задач
    from PySide6.QtGui import QIcon
    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    app.setStyleSheet("""
        QMainWindow { background-color: transparent; }
        QFrame#GlassPanel {
            background-color: rgba(20, 30, 45, 0.62);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 20px;
        }
        QFrame#SummaryPanel {
            background-color: rgba(20, 30, 45, 0.72);
            border: 1px solid rgba(244, 232, 193, 0.20);
            border-radius: 16px;
        }
        QFrame#MaterialColumn {
            background-color: rgba(20, 30, 45, 0.62);
            border: 1px solid rgba(255, 255, 255, 0.10);
            border-radius: 16px;
        }
        QLabel {
            color: #E2E8F0;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 14px;
        }
        QToolTip {
            background-color: rgba(20, 30, 45, 0.96);
            color: #F4E8C1;
            border: 1px solid rgba(244, 232, 193, 0.45);
            border-radius: 8px;
            padding: 6px 10px;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 12px;
            font-weight: bold;
        }
    """)

    saved = get_saved_data()

    if saved["uid"] and saved["remember"]:
        print(f"[Startup] UID: {saved['uid']}  "
              f"cookie: {'да' if saved['ltoken'] else 'нет'}")
        window = MainWindow(
            uid=saved["uid"],
            ltoken=saved["ltoken"],
            ltuid=saved["ltuid"],
        )
    else:
        dialog = UIDDialog(
            initial_uid=saved["uid"],
            initial_ltoken=saved["ltoken"],
            initial_ltuid=saved["ltuid"],
        )
        if dialog.exec() == QDialog.Accepted:
            uid = dialog.get_uid()
            ltoken = dialog.get_ltoken()
            ltuid = dialog.get_ltuid()
            if dialog.get_remember():
                d = load_settings()
                d["uid"] = uid
                d["remember_uid"] = True
                d["ltoken"] = ltoken
                d["ltuid"] = ltuid
                save_settings(d)
            window = MainWindow(uid=uid, ltoken=ltoken, ltuid=ltuid)
        else:
            window = MainWindow()

    window.showMaximized()

    sys.exit(app.exec())
# calendar_page.py
"""
Страница «Календарь»:
- сетка месяца с отметками боссов
- панель данных аккаунта (смола, Эхо войны, экспедиции)
- авто-детект использованных попыток Эхо войны
"""

import os
import json
from datetime import datetime

from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QDialog,
                               QLineEdit, QCompleter, QGraphicsDropShadowEffect,
                               QScrollArea)
from PySide6.QtGui import (QPainter, QColor, QFont, QPixmap, QPen, QBrush)
from PySide6.QtCore import (Qt, Signal, QThread, QDate, QRect, QRectF,
                            QStringListModel, QTimer)


# ============================================================
# Список боссов Эхо войны
# ============================================================
BOSS_WEEKLY = [
    "Кактус (Starcrusher Swarm King)",
    "Коколия",
    "Сварог",
    "Аргенти",
    "Госпожа (Phantylia)",
    "Воскресенье (Sunday)",
    "Великий Септимус",
    "Госпожа Тени (Dominicus)",
    "Хулай",
    "Тень Фэйсяо",
    "Ашвейл",
    "Королева-Паук",
]


def load_boss_list() -> list:
    """Возвращает отсортированный список боссов + материалы возвышения."""
    bosses = set(BOSS_WEEKLY)

    cache_path = os.path.join("data", "wiki_cache", "materials_data.json")
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                materials = json.load(f)
            for m in materials.values():
                name = m.get("name", "").strip()
                if name and len(name) > 3:
                    bosses.add(name)
        except Exception as e:
            print(f"[BossList] Ошибка чтения кэша: {e}")

    return sorted(bosses, key=lambda x: x.lower())


# ============================================================
# Диалог ввода босса — в стиле приложения
# ============================================================
class BossInputDialog(QDialog):
    def __init__(self, parent=None, title="Отметить босса"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedSize(460, 260)
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._drag_pos = None
        self._result_text = ""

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

        self.title_bar = QFrame()
        self.title_bar.setObjectName("UIDTitleBar")
        self.title_bar.setAttribute(Qt.WA_StyledBackground, True)
        self.title_bar.setFixedHeight(40)

        tb = QHBoxLayout(self.title_bar)
        tb.setContentsMargins(14, 0, 8, 0)
        tb.setSpacing(4)

        tb_title = QLabel(title)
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
                background-color: transparent; color: #E2E8F0;
                border: none; font-size: 14px; font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #C75C5C; color: #FFFFFF; }
            QPushButton:pressed { background-color: #A04040; }
        """)
        self.close_btn.clicked.connect(self.reject)
        tb.addWidget(self.close_btn)
        root.addWidget(self.title_bar)

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(10)

        hint = QLabel("Начните вводить название — появится подсказка")
        hint.setStyleSheet(
            "color: #8A9BA8; font-size: 11px; background: transparent;"
        )
        layout.addWidget(hint)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Например: Снежный рог")
        self.input.setStyleSheet("""
            QLineEdit {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 10px;
                padding: 10px 14px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 1px solid #F4E8C1;
                background: rgba(255, 255, 255, 0.12);
            }
        """)
        self.input.returnPressed.connect(self._on_accept)
        layout.addWidget(self.input)

        self._boss_list = load_boss_list()
        self._model = QStringListModel(self._boss_list)
        completer = QCompleter(self._model, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setMaxVisibleItems(10)

        popup = completer.popup()
        popup.setStyleSheet("""
            QListView {
                background: rgba(20, 30, 45, 0.98);
                border: 1px solid rgba(244, 232, 193, 0.30);
                border-radius: 8px;
                padding: 4px;
                color: #E2E8F0;
                font-size: 13px;
                outline: none;
            }
            QListView::item {
                padding: 6px 10px;
                border-radius: 5px;
                color: #E2E8F0;
            }
            QListView::item:hover {
                background: rgba(244, 232, 193, 0.20);
                color: #FFFFFF;
            }
            QListView::item:selected {
                background: rgba(244, 232, 193, 0.35);
                color: #FFFFFF;
            }
            QScrollBar:vertical {
                background: transparent; width: 6px;
            }
            QScrollBar::handle:vertical {
                background: rgba(244, 232, 193, 0.45);
                border-radius: 3px; min-height: 20px;
            }
        """)
        self.input.setCompleter(completer)

        count_lbl = QLabel(f"Доступно подсказок: {len(self._boss_list)}")
        count_lbl.setStyleSheet(
            "color: #5A6A7A; font-size: 10px; font-style: italic; "
            "background: transparent;"
        )
        layout.addWidget(count_lbl)

        layout.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Отмена")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("""
            QPushButton {
                background: transparent; color: #8A9BA8;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 10px; padding: 10px 20px; font-size: 12px;
            }
            QPushButton:hover {
                color: #E2E8F0;
                border: 1px solid rgba(255, 255, 255, 0.35);
            }
        """)
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("Добавить")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.setStyleSheet("""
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
        ok_btn.clicked.connect(self._on_accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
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

        QTimer.singleShot(80, self.input.setFocus)

    def _on_accept(self):
        text = self.input.text().strip()
        if not text:
            return
        self._result_text = text
        self.accept()

    def get_text(self) -> str:
        return self._result_text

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


# ============================================================
# Сетка календаря — с центрированием и подложками ячеек
# ============================================================
class CalendarGrid(QFrame):
    """Календарь-сетка с подсветкой сегодня, выходных и выбранного дня."""
    dateSelected = Signal(object)

    MARGIN = 18
    HEADER_H = 44
    MIN_CELL = 36
    MAX_CELL = 88

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CalendarGrid")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            QFrame#CalendarGrid {
                background: rgba(20, 30, 45, 0.42);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 18px;
            }
        """)
        self.setMinimumSize(420, 360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

        self.current_date = QDate.currentDate()
        self.selected_date = QDate.currentDate()
        self.hovered_date = QDate()
        self.marks = {}

    def set_marks(self, marks: dict):
        self.marks = marks or {}
        self.update()

    def set_date(self, date):
        self.current_date = date
        self.update()

    def previous_month(self):
        self.current_date = self.current_date.addMonths(-1)
        self.update()

    def next_month(self):
        self.current_date = self.current_date.addMonths(1)
        self.update()

    # ----------------------------------------------------------
    def _cell_geometry(self):
        rect = self.rect()
        m = self.MARGIN
        header_h = self.HEADER_H
        avail_w = max(0, rect.width() - 2 * m)
        avail_h = max(0, rect.height() - m - header_h - 12)

        cell_w = avail_w / 7
        cell_h = avail_h / 6
        cell = min(cell_w, cell_h)
        cell = max(self.MIN_CELL, min(self.MAX_CELL, cell))

        grid_w = cell * 7
        grid_h = cell * 6
        offset_x = (rect.width() - grid_w) / 2
        offset_y = m + header_h + 12 + max(0, (avail_h - grid_h) / 2)
        return offset_x, offset_y, cell, grid_w, grid_h

    def _date_at_pos(self, pos):
        ox, oy, cell, gw, gh = self._cell_geometry()
        if cell <= 0:
            return QDate()
        if not (ox <= pos.x() < ox + gw and oy <= pos.y() < oy + gh):
            return QDate()
        col = int((pos.x() - ox) // cell)
        row = int((pos.y() - oy) // cell)
        first = QDate(self.current_date.year(), self.current_date.month(), 1)
        start_offset = first.dayOfWeek() - 1
        day_num = row * 7 + col - start_offset + 1
        if 1 <= day_num <= first.daysInMonth():
            return QDate(self.current_date.year(), self.current_date.month(), day_num)
        return QDate()

    # ----------------------------------------------------------
    def paintEvent(self, event):
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        try:
            ox, oy, cell, gw, gh = self._cell_geometry()
            if cell < 20:
                return

            # Дни недели
            font = painter.font()
            font.setPointSize(10)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)

            days = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
            for i, name in enumerate(days):
                rect = QRectF(ox + i * cell, self.MARGIN,
                              cell, self.HEADER_H - 12)
                if i in (5, 6):
                    painter.setPen(QColor("#B8A0D8"))
                else:
                    painter.setPen(QColor("#7A8898"))
                painter.drawText(rect, Qt.AlignCenter, name)

            # Сетка дней
            first = QDate(self.current_date.year(),
                          self.current_date.month(), 1)
            start_offset = first.dayOfWeek() - 1
            days_in_month = first.daysInMonth()
            today = QDate.currentDate()

            font.setPointSize(14)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)

            pad = 3
            radius = 10

            for day in range(1, days_in_month + 1):
                row = (start_offset + day - 1) // 7
                col = (start_offset + day - 1) % 7

                cell_rect = QRectF(
                    ox + col * cell + pad,
                    oy + row * cell + pad,
                    cell - 2 * pad,
                    cell - 2 * pad,
                )

                date = QDate(self.current_date.year(),
                             self.current_date.month(), day)
                is_today = (date == today)
                is_selected = (date == self.selected_date)
                is_weekend = date.dayOfWeek() in (6, 7)
                is_hovered = (date == self.hovered_date)

                # --- Подложка ---
                if is_selected:
                    painter.setBrush(QBrush(QColor("#F4E8C1")))
                    painter.setPen(Qt.NoPen)
                    painter.drawRoundedRect(cell_rect, radius, radius)
                elif is_hovered:
                    painter.setBrush(QBrush(QColor(255, 255, 255, 32)))
                    painter.setPen(Qt.NoPen)
                    painter.drawRoundedRect(cell_rect, radius, radius)
                elif is_today:
                    painter.setBrush(QBrush(QColor(244, 232, 193, 22)))
                    painter.setPen(QPen(QColor(244, 232, 193, 200), 1.4))
                    painter.drawRoundedRect(cell_rect, radius, radius)
                elif is_weekend:
                    painter.setBrush(QBrush(QColor(184, 160, 216, 18)))
                    painter.setPen(Qt.NoPen)
                    painter.drawRoundedRect(cell_rect, radius, radius)
                else:
                    painter.setBrush(QBrush(QColor(255, 255, 255, 10)))
                    painter.setPen(Qt.NoPen)
                    painter.drawRoundedRect(cell_rect, radius, radius)

                # --- Число ---
                text_rect = cell_rect.adjusted(0, 2, 0, -6)
                if is_selected:
                    painter.setPen(QColor("#1A2942"))
                elif is_today:
                    painter.setPen(QColor("#F4E8C1"))
                elif is_weekend:
                    painter.setPen(QColor("#C7B2E0"))
                elif is_hovered:
                    painter.setPen(QColor("#FFFFFF"))
                else:
                    painter.setPen(QColor("#D8DEE8"))

                painter.drawText(text_rect, Qt.AlignCenter, str(day))

                # --- Маркеры боссов ---
                date_key = date.toString("yyyy-MM-dd")
                marks = self.marks.get(date_key, [])
                if marks:
                    dot = 4
                    spacing = 3
                    n = min(len(marks), 4)
                    total_w = n * dot + (n - 1) * spacing
                    start_x = cell_rect.center().x() - total_w / 2
                    dot_y = cell_rect.bottom() - 8

                    painter.setPen(Qt.NoPen)
                    for i in range(n):
                        if is_selected:
                            painter.setBrush(QBrush(QColor("#1A2942")))
                        else:
                            painter.setBrush(QBrush(QColor("#F4E8C1")))
                        painter.drawEllipse(QRectF(
                            start_x + i * (dot + spacing),
                            dot_y, dot, dot
                        ))
        finally:
            painter.end()

    # ----------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            date = self._date_at_pos(event.position().toPoint())
            if date.isValid():
                self.selected_date = date
                self.update()
                self.dateSelected.emit(date)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        date = self._date_at_pos(event.position().toPoint())
        if date != self.hovered_date:
            self.hovered_date = date
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hovered_date = QDate()
        self.update()
        super().leaveEvent(event)


# ============================================================
# Страница «Календарь»
# ============================================================
class CalendarPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._notes = {}
        self._marks = self._load_marks()

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # ============ ЛЕВАЯ: календарь ============
        left = QVBoxLayout()
        left.setSpacing(10)

        header = QFrame()
        header.setObjectName("SummaryPanel")
        header.setAttribute(Qt.WA_StyledBackground, True)
        header.setFixedHeight(56)

        h = QHBoxLayout(header)
        h.setContentsMargins(10, 6, 10, 6)
        h.setSpacing(6)

        nav_style = """
            QPushButton {
                background: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.22);
                border-radius: 10px;
                color: #E2E8F0;
                font-size: 20px;
                font-weight: bold;
                padding: 2px 18px;
            }
            QPushButton:hover {
                background: rgba(244, 232, 193, 0.28);
                border: 1px solid rgba(244, 232, 193, 0.65);
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background: rgba(244, 232, 193, 0.45);
            }
        """

        self.prev_btn = QPushButton("‹")
        self.prev_btn.setStyleSheet(nav_style)
        self.prev_btn.setCursor(Qt.PointingHandCursor)
        self.prev_btn.setFixedWidth(52)
        self.prev_btn.clicked.connect(self._prev_month)
        h.addWidget(self.prev_btn)

        self.month_label = QLabel()
        self.month_label.setAlignment(Qt.AlignCenter)
        self.month_label.setStyleSheet(
            "color: #F4E8C1; font-size: 20px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        h.addWidget(self.month_label, stretch=1)

        self.next_btn = QPushButton("›")
        self.next_btn.setStyleSheet(nav_style)
        self.next_btn.setCursor(Qt.PointingHandCursor)
        self.next_btn.setFixedWidth(52)
        self.next_btn.clicked.connect(self._next_month)
        h.addWidget(self.next_btn)

        left.addWidget(header)

        self.calendar = CalendarGrid()
        self.calendar.dateSelected.connect(self._on_date_selected)
        left.addWidget(self.calendar, stretch=1)

        root.addLayout(left, stretch=5)

        # ============ ПРАВАЯ: панель данных ============
        right = QVBoxLayout()
        right.setSpacing(10)

        self.stamina_panel = self._make_stat_panel(
            title="СМОЛА", value="— / 300",
            subtitle="Загрузка…", accent="#F4E8C1"
        )
        right.addWidget(self.stamina_panel)

        self.weekly_panel = self._make_stat_panel(
            title="ЭХО ВОЙНЫ", value="— / —",
            subtitle="Осталось наград с боссов", accent="#A8F0C5"
        )
        right.addWidget(self.weekly_panel)

        self.expedition_panel = self._make_stat_panel(
            title="ЭКСПЕДИЦИИ", value="— / —",
            subtitle="Принято / доступно", accent="#9CC4FF"
        )
        right.addWidget(self.expedition_panel)

        # Панель отметок дня
        self.marks_panel = self._make_marks_panel()
        right.addWidget(self.marks_panel, stretch=1)

        root.addLayout(right, stretch=3)

        self._selected_date = self.calendar.selected_date
        self._update_month_label()
        self.calendar.set_marks(self._marks)
        self._update_marks_panel(self._selected_date)

    # ============================================================
    def _make_stat_panel(self, title, value, subtitle, accent):
        panel = QFrame()
        panel.setObjectName("SummaryPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setFixedHeight(84)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(2)

        t = QLabel(title)
        t.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        layout.addWidget(t)

        v = QLabel(value)
        v.setStyleSheet(
            f"color: {accent}; font-size: 24px; font-weight: bold; "
            f"background: transparent;"
        )
        layout.addWidget(v)

        s = QLabel(subtitle)
        s.setStyleSheet(
            "color: #5A6A7A; font-size: 11px; background: transparent;"
        )
        layout.addWidget(s)

        panel._value_lbl = v
        panel._subtitle_lbl = s
        return panel

    # ============================================================
    def _make_marks_panel(self):
        panel = QFrame()
        panel.setObjectName("GlassPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        mp = QVBoxLayout(panel)
        mp.setContentsMargins(16, 14, 16, 14)
        mp.setSpacing(8)

        self.marks_title = QLabel("ОТМЕТКИ ДНЯ")
        self.marks_title.setStyleSheet(
            "color: #8A9BA8; font-size: 10px; font-weight: bold; "
            "letter-spacing: 1px; background: transparent;"
        )
        mp.addWidget(self.marks_title)

        self.marks_date = QLabel("—")
        self.marks_date.setStyleSheet(
            "color: #F4E8C1; font-size: 17px; font-weight: bold; "
            "background: transparent;"
        )
        mp.addWidget(self.marks_date)

        # Скролл со списком карточек
        self.marks_scroll = QScrollArea()
        self.marks_scroll.setWidgetResizable(True)
        self.marks_scroll.setFrameShape(QFrame.NoFrame)
        self.marks_scroll.setAttribute(Qt.WA_TranslucentBackground)
        self.marks_scroll.viewport().setAutoFillBackground(False)
        self.marks_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.04);
                width: 6px; margin: 2px 0 2px 0;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: rgba(244, 232, 193, 0.5);
                border-radius: 3px; min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(244, 232, 193, 0.9);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: transparent;
            }
        """)

        self.marks_container = QWidget()
        self.marks_container.setAttribute(Qt.WA_TranslucentBackground)
        self.marks_container_layout = QVBoxLayout(self.marks_container)
        self.marks_container_layout.setContentsMargins(0, 0, 0, 0)
        self.marks_container_layout.setSpacing(6)
        self.marks_container_layout.setAlignment(Qt.AlignTop)
        self.marks_scroll.setWidget(self.marks_container)
        mp.addWidget(self.marks_scroll, stretch=1)

        # Кнопки
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self.mark_btn = QPushButton("＋  Отметить")
        self.mark_btn.setCursor(Qt.PointingHandCursor)
        self.mark_btn.setFixedHeight(34)
        self.mark_btn.setStyleSheet("""
            QPushButton {
                background: rgba(244, 232, 193, 0.18);
                color: #F4E8C1;
                border: 1px solid rgba(244, 232, 193, 0.42);
                border-radius: 8px;
                padding: 4px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(244, 232, 193, 0.32);
                border: 1px solid rgba(244, 232, 193, 0.75);
            }
        """)
        self.mark_btn.clicked.connect(self._add_mark)
        btn_row.addWidget(self.mark_btn, stretch=1)

        self.clear_btn = QPushButton("✕")
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setFixedSize(34, 34)
        self.clear_btn.setToolTip("Очистить отметки этого дня")
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #8A9BA8;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 8px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #FF9A9A;
                border: 1px solid rgba(255, 154, 154, 0.55);
                background: rgba(255, 154, 154, 0.10);
            }
        """)
        self.clear_btn.clicked.connect(self._clear_marks)
        btn_row.addWidget(self.clear_btn)

        mp.addLayout(btn_row)
        return panel

    # ============================================================
    def _update_month_label(self):
        months = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
        d = self.calendar.current_date
        self.month_label.setText(f"{months[d.month() - 1]} {d.year()}")

    def _prev_month(self):
        self.calendar.previous_month()
        self._update_month_label()

    def _next_month(self):
        self.calendar.next_month()
        self._update_month_label()

    def _on_date_selected(self, date):
        self._selected_date = date
        self._update_marks_panel(date)

    # ============================================================
    def _update_marks_panel(self, date):
        self.marks_date.setText(date.toString("dd.MM.yyyy"))
        key = date.toString("yyyy-MM-dd")
        marks = self._marks.get(key, [])

        # Очистить контейнер
        while self.marks_container_layout.count():
            item = self.marks_container_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if not marks:
            empty = QLabel("На этот день\nнет отметок")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(
                "color: #5A6A7A; font-size: 12px; font-style: italic; "
                "background: transparent; padding: 24px 4px;"
            )
            self.marks_container_layout.addWidget(empty)
            return

        for m in marks:
            card = QFrame()
            card.setAttribute(Qt.WA_StyledBackground, True)
            card.setStyleSheet("""
                QFrame {
                    background: rgba(244, 232, 193, 0.08);
                    border: 1px solid rgba(244, 232, 193, 0.22);
                    border-radius: 8px;
                }
            """)
            ch = QHBoxLayout(card)
            ch.setContentsMargins(10, 8, 10, 8)
            ch.setSpacing(8)

            dot = QLabel("◆")
            dot.setStyleSheet(
                "color: #F4E8C1; font-size: 10px; background: transparent;"
            )
            ch.addWidget(dot)

            name = QLabel(m)
            name.setWordWrap(True)
            name.setStyleSheet(
                "color: #F4E8C1; font-size: 13px; background: transparent;"
            )
            ch.addWidget(name, stretch=1)

            self.marks_container_layout.addWidget(card)

    # ============================================================
    def _add_mark(self):
        dlg = BossInputDialog(self, title="Отметить босса")
        if dlg.exec() != QDialog.Accepted:
            return
        text = dlg.get_text()
        if not text:
            return
        key = self._selected_date.toString("yyyy-MM-dd")
        self._marks.setdefault(key, []).append(text)
        self._save_marks()
        self.calendar.set_marks(self._marks)
        self._update_marks_panel(self._selected_date)

    def _clear_marks(self):
        key = self._selected_date.toString("yyyy-MM-dd")
        if key in self._marks:
            del self._marks[key]
            self._save_marks()
            self.calendar.set_marks(self._marks)
            self._update_marks_panel(self._selected_date)

    # ============================================================
    # АВТО-ДЕТЕКТ использованных попыток Эхо войны
    # ============================================================
    def on_weekly_boss_used(self, delta: int):
        if delta <= 0:
            return

        today = QDate.currentDate()
        key = today.toString("yyyy-MM-dd")

        marks = self._marks.setdefault(key, [])

        existing_idx = None
        for i, m in enumerate(marks):
            if m.startswith("Эхо войны ×"):
                existing_idx = i
                break

        if existing_idx is not None:
            old = marks[existing_idx]
            try:
                old_n = int(old.split("×")[1])
            except Exception:
                old_n = 0
            marks[existing_idx] = f"Эхо войны ×{old_n + delta}"
        else:
            marks.append(f"Эхо войны ×{delta}")

        self._save_marks()
        self.calendar.set_marks(self._marks)

        if self._selected_date == today:
            self._update_marks_panel(today)

        print(f"[Calendar] Авто-метка: Эхо войны ×{delta} на {key}")

    # ============================================================
    def _marks_path(self):
        return os.path.join("data", "calendar_marks.json")

    def _load_marks(self) -> dict:
        path = self._marks_path()
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_marks(self):
        path = self._marks_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._marks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[Calendar] save_marks error: {e}")

    # ============================================================
    # Обновление данных с аккаунта
    # ============================================================
    def update_notes(self, notes: dict):
        self._notes = notes or {}

        if not notes:
            self.stamina_panel._value_lbl.setText("— / 300")
            self.stamina_panel._subtitle_lbl.setText("Нет данных")
            self.weekly_panel._value_lbl.setText("— / —")
            self.expedition_panel._value_lbl.setText("— / —")
            return

        cur = notes.get("current_stamina", 0)
        mx = notes.get("max_stamina", 300)
        rec = notes.get("stamina_recover_time", "")

        self.stamina_panel._value_lbl.setText(f"{cur} / {mx}")
        if cur >= mx:
            self.stamina_panel._subtitle_lbl.setText("Полная")
        elif rec:
            self.stamina_panel._subtitle_lbl.setText(f"До полной: {rec}")
        else:
            self.stamina_panel._subtitle_lbl.setText(
                f"Резерв: {notes.get('current_reserve_stamina', 0)}"
            )

        rw = notes.get("remaining_weekly_discounts", 0)
        mw = notes.get("max_weekly_discounts", 3)
        self.weekly_panel._value_lbl.setText(f"{rw} / {mw}")
        if rw == 0:
            self.weekly_panel._subtitle_lbl.setText("Все награды получены")
        elif rw == mw:
            self.weekly_panel._subtitle_lbl.setText("Все награды доступны")
        else:
            self.weekly_panel._subtitle_lbl.setText(
                f"Осталось получить: {rw}"
            )

        ae = notes.get("accepted_epedition_num", 0)
        te = notes.get("total_expedition_num", 0)
        self.expedition_panel._value_lbl.setText(f"{ae} / {te}")


# ============================================================
# Загрузка нот в фоне + авто-детект Эхо войны
# ============================================================
class NotesThread(QThread):
    loaded = Signal(dict)
    boss_used = Signal(int)

    def __init__(self, uid, ltoken, ltuid):
        super().__init__()
        self.uid = uid
        self.ltoken = ltoken
        self.ltuid = ltuid

    def run(self):
        print("[NotesThread] Запуск загрузки нот...")
        try:
            from inventory_sync import InventorySync
            sync = InventorySync(self.uid, self.ltoken, self.ltuid)

            try:
                state = sync.check_weekly_boss_use()
                delta = state.get("delta", 0)
                if delta > 0:
                    print(f"[NotesThread] Обнаружено использованных "
                          f"Эхо войны: {delta}")
                    self.boss_used.emit(delta)
            except Exception as e:
                print(f"[NotesThread] check_weekly_boss_use error: {e}")

            notes = sync.get_notes()
            if not notes:
                print("[NotesThread] ⚠ get_notes вернул пустой словарь")
            else:
                print(f"[NotesThread] ✓ Ноты: "
                      f"stamina={notes.get('current_stamina')}/"
                      f"{notes.get('max_stamina')}, "
                      f"weekly={notes.get('remaining_weekly_discounts')}/"
                      f"{notes.get('max_weekly_discounts')}")
            self.loaded.emit(notes)
        except Exception as e:
            import traceback
            print(f"[NotesThread] ❌ Ошибка: {e}")
            traceback.print_exc()
            self.loaded.emit({})
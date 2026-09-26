# build.py
"""
Сборка HSR Material Tracker в один .exe (PyInstaller).
Запуск: python build.py
"""
import os
import sys
import PyInstaller.__main__

APP_NAME = "HSRMaterialTracker"
SEP = ";" if os.name == "nt" else ":"

# -------------------- Что упаковать внутрь exe --------------------
DATA_DIRS = [
    ("background.jpg", "."),    # фон
    ("data", "data"),           # кэш материалов, реликвий и т.д.
    ("icon.ico", "."), 
]

# -------------------- Скрытые импорты --------------------
HIDDEN = [
    "simnet",
    "farm_data",
    "farm_page",
    "calendar_page",
    "inventory_sync",
    "data_updater",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtSvg",
]

# -------------------- Команда PyInstaller --------------------
args = [
    "main.py",
    f"--name={APP_NAME}",
    "--onefile",
    "--windowed",
    "--icon=icon.ico",
    "--noconfirm",
    "--clean",
    "--icon=icon.ico",
    "--distpath=dist",
    "--workpath=build_tmp",
    "--specpath=.",
    # Некоторые зависимости тянут лишний вес — отсекаем
    "--exclude-module=matplotlib",
    "--exclude-module=numpy",
    "--exclude-module=pandas",
    "--exclude-module=tkinter",
    "--exclude-module=PySide6.QtWebEngineCore",
    "--exclude-module=PySide6.QtWebEngineWidgets",
    "--exclude-module=PySide6.QtQuick",
    "--exclude-module=PySide6.QtQml",
    "--exclude-module=PySide6.Qt3DCore",
    "--exclude-module=PySide6.QtCharts",
    "--exclude-module=PySide6.QtDataVisualization",
    "--exclude-module=PySide6.QtMultimedia",
    "--exclude-module=PySide6.QtNetworkAuth",
    "--exclude-module=PySide6.QtPdf",
    "--exclude-module=PySide6.QtSql",
    "--exclude-module=PySide6.QtTest",
    "--exclude-module=PySide6.QtWebSockets",
]

# -------------------- Добавляем data-файлы --------------------
for src, dst in DATA_DIRS:
    if os.path.exists(src):
        args.append(f"--add-data={src}{SEP}{dst}")
    else:
        print(f"[build] ⚠ Пропущен ресурс: {src} (нет файла/папки)")

# -------------------- Скрытые импорты --------------------
for mod in HIDDEN:
    args.append(f"--hidden-import={mod}")

# -------------------- Пакеты целиком --------------------
args += [
    "--collect-all=simnet",
    "--collect-submodules=simnet",
]

print("[build] Команда PyInstaller:")
print("  pyinstaller", " ".join(args))
print()

PyInstaller.__main__.run(args)
print(f"\n[build] ✓ Готово → dist/{APP_NAME}.exe")
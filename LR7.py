#Лабораторная работа № 7
import os
import struct

# ----------------------------------------------------------------------
# Константы и вспомогательные функции
# ----------------------------------------------------------------------
KB = 1024
MB = 1024 * 1024
GB = 1024 * 1024 * 1024


def fmt_int(n):
    """Форматирование целого числа с пробелами между разрядами."""
    return f"{n:,}".replace(",", " ")


def print_header(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


# ----------------------------------------------------------------------
# Создание BMP-файла без сторонних библиотек
# ----------------------------------------------------------------------
def create_bmp(filename, width, height, bpp, pixel_func, palette=None):
    """
    Создаёт BMP-файл.

    pixel_func(x, y) -> цвет:
        для bpp=1  — 0 или 1;
        для bpp=8  — 0..255;
        для bpp=24 — кортеж (r, g, b).

    Возвращает размер файла в байтах.
    """
    if bpp == 1:
        row_bytes = (width + 7) // 8
    elif bpp == 8:
        row_bytes = width
    elif bpp == 24:
        row_bytes = width * 3
    else:
        raise ValueError("bpp должен быть 1, 8 или 24")

    padding = (4 - row_bytes % 4) % 4
    stride = row_bytes + padding
    image_size = stride * height

    # Палитра
    if palette is None:
        if bpp == 1:
            palette = [(0, 0, 0, 0), (255, 255, 255, 0)]
        elif bpp == 8:
            palette = [(i, i, i, 0) for i in range(256)]
        else:
            palette = []

    palette_size = len(palette) * 4
    offset = 14 + 40 + palette_size
    file_size = offset + image_size

    # BITMAPFILEHEADER (14 байт)
    header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, offset)

    # BITMAPINFOHEADER (40 байт)
    info = struct.pack(
        "<IiiHHIIiiII",
        40,                       # biSize
        width,                    # biWidth
        height,                   # biHeight
        1,                        # biPlanes
        bpp,                      # biBitCount
        0,                        # biCompression
        image_size,               # biSizeImage
        2835,                     # biXPelsPerMeter
        2835,                     # biYPelsPerMeter
        len(palette) if bpp <= 8 else 0,  # biClrUsed
        0                         # biClrImportant
    )

    data = bytearray()
    # Строки BMP хранятся снизу вверх
    for y in range(height - 1, -1, -1):
        row = bytearray()
        if bpp == 1:
            byte_val = 0
            bit_count = 0
            for x in range(width):
                color = pixel_func(x, y)
                byte_val = (byte_val << 1) | (color & 1)
                bit_count += 1
                if bit_count == 8:
                    row.append(byte_val)
                    byte_val = 0
                    bit_count = 0
            if bit_count > 0:
                byte_val <<= (8 - bit_count)
                row.append(byte_val)
        elif bpp == 8:
            for x in range(width):
                row.append(pixel_func(x, y) & 0xFF)
        else:  # bpp == 24
            for x in range(width):
                r, g, b = pixel_func(x, y)
                row.append(b)
                row.append(g)
                row.append(r)
        row.extend(b"\x00" * padding)
        data.extend(row)

    with open(filename, "wb") as f:
        f.write(header)
        f.write(info)
        for entry in palette:
            f.write(struct.pack("<4B", *entry))
        f.write(data)

    return file_size


# ----------------------------------------------------------------------
# Задание 1. Кодирование символов
# ----------------------------------------------------------------------
def task1():
    print_header("Задание 1. Кодирование символов")
    lat = "Evdokimova"
    rus = "Евдокимова"

    print(f"Фамилия латиницей: {lat} ({len(lat)} символов)")
    print(f"Фамилия кириллицей: {rus} ({len(rus)} символов)")
    print()

    print("Кириллическая запись:")
    print(f"{'Символ':<8}{'Unicode':<12}{'Windows-1251':<16}{'UTF-8':<12}")
    print("-" * 48)
    for ch in rus:
        u = f"U+{ord(ch):04X}"
        try:
            w = " ".join(f"{b:02X}" for b in ch.encode("cp1251"))
        except UnicodeEncodeError:
            w = "—"
        u8 = " ".join(f"{b:02X}" for b in ch.encode("utf-8"))
        print(f"{ch:<8}{u:<12}{w:<16}{u8:<12}")

    print("\nЛатинская запись:")
    print(f"{'Символ':<8}{'ASCII':<12}{'Unicode':<12}{'UTF-8':<12}")
    print("-" * 44)
    for ch in lat:
        a = f"{ord(ch):02X}"
        u = f"U+{ord(ch):04X}"
        u8 = " ".join(f"{b:02X}" for b in ch.encode("utf-8"))
        print(f"{ch:<8}{a:<12}{u:<12}{u8:<12}")

    print()
    print(f"Размер латинской записи: {len(lat)} байт "
          f"(ASCII / Windows-1251 / UTF-8)")
    print(f"Размер кириллической записи: {len(rus)} байт (Windows-1251), "
          f"{len(rus.encode('utf-8'))} байт (UTF-8)")


# ----------------------------------------------------------------------
# Задание 2. Объём текстового сообщения
# ----------------------------------------------------------------------
def task2():
    print_header("Задание 2. Объём текстового сообщения")
    N = 150
    rus = 100
    lat = 30
    other = 20
    assert rus + lat + other == N

    v1 = N * 1
    v2 = rus * 2 + (lat + other) * 1
    dv = v2 - v1

    print(f"Всего символов: {N}")
    print(f"  русских букв: {rus}")
    print(f"  латинских букв: {lat}")
    print(f"  пробелов и знаков препинания: {other}")
    print()
    print(f"Однобайтовая кодировка: V1 = {N} × 1 = {v1} байт")
    print(f"UTF-8: V2 = {rus} × 2 + ({lat} + {other}) × 1 = "
          f"{rus * 2} + {lat + other} = {v2} байт")
    print(f"Разница: ΔV = {v2} − {v1} = {dv} байт")


# ----------------------------------------------------------------------
# Задание 3. Перевод числа в системы счисления
# ----------------------------------------------------------------------
def task3():
    print_header("Задание 3. Перевод числа в системы счисления")
    try:
        num = int(input("Введите номер по журналу: "))
    except ValueError:
        print("Некорректный ввод. Используется 1.")
        num = 1

    year = 2026
    numbers = [num, year, 255, 1024]

    print()
    print(f"{'Десятичное':<12}{'Двоичная':<20}{'Восьмеричная':<14}"
          f"{'Шестнадцатеричная':<20}")
    print("-" * 66)
    for n in numbers:
        print(f"{n:<12}{bin(n)[2:]:<20}{oct(n)[2:]:<14}"
              f"{hex(n)[2:].upper():<20}")


# ----------------------------------------------------------------------
# Задание 4. Расчёт объёма растрового изображения
# ----------------------------------------------------------------------
def task4():
    print_header("Задание 4. Расчёт объёма растрового изображения")
    variants = [
        (1, 800, 600, 8),
        (2, 1024, 768, 16),
        (3, 1280, 720, 24),
        (4, 1920, 1080, 24),
        (5, 2560, 1440, 32),
    ]

    print(f"{'Вар':<5}{'Разрешение':<14}{'Бит/пкс':<10}"
          f"{'Бит':<15}{'Байт':<15}{'Кбайт':<12}{'Мбайт':<10}")
    print("-" * 81)
    for v, w, h, i in variants:
        bits = w * h * i
        bytes_ = bits // 8
        kb = bytes_ / KB
        mb = bytes_ / MB
        print(f"{v:<5}{f'{w}×{h}':<14}{i:<10}"
              f"{fmt_int(bits):<15}{fmt_int(bytes_):<15}"
              f"{kb:<12.2f}{mb:<10.3f}")

    print("\nПри одинаковом разрешении переход от 8-битного к 24-битному")
    print("цвету увеличивает объём в 24 / 8 = 3 раза.")


# ----------------------------------------------------------------------
# Задание 5. Определение глубины цвета
# ----------------------------------------------------------------------
def task5():
    print_header("Задание 5. Определение глубины цвета")
    W, H = 1600, 900
    V = 5_760_000

    i = (V * 8) // (W * H)
    N = 2 ** i

    print(f"Ширина: {W} пикселей")
    print(f"Высота: {H} пикселей")
    print(f"Объём: {fmt_int(V)} байт")
    print()
    print(f"i = (V × 8) / (W × H) = ({fmt_int(V)} × 8) / "
          f"({W} × {H}) = {fmt_int(V * 8)} / {fmt_int(W * H)} = {i} бит")
    print(f"N = 2^{i} = {fmt_int(N)} кодовых комбинаций")


# ----------------------------------------------------------------------
# Задание 6. Создание и анализ изображения
# ----------------------------------------------------------------------
def task6():
    print_header("Задание 6. Создание и анализ изображения")
    folder = "LR7_images"
    os.makedirs(folder, exist_ok=True)
    W = H = 200

    def bw(x, y):
        """Чёрно-белое: шахматный узор 20×20."""
        return 1 if ((x // 20) + (y // 20)) % 2 == 0 else 0

    def gray(x, y):
        """Градации серого: горизонтальный градиент."""
        return (x * 255) // (W - 1)

    def rgb(x, y):
        """RGB: цветовой градиент."""
        r = (x * 255) // (W - 1)
        g = (y * 255) // (H - 1)
        b = 128
        return (r, g, b)

    files = [
        ("bw_200x200.bmp", 1, bw),
        ("gray_200x200.bmp", 8, gray),
        ("rgb_200x200.bmp", 24, rgb),
    ]

    print(f"Создание BMP-файлов {W}×{H} в папке '{folder}':")
    print()
    print(f"{'Файл':<24}{'Глубина':<10}{'Размер (байт)':<16}"
          f"{'Размер (Кбайт)':<16}")
    print("-" * 66)
    for name, bpp, func in files:
        path = os.path.join(folder, name)
        size = create_bmp(path, W, H, bpp, func)
        print(f"{name:<24}{bpp:<10}{fmt_int(size):<16}{size / KB:<16.2f}")

    print("\nВывод: при одинаковом разрешении увеличение глубины цвета")
    print("увеличивает объём данных, так как на каждый пиксель")
    print("отводится больше бит.")


# ----------------------------------------------------------------------
# Задание 7. Расчёт объёма звукового файла
# ----------------------------------------------------------------------
def task7():
    print_header("Задание 7. Расчёт объёма звукового файла")
    variants = [
        (1, 8, 8, 1, 10),
        (2, 22.05, 16, 1, 30),
        (3, 44.1, 16, 2, 60),
        (4, 48, 24, 2, 120),
        (5, 96, 24, 2, 180),
    ]

    print(f"{'Вар':<5}{'Частота':<12}{'Бит':<6}{'Кан':<6}{'t, с':<8}"
          f"{'Бит':<15}{'Байт':<15}{'Кбайт':<14}{'Мбайт':<10}")
    print("-" * 91)
    for v, f_khz, i, k, t in variants:
        f = int(f_khz * 1000)
        bits = f * i * t * k
        bytes_ = bits // 8
        kb = bytes_ / KB
        mb = bytes_ / MB
        print(f"{v:<5}{f_khz:<12}{i:<6}{k:<6}{t:<8}"
              f"{fmt_int(bits):<15}{fmt_int(bytes_):<15}"
              f"{kb:<14.2f}{mb:<10.3f}")

    print("\nПри прочих равных параметрах стереозапись (2 канала)")
    print("занимает в 2 раза больше места, чем монофоническая (1 канал).")


# ----------------------------------------------------------------------
# Задание 8. Оцифровка звукового фрагмента
# ----------------------------------------------------------------------
def task8():
    print_header("Задание 8. Оцифровка звукового фрагмента")
    t = 10
    print(f"Длительность фрагмента: {t} с")
    print()
    for f_khz, label in [(44.1, "44,1 кГц"), (22.05, "22,05 кГц")]:
        f = int(f_khz * 1000)
        i = 16
        k = 1
        bits = f * i * t * k
        bytes_ = bits // 8
        print(f"{label}: V = {f} × {i} × {t} × {k} = "
              f"{fmt_int(bits)} бит = {fmt_int(bytes_)} байт "
              f"({bytes_ / KB:.2f} Кбайт)")
    print()
    print("При одинаковой длительности файл с частотой 22,05 кГц")
    print("теоретически вдвое меньше. Фактический размер WAV-файла")
    print("определяется после экспорта в Audacity и может немного")
    print("отличаться из-за служебного заголовка.")


# ----------------------------------------------------------------------
# Задание 9. Расчёт объёма видеофайла
# ----------------------------------------------------------------------
def task9():
    print_header("Задание 9. Расчёт объёма видеофайла")
    W, H, i, n, t = 1920, 1080, 24, 30, 60

    frame_bytes = W * H * i // 8
    sec_bytes = frame_bytes * n
    total_bytes = sec_bytes * t

    print(f"Параметры: W={W}, H={H}, i={i} бит, n={n} кадр/с, t={t} с")
    print()
    print(f"Объём одного кадра: V_кадр = {W} × {H} × {i} / 8 = "
          f"{fmt_int(frame_bytes)} байт")
    print(f"Объём одной секунды: V_сек = {fmt_int(frame_bytes)} × {n} = "
          f"{fmt_int(sec_bytes)} байт")
    print(f"Общий объём: V_общ = {fmt_int(sec_bytes)} × {t} = "
          f"{fmt_int(total_bytes)} байт")
    print(f"              ≈ {total_bytes / GB:.2f} Гбайт")


# ----------------------------------------------------------------------
# Задание 10. Программный расчёт объёма мультимедийных данных
# ----------------------------------------------------------------------
def task10():
    print_header("Задание 10. Программный расчёт объёма данных")
    print("1. Текст")
    print("2. Изображение")
    print("3. Звук")
    print("4. Видео")
    choice = input("Выберите тип данных: ").strip()

    if choice == "1":
        N = int(input("Число символов: "))
        b = float(input("Среднее число байт на символ: "))
        v = N * b
        print(f"V = N × b = {N} × {b} = {v:.0f} байт "
              f"({v / KB:.2f} Кбайт)")
    elif choice == "2":
        W = int(input("Ширина (пикс): "))
        H = int(input("Высота (пикс): "))
        i = int(input("Глубина цвета (бит/пикс): "))
        v = W * H * i / 8
        print(f"V = W × H × i / 8 = {W} × {H} × {i} / 8 = "
              f"{v:.0f} байт ({v / KB:.2f} Кбайт, {v / MB:.3f} Мбайт)")
    elif choice == "3":
        f = int(input("Частота дискретизации (Гц): "))
        i = int(input("Глубина кодирования (бит): "))
        t = float(input("Длительность (с): "))
        k = int(input("Число каналов: "))
        v = f * i * t * k / 8
        print(f"V = f × i × t × k / 8 = {f} × {i} × {t} × {k} / 8 = "
              f"{v:.0f} байт ({v / KB:.2f} Кбайт, {v / MB:.3f} Мбайт)")
    elif choice == "4":
        W = int(input("Ширина (пикс): "))
        H = int(input("Высота (пикс): "))
        i = int(input("Глубина цвета (бит/пикс): "))
        n = float(input("Частота кадров (кадр/с): "))
        t = float(input("Длительность (с): "))
        v = W * H * i * n * t / 8
        print(f"V = W × H × i × n × t / 8 = "
              f"{v:.0f} байт ({v / KB:.2f} Кбайт, "
              f"{v / MB:.3f} Мбайт, {v / GB:.3f} Гбайт)")
    else:
        print("Неверный выбор.")


# ----------------------------------------------------------------------
# Главное меню
# ----------------------------------------------------------------------
def main():
    while True:
        print("\n" + "=" * 70)
        print("Лабораторная работа №7. "
              "Кодирование мультимедийной информации")
        print("=" * 70)
        print("1.  Задание 1. Кодирование символов")
        print("2.  Задание 2. Объём текстового сообщения")
        print("3.  Задание 3. Перевод числа в системы счисления")
        print("4.  Задание 4. Расчёт объёма растрового изображения")
        print("5.  Задание 5. Определение глубины цвета")
        print("6.  Задание 6. Создание и анализ изображения")
        print("7.  Задание 7. Расчёт объёма звукового файла")
        print("8.  Задание 8. Оцифровка звукового фрагмента")
        print("9.  Задание 9. Расчёт объёма видеофайла")
        print("10. Задание 10. Программный расчёт объёма данных")
        print("0.  Выход")
        choice = input("Выберите пункт: ").strip()

        if choice == "0":
            print("Выход.")
            break
        elif choice == "1":
            task1()
        elif choice == "2":
            task2()
        elif choice == "3":
            task3()
        elif choice == "4":
            task4()
        elif choice == "5":
            task5()
        elif choice == "6":
            task6()
        elif choice == "7":
            task7()
        elif choice == "8":
            task8()
        elif choice == "9":
            task9()
        elif choice == "10":
            task10()
        else:
            print("Неверный выбор. Повторите.")


if __name__ == "__main__":
    main()
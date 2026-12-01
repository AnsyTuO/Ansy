# Лабораторная работа № 9


def task1():
    """Вывод целых чисел от 1 до n."""
    n = int(input("Введите натуральное число n: "))
    if n < 1:
        raise ValueError("n должно быть натуральным числом (n >= 1)")
    for i in range(1, n + 1):
        print(i, end=" ")
    print()


def task2():
    """Сумма чисел от 1 до n с проверкой по формуле (для трёх n)."""
    for k in range(1, 4):
        n = int(input(f"Введите n (значение {k} из 3): "))
        if n < 1:
            raise ValueError("n должно быть натуральным числом (n >= 1)")
        s = 0
        for i in range(1, n + 1):
            s += i
        check = n * (n + 1) // 2
        print(f"n={n}: сумма={s}, проверка={check}")


def task3():
    """Факториал для n = 0, 1, 5, 7 (по заданию)."""
    for n in (0, 1, 5, 7):
        f = 1
        for i in range(1, n + 1):
            f *= i
        print(f"{n}! = {f}")


def task4():
    """Таблица квадратов и кубов от a до b."""
    a = int(input("Введите a: "))
    b = int(input("Введите b: "))
    if a > b:
        raise ValueError("a не должно превышать b")
    print("Число | Квадрат | Куб")
    for i in range(a, b + 1):
        print(i, i ** 2, i ** 3, sep=" | ")


def task5():
    """Сумма ряда S = 1 + 1/2 + ... + 1/n (n вводится с клавиатуры)."""
    n = int(input("Введите n: "))
    if n < 1:
        raise ValueError("n должно быть натуральным числом (n >= 1)")
    s = 0.0
    for i in range(1, n + 1):
        s += 1 / i
    print(f"Сумма ряда S = {s:.4f}")


def task6():
    """Количество и сумма чисел от 1 до n, кратных k."""
    n = int(input("Введите n (натуральное): "))
    k = int(input("Введите k (целое, не равное 0): "))
    if n < 1:
        raise ValueError("n должно быть натуральным числом (n >= 1)")
    if k == 0:
        raise ValueError("k не должно быть равно нулю")
    count = 0
    total = 0
    for i in range(1, n + 1):
        if i % k == 0:
            count += 1
            total += i
    print(f"Количество чисел, кратных {k}: {count}")
    print(f"Сумма этих чисел: {total}")


def task7():
    """Максимум из n введённых пользователем чисел."""
    n = int(input("Введите количество чисел n: "))
    if n < 1:
        raise ValueError("n должно быть натуральным числом (n >= 1)")
    maximum = float(input("Введите первое число: "))
    for i in range(2, n + 1):
        x = float(input(f"Введите число {i}: "))
        if x > maximum:
            maximum = x
    print("Максимальное число:", maximum)


def task8():
    """Таблица значений функции y = x^2 - 3x + 2 на [a, b] с шагом h."""
    a = float(input("Введите a: "))
    b = float(input("Введите b: "))
    h = float(input("Введите шаг h: "))
    if h <= 0:
        raise ValueError("Шаг h должен быть положительным")
    if a > b:
        raise ValueError("a не должно превышать b")

    n = int(round((b - a) / h)) + 1
    print(f"{'x':>10} | {'y':>10}")
    print("-" * 23)
    for i in range(n):
        x = a + i * h
        if x > b + 1e-9:
            break
        y = x * x - 3 * x + 2
        print(f"{x:10.4f} | {y:10.4f}")


TASKS = {
    1: task1, 2: task2, 3: task3, 4: task4,
    5: task5, 6: task6, 7: task7, 8: task8,
}


def main():
    while True:
        print("\nЛабораторная работа № 9. Циклы с параметром")
        for num in TASKS:
            print(f"{num} — задание {num}")
        print("0 — выход")
        try:
            choice = int(input("Выберите задание: "))
        except ValueError:
            print("Ошибка: введите целое число.")
            continue
        if choice == 0:
            print("Работа программы завершена.")
            break
        if choice not in TASKS:
            print("Ошибка: нет такого задания.")
            continue
        try:
            TASKS[choice]()
        except ValueError as e:
            print("Ошибка:", e)


if __name__ == "__main__":
    main()
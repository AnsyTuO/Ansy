# Лабораторная работа № 8

import math


def task1():
    """Вычисление площади прямоугольника."""
    a = float(input("Введите длину прямоугольника: "))
    b = float(input("Введите ширину прямоугольника: "))
    s = a * b
    print("Площадь прямоугольника:", s)


def task2():
    """Вычисление периметра и площади прямоугольника."""
    a = float(input("Введите длину прямоугольника: "))
    b = float(input("Введите ширину прямоугольника: "))
    p = 2 * (a + b)
    s = a * b
    print("Периметр прямоугольника:", p)
    print("Площадь прямоугольника:", s)


def task3():
    """Вычисление площади круга и длины окружности."""
    r = float(input("Введите радиус круга: "))
    s = math.pi * r ** 2
    length = 2 * math.pi * r
    print("Площадь круга:", s)
    print("Длина окружности:", length)


def task4():
    """Вычисление стоимости покупки."""
    price = float(input("Введите цену одного товара: "))
    quantity = int(input("Введите количество товаров: "))
    cost = price * quantity
    print("Стоимость покупки:", cost)


def task5():
    """Перевод температуры из градусов Цельсия в Фаренгейты."""
    celsius = float(input("Введите температуру в градусах Цельсия: "))
    fahrenheit = celsius * 9 / 5 + 32
    print("Температура в градусах Фаренгейта:", fahrenheit)


def task6():
    """Вычисление среднего арифметического трёх чисел."""
    a = float(input("Введите первое число: "))
    b = float(input("Введите второе число: "))
    c = float(input("Введите третье число: "))
    average = (a + b + c) / 3
    print("Среднее арифметическое:", average)


def task7():
    """Вычисление пути при равномерном прямолинейном движении."""
    v = float(input("Введите скорость: "))
    t = float(input("Введите время движения: "))
    distance = v * t
    print("Пройденный путь:", distance)


def task8():
    """Вычисление суммы цифр положительного двузначного числа."""
    number = int(input("Введите положительное двузначное число: "))
    first_digit = number // 10
    second_digit = number % 10
    digit_sum = first_digit + second_digit
    print("Сумма цифр числа:", digit_sum)


def task9():
    """Вычисление стоимости поездки на такси."""
    distance = float(input("Введите расстояние поездки (км): "))
    price_per_km = float(input("Введите стоимость одного километра: "))
    boarding_cost = float(input("Введите фиксированную стоимость посадки: "))
    total_cost = boarding_cost + distance * price_per_km
    print("Стоимость поездки:", total_cost)


def task10():
    """Вычисление объёма и площади поверхности параллелепипеда."""
    a = float(input("Введите длину параллелепипеда: "))
    b = float(input("Введите ширину параллелепипеда: "))
    c = float(input("Введите высоту параллелепипеда: "))
    volume = a * b * c
    surface_area = 2 * (a * b + a * c + b * c)
    print("Объём параллелепипеда:", volume)
    print("Площадь полной поверхности:", surface_area)


TASKS = {
    "1": task1, "2": task2, "3": task3, "4": task4, "5": task5,
    "6": task6, "7": task7, "8": task8, "9": task9, "10": task10
}


def main():
    print("Лабораторная работа № 8. Линейные алгоритмы")
    print("Выберите задание от 1 до 10.")
    print("Для завершения программы введите 0.")
    while True:
        choice = input("\nНомер задания: ").strip()
        if choice == "0":
            print("Работа программы завершена.")
            break
        if choice in TASKS:
            print()
            TASKS[choice]()
        else:
            print("Ошибка: введите число от 1 до 10 или 0.")


if __name__ == "__main__":
    main()
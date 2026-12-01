# LR6_logic.py
# Лабораторная работа №6: логические выражения и таблицы истинности
# Скрипт строит таблицы истинности, СДНФ и СКНФ для заданий 3–6,
# а также вычисляет F=(A∨B)∧¬C для задания 10.

from itertools import product


def implication(a: int, b: int) -> int:
    """Импликация A → B. Ложна только при A=1, B=0."""
    return int((not a) or b)


def show_table(name, variables, function):
    """Печатает таблицу истинности и возвращает строки с F=1 и F=0."""
    print("\n" + name)
    print(" | ".join(variables + ("F",)))
    print("-" * (4 * (len(variables) + 1)))

    ones, zeros = [], []

    for values in product((0, 1), repeat=len(variables)):
        result = int(bool(function(*values)))
        print(" | ".join(map(str, values + (result,))))
        if result:
            ones.append(values)
        else:
            zeros.append(values)

    return ones, zeros


def sdnf(variables, ones):
    """Построение СДНФ по единичным наборам."""
    if not ones:
        return "0"

    terms = []
    for row in ones:
        literals = [
            v if bit else f"¬{v}"
            for v, bit in zip(variables, row)
        ]
        terms.append("(" + " ∧ ".join(literals) + ")")

    return " ∨ ".join(terms)


def sknf(variables, zeros):
    """Построение СКНФ по нулевым наборам."""
    if not zeros:
        return "1"

    terms = []
    for row in zeros:
        literals = [
            f"¬{v}" if bit else v
            for v, bit in zip(variables, row)
        ]
        terms.append("(" + " ∨ ".join(literals) + ")")

    return " ∧ ".join(terms)


TASKS = {
    3: (
        "Задание 3. F = ¬A ∧ (B ∨ C)",
        ("A", "B", "C"),
        lambda a, b, c: int((not a) and (b or c)),
    ),
    4: (
        "Задание 4. F = ¬(A ∧ B) ∨ (A → B)",
        ("A", "B"),
        lambda a, b: int((not (a and b)) or implication(a, b)),
    ),
    5: (
        "Задание 5. F = (A ∨ B) ∧ ¬C",
        ("A", "B", "C"),
        lambda a, b, c: int((a or b) and (not c)),
    ),
    6: (
        "Задание 6. F = (A → B) ∧ (B → C)",
        ("A", "B", "C"),
        lambda a, b, c: int(implication(a, b) and implication(b, c)),
    ),
}


def run_task(number):
    title, variables, function = TASKS[number]
    ones, zeros = show_table(title, variables, function)
    print("СДНФ:", sdnf(variables, ones))
    print("СКНФ:", sknf(variables, zeros))


def task10():
    """Задание 10: запрос A, B, C, вычисление F и таблица с отмеченной строкой."""
    print("\nЗадание 10. F = (A ∨ B) ∧ ¬C")

    try:
        a = int(input("A (0/1): "))
        b = int(input("B (0/1): "))
        c = int(input("C (0/1): "))
    except ValueError:
        print("Ошибка: введите 0 или 1.")
        return

    if a not in (0, 1) or b not in (0, 1) or c not in (0, 1):
        print("Ошибка: значения должны быть 0 или 1.")
        return

    f = int((a or b) and (not c))
    print(f"Для набора A={a}, B={b}, C={c}: F = {f}")

    print("\nПолная таблица истинности для F=(A∨B)∧¬C:")
    print("A | B | C | F")
    print("-" * 13)

    variables = ("A", "B", "C")
    ones, zeros = [], []

    for values in product((0, 1), repeat=3):
        result = int((values[0] or values[1]) and (not values[2]))
        mark = "  <-- выбранный набор" if values == (a, b, c) else ""
        print(" | ".join(map(str, values + (result,))) + mark)

        if result:
            ones.append(values)
        else:
            zeros.append(values)

    print("\nСДНФ:", sdnf(variables, ones))
    print("СКНФ:", sknf(variables, zeros))


def main():
    while True:
        print("\nЛабораторная работа №6")
        print("3  — F = ¬A ∧ (B ∨ C)")
        print("4  — F = ¬(A ∧ B) ∨ (A → B)")
        print("5  — F = (A ∨ B) ∧ ¬C")
        print("6  — F = (A → B) ∧ (B → C)")
        print("10 — ввод A, B, C и F = (A ∨ B) ∧ ¬C")
        print("0  — выход")
        print("Задания 1–2 в отчёте оформляются вручную.")

        choice = input("Номер задания: ").strip()

        if choice == "0":
            break
        elif choice in {"3", "4", "5", "6"}:
            run_task(int(choice))
        elif choice == "10":
            task10()
        else:
            print("Нет такого пункта. Введите 3, 4, 5, 6, 10 или 0.")


if __name__ == "__main__":
    main()
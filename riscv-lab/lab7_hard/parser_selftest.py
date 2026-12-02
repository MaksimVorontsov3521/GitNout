"""Изолированный самотест парсера старшинства (быстрый, до запуска QEMU).

Python и C дают ОДИНАКОВЫЙ относительный приоритет для + - * & | ^ и унарного
минуса, обе операции левые ассоциативные. Значит дерево моего Parser можно
сверить со встроенным eval той же строки: на аргументах из малого диапазона
переполнения int32 нет, поэтому сравнение точное и проверяет именно
приоритет/ассоциативность, а не арифметику.
"""
import itertools
import random
import sys

sys.path.insert(0, "/host")
from pipeline import model_eval, parse_expr, tokenize, unparse  # noqa

VARS = ["arr1", "arr2", "arr3", "arr4"]
OPS = ["+", "-", "*", "&", "|", "^"]


def gen(rng, length, brackets, minuses):
    """Случайное выражение с заданным числом операторов и вероятностью скобок."""
    expr = rng.choice(VARS)
    for _ in range(length):
        op = rng.choice(OPS)
        rhs = rng.choice(VARS)
        if rng.random() < minuses:
            rhs = f"(-{rhs})"
        expr = (f"({expr} {op} {rhs})" if rng.random() < brackets
                else f"{expr} {op} {rhs}")
    return expr


def check(src, combos, verbose=False):
    """Моя модель против Python-разбора той же строки."""
    tree = parse_expr(src)
    pysrc = src
    for i, v in enumerate(VARS):
        pysrc = pysrc.replace(v, f"x{i}")
    bad = []
    for combo in combos:
        cols = {VARS[i]: [combo[i]] for i in range(4)}
        mine = model_eval(tree, cols, 1)[0]
        expect = eval(pysrc, {"__builtins__": None},          # noqa: S307
                      {f"x{i}": combo[i] for i in range(4)})
        if mine != expect:
            bad.append((src, combo, mine, expect))
    if verbose:
        print(f"  {'OK  ' if not bad else 'FAIL'} {src:36} -> {unparse(tree)}")
    return bad


def main():
    rng = random.Random(20261202)
    grid = list(itertools.product(range(-4, 5), repeat=4))
    mismatches = []

    print("=== контрольные примеры на приоритет и ассоциативность "
          f"(сетка {len(grid)} наборов на каждый) ===")
    controls = [
        "arr2 + arr4 & arr1 & arr3",          # сегодняшнее условие
        "arr1 + arr2 * arr3",
        "arr1 - arr2 - arr3",
        "arr1 & arr2 | arr3 ^ arr4",
        "arr1 ^ arr2 | arr3 & arr4",
        "arr1 + arr2 + arr3 & arr4",
        "-arr1 * arr2 + arr3",
        "arr1 & arr2 + arr3 & arr4",
        "((arr1 + arr2) & arr3) & arr4",
        "arr1 * arr2 & arr3 * arr4",
        "arr1 - arr2 * arr3 | arr4",
        "arr1 | arr2 & arr3 ^ arr4",
    ]
    for src in controls:
        mismatches += check(src, grid, verbose=True)

    print("\n=== случайные выражения (длина 3 и 7, скобки 0.0/0.5/0.8) ===")
    total = 0
    for length in (3, 7):
        for brackets in (0.0, 0.5, 0.8):
            bad = 0
            for _ in range(300):
                src = gen(rng, length, brackets, 0.1)
                tokenize(src)
                try:
                    mismatches += check(src, list(itertools.product(
                        (-9, -1, 0, 1, 3, 8), repeat=4)))
                except Exception as exc:
                    mismatches.append((src, "PARSE", repr(exc), ""))
                    bad += 1
                total += 1
            print(f"  длина={length} скобки={brackets}: "
                  f"{'OK' if not bad else 'ошибок разбора ' + str(bad)}")

    print(f"\nвыражений проверено: {len(controls) + total}, "
          f"расхождений с Python-разбором: {len(mismatches)}")
    for m in mismatches[:5]:
        print("  " + str(m))
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())

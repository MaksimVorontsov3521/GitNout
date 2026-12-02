#!/usr/bin/env python3
"""Эталонный эмулятор формулы lab3_condition (seed 20261201) + тесты для solution.s.

Формула дня:
    ЕСЛИ ((arr[9] + arr[2] ^ arr[2]) < 146)
    ТО   (arr[i] = arr[i - 1] & 30)
    ИНАЧЕ(arr[i] = arr[i] + 18)

Семантика взята из riscv_course/random_expressions/random_condition_loop.py:
    for i in range(len(arr)):
        prev = arr[i-1] if i-1 >= 0 else 0
        if (arr[9] + arr[2] ^ arr[2]) < 146:   # значения - ТЕКУЩИЕ, читаются снова
            arr[i] = prev & 30
        else:
            arr[i] = arr[i] + 18
Всё 64-битное знаковое с оборотом по модулю 2^64 (numpy int64 в оригинале).
"""
import random
import sys

MASK = (1 << 64) - 1
IDX_A, IDX_B = 9, 2
THRESHOLD = 146
THEN_MASK = 30
ELSE_ADD = 18


def s64(v):
    v &= MASK
    return v - (1 << 64) if v >= (1 << 63) else v


def reference(arr):
    return reference_with_branches(arr)[0]


def reference_with_branches(arr):
    """-> (result, [True=then / False=else по каждой итерации])"""
    a = list(arr)
    n = len(a)
    branches = []
    for i in range(n):
        prev = a[i - 1] if i - 1 >= 0 else 0
        va = s64(a[IDX_A]) if IDX_A < n else 0
        vb = s64(a[IDX_B]) if IDX_B < n else 0
        cond_val = s64((va + vb) ^ vb)          # '+' старше '^'
        take_then = cond_val < THRESHOLD
        branches.append(take_then)
        if take_then:
            a[i] = s64(prev & THEN_MASK)
        else:
            a[i] = s64(a[i] + ELSE_ADD)
    return a, branches


def gen_cases(count, seed=0xC0FFEE):
    rnd = random.Random(seed)
    cases = []
    # границы int64 и околопороговые значения
    extremes = [0, -1, 1, 2**63 - 1, -2**63, 2**62, -(2**62),
                145, 146, 147, 30, 18, -18, MASK >> 1]
    for _ in range(count):
        n = rnd.randint(10, 15)                 # array_length=10, deviation=5
        arr = []
        for k in range(n):
            if rnd.random() < 0.25:
                arr.append(rnd.choice(extremes))
            else:
                arr.append(rnd.randint(-(2**63), 2**63 - 1))
        cases.append(arr)
    return cases


def main():
    if "--emit" in sys.argv:
        # формат входных данных проверяющей системы: "<len> v0 v1 ..."
        for arr in gen_cases(int(sys.argv[sys.argv.index("--emit") + 1])):
            print(" ".join(map(str, arr)))
        return 0
    # self-test: эталон должен быть стабильным и соответствовать ожидаемому
    demo = [-4390306620476561671, -6262392662351445427, 4214538090978453993,
            -6590816539450713788, 4620965711137428200, 8624150971074105708,
            6426858899294036744, -2005542979910148679, 5018045474625198046,
            -8836691521627901452, 1844494958463211948, -8560751459962823753]
    print("TEST #1 input :", " ".join(map(str, demo)))
    print("TEST #1 expect:", " ".join(map(str, reference(demo))))
    return 0


if __name__ == "__main__":
    sys.exit(main())

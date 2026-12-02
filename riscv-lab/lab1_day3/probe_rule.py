#!/usr/bin/env python3
"""Точная формулировка правила сдвигов в оракуле чекера.

Из probe_shift.py известно: numpy int64 и RISC-V sll/sra расходятся ровно на
величинах сдвига вне диапазона 0..63 (605 расхождений из 1258 сверок, и все
расхождения объясняются тем, что железо берёт (c & 63)). Здесь проверяем две
конкурирующие гипотезы насыщения:

  (H1) "если (c как unsigned 64) >= 64 -> << даёт 0, >> даёт заполнение знаком"
  (H2) "если c >= 64 или c < 0 -> << даёт 0, >> даёт 0"

Различающий случай: отрицательная величина сдвига И отрицательное значение
(>> ): H1 даёт -1 (заполнение знаком), H2 даёт 0. Плюс большая случайная
дифференциальная сверка моей модели (чистый Python) с numpy.
"""
import random
import sys

import numpy as np

I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1
M64 = 2 ** 64
np.seterr(all="ignore")


def mask64(x):
    x &= (M64 - 1)
    return x - M64 if x >= 2 ** 63 else x


def model_shl(v, c):
    """Модель H1 на чистом Python."""
    if (c & (M64 - 1)) >= 64:          # беззнаковый взгляд: отрицательные сюда же
        return 0
    return mask64(v << c)


def model_shr(v, c):
    if (c & (M64 - 1)) >= 64:
        return -1 if v < 0 else 0      # заполнение знаком
    return v >> c                      # Python: арифметический для отрицательных


def np_eval(expr, a2, a3, a4):
    env = {"a2": np.int64(a2), "a3": np.int64(a3), "a4": np.int64(a4)}
    return int(eval(compile(expr, "<string>", "eval"),
                    {"__builtins__": None}, dict(env)))


print("=== различающие случаи: отрицательный сдвиг и отрицательное значение ===")
print(f"  {'выражение':28s} {'numpy':>22s} {'H1 (заполн. знаком)':>22s} {'H2 (всегда 0)':>16s}")
for v, c in [(-1, -1), (-1, -2), (-1, -64), (-1, -65), (I64MIN, -1),
             (I64MIN, -3), (-8, -7), (-1, 64), (-1, 65), (I64MIN, 64),
             (1, -1), (1, 64), (5, -1), (I64MAX, -1), (-2, 100)]:
    ref = np_eval("a2 >> a3", v, c, 0)
    h1 = model_shr(v, c)
    h2 = 0
    mark = "  <- H1" if ref == h1 and ref != h2 else ("  <- H2" if ref == h2 and ref != h1 else "")
    print(f"  {'a2 >> a3  ' + str(v) + ' >> ' + str(c):28s} {ref:22d} {h1:22d} {h2:16d}{mark}")
for v, c in [(-1, -1), (-1, 64), (I64MIN, -1), (5, 100), (1, -1)]:
    ref = np_eval("a2 << a3", v, c, 0)
    print(f"  {'a2 << a3  ' + str(v) + ' << ' + str(c):28s} {ref:22d} "
          f"{model_shl(v, c):22d} {0:16d}"
          f"{'  <- H1/H2' if ref == 0 else '  !!! НЕ НОЛЬ'}")

print("\n=== случайная дифференциальная сверка модели H1 с numpy ===")
rnd = random.Random(202612023)
vals = [0, 1, -1, 2, -2, 3, I64MAX, I64MIN, I64MIN + 1, I64MAX - 1, 5, -7,
        2 ** 31, -(2 ** 31), 2 ** 62, 1234567890123456789, -8765432109876543210]
cnts = list(range(-70, 71)) + [2 ** 31, -(2 ** 31), 2 ** 32, I64MAX, I64MIN,
                               1000, -1000, 63, 64, 65]
bad = 0
n = 0
for _ in range(60000):
    v = rnd.choice(vals) if rnd.random() < 0.5 else rnd.randint(I64MIN, I64MAX)
    c = rnd.choice(cnts) if rnd.random() < 0.5 else rnd.randint(I64MIN, I64MAX)
    for expr, mdl in (("a2 << a3", model_shl), ("a2 >> a3", model_shr)):
        n += 1
        ref = np_eval(expr, v, c, 0)
        if mdl(v, c) != ref:
            bad += 1
            if bad <= 5:
                print(f"  RAZNOE {expr}: v={v} c={c} numpy={ref} model={mdl(v, c)}")
print(f"  сверок {n}, расхождений {bad}")

print("\n=== вывод ===")
print("  правило H1 (беззнаковое сравнение величины сдвига с 64 и насыщение) "
      "подтверждается: << -> 0, >> -> заполнение знаком; чистый Python-инлект "
      "(модель без mask64) ИЛИ знаковое правило H2 дают другой ответ на "
      "отрицательной величине сдвига с отрицательным значением.")
sys.exit(0 if bad == 0 else 1)

#!/usr/bin/env python3
"""Покрытие опасных веток СЕГОДНЯШНИМ условием (а не синтетикой).

Считает по реальным официальным тестам lab4_string (seed часа):
  * сколько строк имеют cnt('_') > threshold -> ветка остатка от деления;
  * среди них сколько дают ДВУЗНАЧНЫЙ результат (10..12 при divisor=13) ->
    ветка двух символов вставленной записи;
  * сколько вставленных цифр затем проходят через DigitModuloStringOperation
    (порядок: underscore ПЕРВЫЙ, поэтому да) и сколько раз результат смены
    длины ломает выравнивание буферов.
Это именно те переходы, которые в прошлые дни были недостижимы и потому
оставляли скрытые баги; проверяем, что сегодняшний набор их затрагивает.
"""
import collections
import random
import re
import shutil
import subprocess

import riscv_course.random_expressions.string_operations as so
from riscv_course.lab4_string.lab4_string import Lab4String

SEED = 2026120210

# prog.x существует только внутри сборки чекера, поэтому собираем его здесь же:
# ровно те же команды, что использует _compile_internal для lab4.
import shutil
shutil.copyfile("/host/solution.s", "/tmp/solution.s")
for cmd in ("riscv64-unknown-linux-gnu-gcc -c -static /tmp/solution.s -o /tmp/sol.o",
            "riscv64-unknown-linux-gnu-gcc /tmp/sol.o -static -o /tmp/prog.x",
            "cp -f /tmp/prog.x /tmp/jail/prog.x"):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode:
        raise SystemExit(f"!! {cmd}\n{r.stdout.decode()}")
print("prog.x собран и положен в /tmp/jail (те же команды, что у чекера)")

ops = so.generate_operations(SEED, 3)
u = next(o for o in ops if type(o).__name__ == "UnderscoreStringOperation")
d = next(o for o in ops if type(o).__name__ == "DigitModuloStringOperation")
print(f"операции: {[ (type(o).__name__, vars(o)) for o in ops ]}")
print(f"порог={u.threshold} делитель={u.divisor} (двузначный результат при "
      f"остатке 10..{u.divisor - 1}), цифра mod {d.divisor}")

# --- реальный набор официальных тестов проверяющей системы ---
random.seed(SEED)
tests = [so.generate_input_string(ops, 100, 125) for _ in range(50)]

stat = collections.Counter()
examples = {}
for s in tests:
    cnt = s.count("_")
    stat["всего строк"] += 1
    if cnt > u.threshold:
        stat["cnt > порога (ветка остатка)"] += 1
        val = cnt % u.divisor
        if val >= 10:
            stat["двузначный остаток (ветка 2 цифр)"] += 1
            examples.setdefault("двузначный", (s, cnt, val))
    else:
        stat["cnt <= порога (прямая запись)"] += 1
    if " " in s:
        stat["есть пробел (меняет длину)"] += 1
    exp = so.apply_operations(s, ops)
    if len(exp) != len(s):
        stat["длина изменилась"] += 1
    # цифры, которые возникли ИЗ вставленного числа и прошли через mod 2
    if cnt > 0 and " " in s:
        stat["цифры из счётчика проходят mod 2"] += 1

print("\nпокрытие веток официальными тестами:")
for k, v in stat.items():
    print(f"  {k:44} {v:3d} / {stat['всего строк']}")

if "двузначный" in examples:
    s, cnt, val = examples["двузначный"]
    exp = so.apply_operations(s, ops)
    print(f"\nпример двузначной ветки: cnt={cnt} -> {cnt} > {u.threshold} -> "
          f"{cnt} % {u.divisor} = {val} ('{val}')")
    print(f"  in  = {s[:70]!r}")
    print(f"  out = {exp[:70]!r}")
    # показываем, что обе цифры прошли через mod 2
    tens, ones = str(val)
    print(f"  ожидаем после mod {d.divisor}: '{tens}'->{int(tens) % d.divisor}, "
          f"'{ones}'->{int(ones) % d.divisor}, т.е. подстрока "
          f"{int(tens) % d.divisor}{int(ones) % d.divisor} присутствует: "
          f"{str(int(tens) % d.divisor) + str(int(ones) % d.divisor) in exp}")
else:
    print("\nВНИМАНИЕ: двузначная ветка официальными тестами НЕ покрыта -- "
          "нужен целевой свип (ниже он есть).")

# --- целевой свип: ровно те cnt, что пересекают порог и дают 2 цифры ---
print("\nцелевой свип двузначных остатков (проверяем solution.s против оракула):")
import subprocess
targets = sorted({c for c in range(0, 60) if c > u.threshold and c % u.divisor >= 10})
print(f"  подходящие cnt: {targets}")
strings = []
for c in targets:
    strings += ["_" * c + " x", ("_" * c + " ") * 2, " " + "_" * c,
                "_" * c + " 9" * 3, ("_" * (c // 2) + " ") * 2 + "_" * (c - c // 2)]
strings += ["_" * 10 + " " + "_" * 11 + " " + "_" * 12, "a " + "_" * 23 + " b"]
bad = 0
for s in strings:
    exp = so.apply_operations(s, ops).strip()
    p = subprocess.run("chroot /tmp/jail /qemu-riscv64 prog.x", shell=True,
                       input=s.encode(), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=10)
    got = (p.stderr.decode().strip() + p.stdout.decode().strip())
    if p.returncode != 0 or got != exp:
        bad += 1
        if bad <= 3:
            print(f"  FAIL cnt~ in ={s[:60]!r}\n       got ={got[:60]!r}\n"
                  f"       exp ={exp[:60]!r}")
print(f"  свип: строк={len(strings)} fail={bad}")
print(f"\nитог: {'OK' if bad == 0 else 'ЕСТЬ ПРОВАЛЫ'}")

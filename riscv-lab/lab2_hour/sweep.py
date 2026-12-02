#!/usr/bin/env python3
"""Сверка двух методов определения ответа lab2_debug на серии seed'ов.

Для каждого seed сравниваем:
  A) вывод MODE_VALIDATE-программы (авторитетный: ровно то, с чем сравнивается
     --answer в Lab2Debug.run_tests);
  B) значение a0 из симуляции MODE_GENERATE-источника с остановкой на первом
     НАМЕРЕННОМ обнулении (служебные 'addi a0, x0, 0' перед 'addi a7, x0, 93'
     отсекаются).

Плюс по objdump считаем число намеренных обнулений: оно должно быть ровно 1,
иначе отладчик остановится не там, где думает симуляция.
"""
import sys

import solve as S

seeds = []
for day in (2, 3):
    for hour in range(24):
        seeds.append(int(f"202612{day:02d}{hour:02d}"))
seeds += [20261201, 202612012, 202612013, 12345678, 999, 2 ** 31 - 1]

bad = 0
print(f"{'seed':>12} {'симуляция':>10} {'программа':>10} {'намер.':>7} {'служ.':>6}  вердикт")
for seed in seeds:
    try:
        gen = S.generate_random_source_simple(S.START_LEN, S.END_LEN,
                                              S.MODE_GENERATE, seed)
        sim, zidx, _, _ = S.simulate(gen)
        zs = S.zeroing_occurrences(gen)
        if len([z for z in zs if not z[2]]) != 1:
            print(f"{seed:>12} {'--':>10} {'--':>10} {len([z for z in zs if not z[2]]):>7}"
                  f" {'--':>6}  НЕСКОЛЬКО НАМЕРЕННЫХ ОБНУЛЕНИЙ В ИСТОЧНИКЕ")
            bad += 1
            continue
        ans, _ = S.run_validate_program(seed)
        S.run_generate_binary(seed)
        hits = S.disasm_zero()
        real = [h for h in hits if not h[2]]
        svc = len(hits) - len(real)
        agree = (ans is not None and str(sim) == ans.strip())
        obj_ok = (len(real) == 1)
        verdict = "OK" if (agree and obj_ok) else ("РАСХОЖДЕНИЕ" if not agree
                                                   else f"objdump: {len(real)} намеренных")
        if not (agree and obj_ok):
            bad += 1
        print(f"{seed:>12} {sim:>10} {str(ans):>10} {len(real):>7} {svc:>6}  {verdict}")
    except Exception as e:
        bad += 1
        print(f"{seed:>12}  ИСКЛЮЧЕНИЕ: {type(e).__name__}: {e}")

print(f"\nпроверено seed'ов: {len(seeds)}, проблем: {bad}")
sys.exit(1 if bad else 0)

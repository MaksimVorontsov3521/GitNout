#!/usr/bin/env python3
"""Оценка устойчивости временного запаса: повтор калибровки и худшие по времени
последовательности состояний (максимальное число set_led_status на итерацию)."""
import importlib.util
import subprocess
import sys
import time

spec = importlib.util.spec_from_file_location("pl", "/host/pipeline.py")
pl = importlib.util.module_from_spec(spec)
sys.modules["pl"] = pl
spec.loader.exec_module(pl)

N_LEDS = N_BUTTONS = 8
CODE = subprocess.run(
    ["python3", "-c", "pass"], stdout=subprocess.DEVNULL).stdout  # no-op
from riscv_course.lab5_daemon.lab5_daemon import Lab5Daemon
task = Lab5Daemon(interactive=False, time_scale=3, n_leds=N_LEDS, n_buttons=N_BUTTONS,
                  seed=20261201, tests_num=50, fail_on_first_test=False,
                  jail_exec="chroot", jail_path="/tmp/jail")
task.generate_task()
table = pl.oracle_table(task.task.code, N_BUTTONS, N_LEDS)
src = pl.emit(N_BUTTONS, N_LEDS, table)
open("/tmp/solution.s", "w", encoding="utf-8", newline="\n").write(src)
assert pl.build("/tmp/solution.s")

print("=== калибровка, 7 повторов при официальном time_scale=3 ===")
seq = []
for k in range(7):
    c = pl.calibrate(N_LEDS, N_BUTTONS, 3.0, table[0] ^ 1)
    seq.append(c["chances"])
    print(f"  повтор {k + 1}: обработок={c['chances']} reads={c['reads']} "
          f"sets={c['sets']}")
print(f"  минимум={min(seq)} максимум={max(seq)} "
      f"{'ЗАПАС СТАБИЛЕН (>=2 во всех повторах)' if min(seq) >= 2 else 'НЕСТАБИЛЬНО'}")

# худшие последовательности: каждая смена требует 8 вызовов set_led_status
print("\n=== худший по времени прогон: пары, переворачивающие ВСЕ 8 диодов ===")
pairs = []
for a in range(1 << N_BUTTONS):
    for b in range(1 << N_BUTTONS):
        if bin(table[a] ^ table[b]).count("1") == N_LEDS:
            pairs += [a, b]
print(f"  таких пар: {len(pairs) // 2}; состояний в прогоне: {len(pairs)}")
exp = {b: table[b] for b in range(1 << N_BUTTONS)}
t0 = time.time()
rc, out, err = None, None, None
inp = " ".join([str(len(pairs))] + sum([[str(b), str(exp[b])] for b in pairs], []))
rc, out, err = pl.run_bin(inp, N_LEDS, N_BUTTONS, 3.0, timeout=60)
print(f"  rc={rc} вывод={(out or '').strip()[:80]!r} "
      f"{'OK' if rc == 0 and (out or '').strip() == '' else 'FAIL'} "
      f"({time.time() - t0:.1f} с)")

print("\n=== официальные тесты, 3 полных повтора (плавающ ли результаты) ===")
fails = []
for rep in range(3):
    task.load_student_solution("/host/solution.s")
    task._generate_tests()
    f = 0
    for t in task.tests:
        if task._run_solution_internal(t, prog_args=f"test {N_LEDS} {N_BUTTONS} 3.0"):
            f += 1
    print(f"  повтор {rep + 1}: провалов {f}/{len(task.tests)}")
    fails.append(f)
print(f"  итог: {'СТАБИЛЬНО' if max(fails) == 0 else 'ПЛЫВУТ'}")

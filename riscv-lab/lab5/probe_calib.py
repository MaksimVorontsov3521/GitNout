#!/usr/bin/env python3
"""Разбор дампа логов чекера: сколько ИТЕРЦИЙ цикла приходится на окно ответа.

Запускается внутри одного контейнера вместе с pipeline.py (импортирует его),
чтобы сборка prog.x и замер были в одной файловой системе.
"""
import importlib.util
import re
import subprocess
import sys

spec = importlib.util.spec_from_file_location("pl", "/host/pipeline.py")
pl = importlib.util.module_from_spec(spec)
sys.modules["pl"] = pl
spec.loader.exec_module(pl)

N_LEDS, N_BUTTONS = 2, 2
TABLE = pl.oracle_table(
    "leds[0] = (buttons[0] & (buttons[0] & buttons[1]))\n"
    "leds[1] = ((not buttons[0]) ^ (buttons[0] & buttons[1]))",
    N_BUTTONS, N_LEDS)
src = pl.emit(N_BUTTONS, N_LEDS, TABLE)
open("/tmp/solution.s", "w", encoding="utf-8", newline="\n").write(src)
assert pl.build("/tmp/solution.s"), "сборка не удалась"
print("таблица:", TABLE)

for ts in (3.0, 1.0):
    inp = f"1 0 {TABLE[0] ^ 1}".encode()
    cmd = (f"chroot /tmp/jail /qemu-riscv64 prog.x test {N_LEDS} {N_BUTTONS} {ts}")
    p = subprocess.run(cmd, shell=True, input=inp,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log = p.stderr.decode()
    print(f"\n########## time_scale={ts} rc={p.returncode} "
          f"stdout={p.stdout.decode()[:80]!r} ##########")
    print(log)
    nums = [int(m.group(1)) for m in re.finditer(r"^\[(\d+)\]", log, re.M)]
    print(f"  номеров в дампе: {len(nums)}, диапазон {min(nums) if nums else '-'}"
          f"..{max(nums) if nums else '-'}")

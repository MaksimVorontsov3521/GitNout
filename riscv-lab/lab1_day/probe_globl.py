#!/usr/bin/env python3
"""Зачем мутант no_globl проходит чекер: снимаем '.globl solution' в комментарий
(подстрока '.globl solution' в строке остаётся, поэтому check_sol_prereq слеп)
и смотрим, что делает линкер и бинарник."""
import os
import subprocess
import sys

sys.path.insert(0, "/host")
from riscv_course.lab1_asm_intro.lab1_asm_intro import Lab1AsmInto  # noqa: E402

SRC = open("/host/solution.s", encoding="utf-8").read()
mut = SRC.replace(".globl solution", "# .globl solution", 1)
print("первая строка мутанта:", repr(mut.splitlines()[0]))

os.makedirs("/tmp/w1", exist_ok=True)
subprocess.run("cp -f /app/Lab1AsmInto_main.o /app/Lab1AsmInto_print_result.o /tmp/w1/",
               shell=True, check=True)
os.chdir("/tmp/w1")
task = Lab1AsmInto(length=5, minuses=0.0, brackets=0.2, operations="+,-,^,&,|",
                   seed=20261202, tests_num=5, fail_on_first_test=False,
                   jail_exec="chroot", jail_path="/tmp/jail")
task.generate_task()
task.load_student_solution(solcode=mut)
print("check_sol_prereq ->", repr(task.check_sol_prereq()))
comp = task.compile()
print("compile ->", repr(comp)[:400] if comp else None)
rc = subprocess.run("nm -a /tmp/jail/studwork.o", shell=True,
                    stdout=subprocess.PIPE).stdout.decode()
print("символы studwork.o (мутант):")
print("\n".join("  " + l for l in rc.splitlines() if "solution" in l or l.strip().endswith("U")))
p = subprocess.run("chroot /tmp/jail /qemu-riscv64 prog.x", shell=True,
                   input=b"3 5 9", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
print(f"прогон: rc={p.returncode} stdout={p.stdout.decode().strip()!r} "
      f"stderr={p.stderr.decode().strip()!r}")
print("эталон для a2=3 a3=5 a4=9:",
      str((9 - 3) & (9 - (9 ^ (5 & 5)))))

"""Диагностика: действительно ли мутант меняет БИНАРНИК, который мы гоняем?

Если нет, то мой «исчерпывающий прогон» ничего не доказывает (ровно та ошибка,
которую я уже поймал в lab6: прогон возвращал 0, потому что stdin не передавался).
Проверяем по шагам: md5 prog.x после каждой сборки и фактический вывод программы
на ОДНОМ и том же входе.
"""
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, "/host")
import pipeline as P                                    # noqa: E402
from riscv_course.lab7_vectors.lab7_vectors import Lab7Vectors  # noqa: E402

JAIL = "/tmp/jail"
EMU = ("-cpu rv64,v=true,vlen=256,elen=64,vext_spec=v1.0")


def md5(path):
    if not os.path.exists(path):
        return "НЕТ ФАЙЛА"
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()[:16]


def build(task, src, label):
    with open("/tmp/w7/mut.s", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(src)
    task.load_student_solution("/tmp/w7/mut.s")
    e1 = task.check_sol_prereq()
    e2 = task.compile()
    print(f"  [{label}] prereq={'None' if e1 is None else e1[:60]} "
          f"compile={'None' if e2 is None else e2[:80]} "
          f"prog.x md5={md5(JAIL + '/prog.x')} studwork md5={md5(JAIL + '/studwork.o')}")
    return e2 is None


def raw_run(inp):
    p = subprocess.run(
        f"chroot {JAIL} /qemu-riscv64 {EMU} prog.x".split(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        input=inp.encode(), timeout=30, check=False)
    return p.returncode, (p.stderr.decode().strip() + p.stdout.decode().strip())


os.makedirs("/tmp/w7", exist_ok=True)
os.chdir("/tmp/w7")

vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
cols = {"arr1": [1] * 12, "arr2": list(range(20, 32)), "arr3": [3] * 12,
        "arr4": [4] * 12}
inp = P.make_input(cols, 12)
expr = "(arr2 + arr4 & arr1 & arr3)"
print("вход:", inp.replace("\n", " | "))
print("эталон (numpy, верное старшинство):",
      " ".join(map(str, P.numpy_oracle(expr, cols, 12))))
print("эталон (неверное старшинство '&' старше '+'):",
      " ".join(str(P.s32(b + ((d & a) & c)))
               for a, b, c, d in zip(cols["arr1"], cols["arr2"],
                                     cols["arr3"], cols["arr4"])))

task = Lab7Vectors(length=3, minuses=0.0, brackets=0.5, operations="+,&",
                   array_length=70, max_length_deviation=30, seed=20261202,
                   tests_num=1, fail_on_first_test=False, jail_exec="chroot",
                   jail_path=JAIL)
task.generate_task()
ast = P.parse_expr(expr)

print("\n=== сборки по очереди ===")
ok_src = P.emit(ast)
print("правильное решение содержит инструкцию подмены arr2->arr1:",
      "МУТАНТ" in ok_src)
build(task, ok_src, "правильное")
rc, out = raw_run(inp)
print(f"    запуск: rc={rc} вывод={out[:90]}")

wrong = P.emit(P.parse_expr(expr, wrong_prec=True))
build(task, wrong, "wrong_precedence")
rc, out = raw_run(inp)
print(f"    запуск: rc={rc} вывод={out[:90]}")

swap = P.emit(ast, mutant="swap_arr2_arr1")
build(task, swap, "swap_arr2_arr1")
rc, out = raw_run(inp)
print(f"    запуск: rc={rc} вывод={out[:90]}")

print("\n=== тексты мутантов (отличаются ли от правильного?) ===")
for name, s in (("правильное", ok_src), ("wrong_precedence", wrong),
                ("swap", swap)):
    body = [l.split("\t")[1] for l in s.splitlines() if l.startswith("\t")]
    print(f"  {name:18} инструкций {len(body)}: {' '.join(body)}")

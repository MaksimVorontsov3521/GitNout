#!/usr/bin/env python3
"""Локальная (пре-официальная) проверка solution.s для lab3_condition.

Делает ровно то же, что проверяющая система (Lab3Condition + BaseTaskClass):
  1) компилирует и линкует: main.o(print_result.o) + sol.o, флаги -static;
  2) проверяет статические требования (.globl solution/метка/ret/нет ecall,
     отсутствие внешних символов U в sol.o);
  3) гоняет случайные массивы через qemu-riscv64 и сверяет stderr-вывод
     с независимым Python-эталоном (ref.reference).
Вывод — построчно, с таймаутом на каждый запуск программы.
"""
import random
import subprocess
import sys
import time

sys.path.insert(0, "/host")
import ref  # noqa: E402  независимый эталон формулы

CC = "riscv64-unknown-linux-gnu-gcc"
QEMU = "qemu-riscv64"
SOL = "/host/solution.s"
OBJ = "/tmp/sol.o"
BIN = "/tmp/prog.x"
RUN_TIMEOUT = 5          # столько же, сколько RUN_TIMEOUT в BaseTaskClass


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=False,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          **kw)


def build():
    r = sh(f"{CC} -c -static {SOL} -o {OBJ}")
    if r.returncode:
        print("!! компиляция solution не удалась:\n" + r.stdout.decode())
        return False
    r = sh(f"{CC} /app/Lab3Condition_main.o "
           f"/app/Lab3Condition_print_result.o {OBJ} -static -o {BIN}")
    if r.returncode:
        print("!! линковка не удалась:\n" + r.stdout.decode())
        return False
    print("сборка OK (те же объекты и флаги, что у проверяющей системы)")
    return True


def static_checks():
    src = open(SOL, encoding="utf-8").read()
    lines = [l for l in src.splitlines()]
    ok = True
    def chk(cond, msg):
        nonlocal ok
        print(("  OK   " if cond else "  FAIL ") + msg)
        ok = ok and cond
    chk(".globl solution" in lines[0], "'.globl solution' в первой строке")
    chk("solution:" in src, "метка 'solution:' присутствует")
    chk("ret" in lines[-1], "'ret' последней значимой строкой")
    chk("ecall" not in src, "системные вызовы (ecall) отсутствуют")
    nm = sh(f"nm -a {OBJ}").stdout.decode()
    undef = [l.split()[-1] for l in nm.splitlines()
             if len(l.split()) >= 3 and l.split()[1] == "U"]
    chk(not undef, f"нет неразрешённых внешних символов (U): {undef or 'пусто'}"
                   "  [allowed_symbols = []]")
    return ok


def run_case(arr, timeout=RUN_TIMEOUT):
    inp = (" ".join(map(str, arr)) + "\n").encode()
    # main.s: read_array читает "<len> v0 v1 ...", print_result печатает в stderr
    stdin = f"{len(arr)} " + " ".join(map(str, arr))
    try:
        p = subprocess.run(f"{QEMU} {BIN}", shell=True, input=stdin.encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    out = p.stderr.decode().strip() + p.stdout.decode().strip()
    if p.returncode != 0:
        return None, f"rc={p.returncode} out={out!r}"
    return " ".join(out.split()), None


def smoke():
    """Один крошечный прогон, чтобы убедиться, что бинарник вообще работает."""
    arr = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    got, err = run_case(arr)
    exp = " ".join(map(str, ref.reference(arr)))
    print(f"smoke input : {' '.join(map(str, arr))}")
    print(f"smoke got   : {got if err is None else err}")
    print(f"smoke expect: {exp}")
    return err is None and got == " ".join(exp.split())


def directed_cases():
    """Вручную подобранные случаи: границы int64, порог 146, обе ветки,
    смена ветки посередине (arr[2]/arr[9] ведь модифицируются циклом)."""
    lo, hi = -(1 << 63), (1 << 63) - 1
    return [
        [0] * 10,
        [1] * 10,
        [-1] * 10,
        [hi] * 10,
        [lo] * 10,
        [lo, hi, 145, 146, 147, 0, -1, 1, 20, 18],          # около порога
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 145],                    # arr[9]=145 -> then
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 146],                    # arr[9]=146 -> else
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 147],
        [0, 0, 1, 0, 0, 0, 0, 0, 0, 200],                    # xor-эффект: (200+1)^1
        [5, 5, 5, 5, 5, 5, 5, 5, 5, 5],
        [-(1 << 62), 1 << 62, 1 << 62, 0, 0, 0, 0, 0, 0, (1 << 62)],  # переполнение в условии
        list(range(10, 0, -1)),                              # 10..1
        [30, 30, 30, 30, 30, 30, 30, 30, 30, 0],              # маска 30
        [18, -18, 18, -18, 18, -18, 18, -18, 18, hi],         # else-ветка + wrap
        [hi, hi, hi, hi, hi, hi, hi, hi, hi, hi],
        [lo, lo, lo, lo, lo, lo, lo, lo, lo, lo],
        [1234567890123456789, -987654321987654321, 42, 43, 44,
         45, 46, 47, 48, 1],
        # длина 15 (array_length + max_length_deviation)
        [7] * 15,
        [-(1 << 63)] * 9 + [145] + [0] * 5,
        [-(1 << 63)] * 9 + [146] + [0] * 5,
    ]


def main():
    n_cases = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    if not build():
        return 11
    if not static_checks():
        return 12
    if not smoke():
        print("!! smoke-тест не прошёл — дальше нет смысла")
        return 13
    print("smoke OK\n")

    rnd = random.Random(0xC0FFEE)
    extremes = [0, -1, 1, (1 << 63) - 1, -(1 << 63), 1 << 62, -(1 << 62),
                145, 146, 147, 30, 18, -18, 20, 128, 255, (1 << 32), -(1 << 32)]
    t0 = time.time()
    npass = nfail = 0
    fails = []
    cov = {"then_only": 0, "else_only": 0, "mixed": 0}
    for k, arr in enumerate(directed_cases()):
        exp_list, branches = ref.reference_with_branches(arr)
        if len(set(branches)) > 1:
            cov["mixed"] += 1
        elif branches[0]:
            cov["then_only"] += 1
        else:
            cov["else_only"] += 1
        got, err = run_case(arr)
        exp = " ".join(map(str, exp_list))
        tag = "DIRECTED"
        if err is not None:
            nfail += 1; fails.append((f"{tag}#{k}", arr, f"ERROR {err}", exp))
        elif got == exp:
            npass += 1
        else:
            nfail += 1; fails.append((f"{tag}#{k}", arr, got, exp))
    print(f"  directed-случаи: {npass + nfail} шт, fail={nfail}", flush=True)

    for k in range(n_cases):
        n = rnd.randint(10, 15)              # array_length=10, deviation=5
        arr = []
        for _ in range(n):
            if rnd.random() < 0.30:
                arr.append(rnd.choice(extremes))
            else:
                arr.append(rnd.randint(-(1 << 63), (1 << 63) - 1))
        exp_list, branches = ref.reference_with_branches(arr)
        # статистика покрытия веток по этому случаю
        if len(set(branches)) > 1:
            cov["mixed"] += 1
        elif branches[0]:
            cov["then_only"] += 1
        else:
            cov["else_only"] += 1
        got, err = run_case(arr)
        exp = " ".join(map(str, exp_list))
        if err is not None:
            nfail += 1
            fails.append((k, arr, f"ERROR {err}", exp))
        elif got == exp:
            npass += 1
        else:
            nfail += 1
            fails.append((k, arr, got, exp))
        if k % 250 == 0 or k == n_cases - 1:
            print(f"  прогресс: {k + 1}/{n_cases} (pass={npass} fail={nfail}, "
                  f"{time.time() - t0:.1f}s)", flush=True)

    print(f"\nитог: pass={npass} fail={nfail} за {time.time() - t0:.1f}s")
    print(f"покрытие веток: {cov}")
    for k, arr, got, exp in fails[:3]:
        print(f"\n--- расход. case #{k} ---\n  input : {' '.join(map(str, arr))}"
              f"\n  got   : {got}\n  expect: {exp}")
    if nfail == 0:
        print("ВСЕ ЛОКАЛЬНЫЕ ТЕСТЫ ПРОЙДЕНЫ")
        return 0
    print(f"ПРОВАЛЕНО ТЕСТОВ: {nfail}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

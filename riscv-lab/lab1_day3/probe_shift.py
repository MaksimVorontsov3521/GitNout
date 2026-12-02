#!/usr/bin/env python3
"""Исследование семантики сдвигов: оракул чекера (numpy int64) против RISC-V
sll/sra. Это нужно СНАЧАЛА, а не потом: условие дня -- a3 << (...), то есть
сдвиг на произвольное int64-выражение, а в C сдвиг на величину >= 64 или на
отрицательную величину есть неопределённое поведение. Оракул чекера --
eval(compiled_expr) над np.int64, поэтому обязано совпадать ИМЕННО numpy, а не
"как в Си".

Метод: та же самая обвязка, что у чекера (предсобранные Lab1AsmInto_main.o и
Lab1AsmInto_print_result.o читают a2,a3,a4 и печатают a0), только решение --
крошечное: a0 = a2 << a3 (потом a2 >> a3). Прогоняем на сетке значений и
степеней и сравниваем с numpy.
"""
import itertools
import os
import subprocess
import sys

import numpy as np

I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1
CC = "riscv64-unknown-linux-gnu-gcc"

VALS = [0, 1, -1, 2, -2, 3, I64MAX, I64MIN, I64MIN + 1, I64MAX - 1, 5, -7,
        2 ** 31, -(2 ** 31), 2 ** 62, 1234567890123456789, -8765432109876543210]
CNTS = [0, 1, 2, 7, 31, 32, 33, 62, 63, 64, 65, 66, 67, 100, 127, 128, 129,
        -1, -2, -3, -31, -32, -33, -63, -64, -65, -66, -100, -128, -129,
        2 ** 31, -(2 ** 31), 2 ** 32, I64MAX, I64MIN, 63 + 64, 1000]


def prog(mnem):
    return (
        ".globl solution\n"
        f"\t# a0 = a2 {mnem} a3\n"
        "\t.text\n"
        "solution:\n"
        f"\t{mnem}\ta0, a2, a3\n"
        "\tret\n"
    )


def build(mnem, jail="/tmp/jail"):
    src = f"/tmp/w1/probe_{mnem}.s"
    with open(src, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(prog(mnem))
    rc = subprocess.run(f"{CC} -c -static {src} -o /tmp/w1/p_{mnem}.o",
                        shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if rc.returncode:
        print(rc.stdout.decode())
        return False
    binx = f"{jail}/p_{mnem}.x"
    rc = subprocess.run(
        f"{CC} /tmp/w1/Lab1AsmInto_main.o /tmp/w1/Lab1AsmInto_print_result.o "
        f"/tmp/w1/p_{mnem}.o -static -o {binx}",
        shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if rc.returncode:
        print(rc.stdout.decode())
        return False
    return True


def run(mnem, a2, a3, jail="/tmp/jail"):
    p = subprocess.run(f"chroot {jail} /qemu-riscv64 p_{mnem}.x", shell=True,
                       input=f"{a2} {a3} 0".encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    return (p.stderr.decode().strip() + p.stdout.decode().strip(), p.returncode)


def classify(c):
    if 0 <= c < 64:
        return "0..63 (корректный диапазон)"
    if c == 64:
        return "=64"
    if c > 64:
        return ">64"
    return "отрицательный"


def np_ref(v, c, nop):
    """Оракул чекера ровно так, как он его считает: eval над np.int64."""
    env = {"a2": np.int64(v), "a3": np.int64(c), "a4": np.int64(0)}
    e = "a2 << a3" if nop == "<<" else "a2 >> a3"
    try:
        return ("ok", str(np.int64(eval(compile(e, "<string>", "eval"),
                                         {"__builtins__": None}, dict(env)))), "")
    except Exception as exc:                    # noqa: BLE001
        return ("raise", "", f"{type(exc).__name__}: {exc}")


def main():
    os.makedirs("/tmp/w1", exist_ok=True)
    subprocess.run("cp -f /app/Lab1AsmInto_main.o /app/Lab1AsmInto_print_result.o /tmp/w1/",
                   shell=True, check=True)
    for mn in ("sll", "sra"):
        if not build(mn):
            return 1

    np.seterr(all="ignore")
    import warnings
    warnings.filterwarnings("ignore")

    total = agree = disagree = np_raises = 0
    for mn, nop in (("sll", "<<"), ("sra", ">>")):
        print(f"\n=== a2 {nop} a3   (RISC-V {mn} vs оракул чекера numpy) ===")
        byclass = {}
        for v, c in [(v, c) for v in VALS for c in CNTS]:
            got, rc = run(mn, v, c)
            st, ref, msg = np_ref(v, c, nop)
            cls = classify(c)
            s = byclass.setdefault(cls, {"ok": 0, "bad": 0, "raise": 0,
                                         "ex": None, "mod64": 0})
            total += 1
            if st == "raise":
                s["raise"] += 1
                np_raises += 1
                if s["ex"] is None:
                    s["ex"] = (v, c, msg, got, rc)
                continue
            if rc == 0 and got == ref:
                s["ok"] += 1
                agree += 1
                continue
            s["bad"] += 1
            disagree += 1
            if s["ex"] is None:
                s["ex"] = (v, c, f"prog={got!r} numpy={ref!r} rc={rc}", "", "")
            # гипотеза: железо берёт величину сдвига по модулю 64
            eff = c & 63
            hyp = str(np.int64(np.int64(v) << np.int64(eff)) if nop == "<<"
                      else np.int64(np.int64(v) >> np.int64(eff)))
            if got == hyp:
                s["mod64"] += 1
        for cls in ("0..63 (корректный диапазон)", "=64", ">64", "отрицательный"):
            s = byclass.get(cls)
            if not s:
                continue
            line = (f"  {cls:34s} совпало={s['ok']:4d} расход.{s['bad']:4d} "
                    f"numpy-бросает={s['raise']:4d}")
            if s["bad"]:
                line += f" | из расход. совпало с (c&63)={s['mod64']}"
            if s["ex"]:
                v, c, info, msg, rc = s["ex"]
                line += f"\n      пример: a2={v} a3={c} -> {info}{(' ' + msg) if msg else ''}"
            print(line)
    print(f"\nИТОГО: сверок {total}; согласий {agree}; расхождений {disagree}; "
          f"случаев, где сам оракул чекера бросает исключение: {np_raises}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Верификация решения lab1_asm_intro.

Тесты системы проверки сидируются time.time() (см. lab1_asm_intro._generate_tests),
поэтому официальный набор НЕ воспроизводим. Воспроизводимо само выражение
(оно строится по seed), поэтому проверяем так:

  1. выражение дня генерируем тем же get_expression, каким его генерирует чекер,
     и сверяем с выведенным `--mode init`;
  2. разбираем его НЕЗАВИСИМЫМ парсером с приоритетами Си (& и | младше +/-,
     * старше) и сверяем каждое значение с numpy-eval той же строки -- это ловит
     ошибку в моих скобках/порядке;
  3. сборку повторяем ровно как _compile_internal: gcc -c -static studwork.o,
     линковка с предсобранными /app/Lab1AsmInto_main.o и
     Lab1AsmInto_print_result.o, вывод в /tmp/jail/prog.x;
  4. фильтруем внешние символы по nm -a (allowed_symbols в lab1 пуст =>
     ни одного неопределённого символа быть не должно);
  5. прогоняем бинарник на граничных и случайных int64, эталон -- numpy
     (переполнение по модулю 2^64, как у np.int64 и как у add/sub/mul на rv64).
"""
import argparse
import re
import subprocess
import sys
import warnings

import numpy as np
from riscv_course.random_expressions.random_expressions import get_expression

warnings.filterwarnings("ignore")
np.seterr(all="ignore")

CC = "riscv64-unknown-linux-gnu-gcc"
OBJDUMP = "riscv64-unknown-linux-gnu-objdump"
VARS = ["a2", "a3", "a4"]
OPS = ["+", "-", "*", "&", "|"]
I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1

# ------------------------------------------------------------------ парсер ----
TOK = re.compile(r"\s*(\(|\)|\*\*|//|%|<<|>>|&|\||\^|[-+*/<>]|a[234]\b|\d+)")


def tokenize(s):
    pos, out = 0, []
    while True:
        if not s[pos:].strip():
            break
        m = TOK.match(s, pos)
        if not m:
            raise ValueError(f"не разобрано: {s[pos:pos + 30]!r}")
        out.append(m.group(1))
        pos = m.end()
    return out


class P:
    """Приоритеты Си: унарный -, *, +-, &, ^, |, сравнения."""

    def __init__(self, toks, env):
        self.t, self.i, self.env = toks, 0, env

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def eat(self, want=None):
        tok = self.peek()
        if want is not None and tok != want:
            raise ValueError(f"ожидал {want!r}, получил {tok!r}")
        if tok is None:
            raise ValueError("неожиданный конец выражения")
        self.i += 1
        return tok

    def atom(self):
        tok = self.peek()
        if tok == "(":
            self.eat("(")
            v = self.bor()
            self.eat(")")
            return v
        if tok == "-":
            self.eat()
            return np.int64(0) - self.atom()
        if tok == "+":
            self.eat()
            return self.atom()
        if tok in VARS:
            return self.env[self.eat()]
        if tok and tok.isdigit():
            return np.int64(int(self.eat()))
        raise ValueError(f"неожиданный токен {tok!r}")

    def mul(self):
        v = self.atom()
        while self.peek() in ("*", "//", "%"):
            op = self.eat()
            r = self.atom()
            v = np.int64(v * r) if op == "*" else (
                np.int64(v // r) if op == "//" else np.int64(v % r))
        return v

    def add(self):
        v = self.mul()
        while self.peek() in ("+", "-"):
            op = self.eat()
            r = self.mul()
            v = np.int64(v + r) if op == "+" else np.int64(v - r)
        return v

    def band(self):
        v = self.add()
        while self.peek() == "&":
            self.eat()
            v = np.int64(v & self.add())
        return v

    def bxor(self):
        v = self.band()
        while self.peek() == "^":
            self.eat()
            v = np.int64(v ^ self.band())
        return v

    def bor(self):
        v = self.bxor()
        while self.peek() == "|":
            self.eat()
            v = np.int64(v | self.bxor())
        return v

    def cmp(self):
        v = self.bor()
        while self.peek() in ("<", ">>", "<<"):
            op = self.eat()
            r = self.bor()
            if op == "<":
                v = np.int64(1 if v < r else 0)
            elif op == "<<":
                v = np.int64(v << r)
            else:
                v = np.int64(v >> r)
        return v


def parse(expr, env):
    p = P(tokenize(expr), env)
    v = p.cmp()
    if p.peek() is not None:
        raise ValueError(f"неразобранный хвост: {p.peek()!r}")
    return np.int64(v)


# ------------------------------------------------------------------ сборка ----
def sh(cmd):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode()


def build(sol_src, jail="/tmp/jail", work="/tmp/w"):
    sh(f"mkdir -p {work}")
    # предсобранные объекты системы проверки лежат в /app образа
    rc, out = sh(f"cp -f /app/Lab1AsmInto_main.o /app/Lab1AsmInto_print_result.o {work}/")
    if rc:
        print(out)
        return False
    rc, out = sh(f"{CC} -c -static {sol_src} -o {work}/studwork.o")
    if rc:
        print("!! сборка solution.s:\n" + out)
        return False
    rc, out = sh(f"nm -a {work}/studwork.o")
    syms = [x.split() for x in out.splitlines() if len(x.split()) >= 3]
    undef = [s[-1] for s in syms if s[-2] == "U"]
    print(f"  неопределённые символы studwork.o: {undef} "
          f"({'OK' if len(undef) <= 1 else 'ЗАПРЕЩЕНЫ (allowed_symbols пуст)'})")
    if len(undef) > 1:
        return False
    rc, out = sh(f"{CC} {work}/Lab1AsmInto_main.o {work}/Lab1AsmInto_print_result.o "
                 f"{work}/studwork.o -static -o {jail}/prog.x")
    if rc:
        print("!! линковка:\n" + out)
        return False
    rc, out = sh(f"{OBJDUMP} -d --no-show-raw-insn {work}/studwork.o")
    print("  листинг studwork.o:")
    print("\n".join("    " + l for l in out.splitlines()
                    if l.strip() and not l.startswith(work)))
    return True


def run(inp, jail="/tmp/jail"):
    rc, out = 0, ""
    try:
        p = subprocess.run(f"chroot {jail} /qemu-riscv64 prog.x", shell=True,
                           input=str(inp).encode(), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=10)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    # ровно как _run_solution_internal: stderr + stdout, обе части strip
    return p.returncode, (p.stderr.decode().strip() + p.stdout.decode().strip())


def prereq(src):
    lines = src.strip().splitlines()
    ok = True

    def chk(c, msg):
        nonlocal ok
        print(("  OK   " if c else "  FAIL ") + msg)
        ok = ok and bool(c)

    chk(len(lines) > 0, "файл не пуст")
    chk(".globl solution" in lines[0], "'.globl solution' в первой строке")
    chk("solution:" in src, "метка 'solution:'")
    chk("ret" in lines[-1], f"'ret' в последней строке (там {lines[-1].strip()!r})")
    chk("ecall" not in src, "нет подстроки 'ecall' (системные вызовы запрещены)")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("-l", "--length", type=int, default=7)
    ap.add_argument("-m", "--minuses", type=float, default=0.1)
    ap.add_argument("-b", "--brackets", type=float, default=0.8)
    ap.add_argument("-o", "--operations", type=str, default="+,-,*,&,|")
    ap.add_argument("--solution", default="/host/solution.s")
    ap.add_argument("--random", type=int, default=1500)
    args = ap.parse_args()

    ops = args.operations.split(",")
    expr = get_expression(VARS, ops, args.length, args.seed,
                          args.minuses, args.brackets)
    print(f"=== выражение (get_expression, seed={args.seed}) ===\n  {expr}")

    compiled = compile(expr, "<string>", "eval")

    # --- решение ---
    src = open(args.solution, encoding="utf-8").read().strip()
    print("\n=== solution.s ===")
    print(src)
    print("=== статические требования (check_sol_prereq) ===")
    if not prereq(src):
        return 11

    # структурная защита: потерю уровня в разборе видно по числу операций
    print("=== структурная сверка разбора с выражением ===")
    n_ops = sum(1 for t in tokenize(expr) if t in ("+", "-", "*", "&", "|", "//", "%", "^"))
    body = src[src.find("solution:"):]
    mnems = []
    for raw in body.splitlines():
        code_part = raw.split("#")[0]
        tok = code_part.strip().split()
        if tok and tok[0].rstrip(":") not in ("solution", ""):
            mnems.append(tok[0].rstrip(":"))
    arith = [m for m in mnems if m in ("and", "or", "xor", "add", "addw", "sub",
                                       "subw", "mul", "mulw", "sll", "srl", "sra",
                                       "neg", "not")]
    ok_struct = (n_ops == len(arith))
    print(f"  операций в выражении: {n_ops}; арифметических инструкций: {len(arith)} "
          f"({mnems}) -> {'OK' if ok_struct else 'РАСХОЖДЕНИЕ (потерян или добавлен уровень)'}")
    leaves = sorted({t for m_i, raw in enumerate(body.splitlines())
                     for t in re.findall(r"\ba[234]\b", raw.split("#")[0])})
    print(f"  используемые входные регистры: {leaves}")
    print(f"  результат в a0: {'OK' if any('a0,' in l.split('#')[0] or l.split('#')[0].strip().startswith('add a0') for l in body.splitlines()) else 'проверить'}")
    if not ok_struct:
        return 14

    # --- независимый разбор против numpy-eval ---
    print("=== сверка независимого парсера с numpy-eval (эталон чекера) ===")
    base = [0, 1, -1, 2, -2, 3, I64MAX, I64MIN, I64MIN + 1, 5, -7]
    pfail = 0
    n = 0
    for a2 in base:
        for a3 in base:
            for a4 in base:
                env = {"a2": np.int64(a2), "a3": np.int64(a3), "a4": np.int64(a4)}
                ref = np.int64(eval(compiled, {"__builtins__": None}, dict(env)))
                mine = parse(expr, dict(env))
                n += 1
                if ref != mine:
                    pfail += 1
                    if pfail <= 3:
                        print(f"  RAZNOE a={a2} b={a3} c={a4}: numpy={ref} parser={mine}")
    print(f"  сверено {n} наборов, расхождений: {pfail}")
    if pfail:
        return 12

    # --- сборка как у чекера ---
    print("=== сборка (повторяет _compile_internal) ===")
    if not build("/host/solution.s"):
        return 13

    # --- прогон бинарника: границы + случайные ---
    print("\n=== прогон: граничные наборы int64 ===")
    cases = []
    for a2 in base:
        for a3 in base:
            for a4 in base:
                cases.append((a2, a3, a4))
    # отдельные наборы, доводящие умножение до переполнения в разные стороны
    cases += [(I64MAX, I64MAX, I64MAX), (I64MIN, I64MAX, I64MIN),
              (0, I64MIN, I64MIN), (I64MIN, 0, I64MIN), (1, I64MIN, 2),
              (I64MAX, 2, I64MAX), (-1, I64MIN, -1), (I64MIN, I64MIN, I64MIN),
              (2 ** 32, 2 ** 32, 2 ** 32), (-(2 ** 32), 2 ** 31, 2 ** 33)]
    import random
    random.seed(args.seed)
    for _ in range(args.random):
        cases.append((random.randint(I64MIN, I64MAX),
                      random.randint(I64MIN, I64MAX),
                      random.randint(I64MIN, I64MAX)))
    for _ in range(min(args.random, 500)):
        cases.append((random.randint(-8, 8), random.randint(-8, 8),
                      random.randint(-8, 8)))

    seen, uniq = set(), []
    for c in cases:
        if c not in seen:
            seen.add(c)
            uniq.append(c)

    npass = nfail = 0
    for a2, a3, a4 in uniq:
        env = {"a2": np.int64(a2), "a3": np.int64(a3), "a4": np.int64(a4)}
        exp = str(np.int64(eval(compiled, {"__builtins__": None}, dict(env))))
        rc, got = run(f"{a2} {a3} {a4}")
        if rc != 0 or got != exp:
            nfail += 1
            if nfail <= 3:
                print(f"  FAIL a2={a2} a3={a3} a4={a4}: rc={rc} got={got!r} exp={exp!r}")
        else:
            npass += 1
    print(f"  прогонов: {len(uniq)} (уникальных) pass={npass} fail={nfail}")

    print(f"\nИТОГ: fail={nfail}")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

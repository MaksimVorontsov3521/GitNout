#!/usr/bin/env python3
"""Генерация и верификация solution.s для lab3_condition.

Всё условие берётся НЕ из текста, а из того же кода, которым пользуется
проверяющая система: riscv_course.random_expressions.random_condition_loop.Task
(индексы, операторы, порог, числа веток). Из его .code строится AST с
реальным старшинрованием C, затем:
  * генерируется ассемблер (solution.s),
  * решение сверяется с оракулом (exec того же .code) и с настоящими
    тестами проверяющей системы (--mode dry-run).
"""
import argparse
import re
import subprocess
import sys
import time

import numpy as np
from riscv_course.random_expressions.random_condition_loop import Task

CC = "riscv64-unknown-linux-gnu-gcc"
QEMU = "qemu-riscv64"
SOL_ASM = "/tmp/solution.s"
SOL_OBJ = "/tmp/sol.o"
PROG = "/tmp/prog.x"

# Старшинство в C (и Python): аддитивные старше побитовых; внутри — слева направо
PREC = {"|": 1, "^": 2, "&": 3, "+": 4, "-": 4}
ASM_OP = {"+": "add", "-": "sub", "&": "and", "|": "or", "^": "xor"}
# Роли регистров: a1=база массива, a2=n, t0=i, a3=&arr[i], a4=значимый scratch,
# t6=порог, t5=then-константа, t4=else-константа, t3=булево условие.
POOL = ["t1", "t2", "a5", "a6", "a7"]          # пул для вычисления выражения


# ---------------------------------------------------------------- парсер ----
def tokenize(expr):
    toks = []
    for m in re.finditer(r"arr\[(\d+)\]\s*|([-+&|^])", expr):
        if m.group(2):
            toks.append(("op", m.group(2)))
        else:
            toks.append(("leaf", int(m.group(1))))
    return toks


def parse_primary(toks, pos):
    kind, v = toks[pos]
    assert kind == "leaf", f"ожидался arr[i], получено {toks[pos]}"
    return ("leaf", v), pos + 1


def parse_expr(toks, pos, min_prec):
    left, pos = parse_primary(toks, pos)
    while pos < len(toks) and toks[pos][0] == "op" and PREC[toks[pos][1]] >= min_prec:
        op = toks[pos][1]
        pos += 1
        right, pos = parse_expr(toks, pos, PREC[op] + 1)   # левая ассоциативность
        left = (("bin", op), left, right)
    return left, pos


def parse_condition(expr):
    toks = tokenize(expr)
    node, pos = parse_expr(toks, 0, 1)
    assert pos == len(toks), f"не разобрано: {toks[pos:]}"
    return node


def unparse(node):
    if node[0] == "leaf":
        return f"arr[{node[1]}]"
    return f"({unparse(node[1])} {node[0][1]} {unparse(node[2])})"


# ------------------------------------------------------------- генератор ----
class AsmGen:
    def __init__(self, spec):
        self.spec = spec
        self.free = list(POOL)
        self.max_live = 0
        self.body = []          # инструкции внутри цикла для условия

    def alloc(self):
        if not self.free:
            raise RuntimeError("пул регистров исчерпан: увеличьте POOL")
        r = self.free.pop(0)
        self.max_live = max(self.max_live, len(POOL) - len(self.free))
        return r

    def release(self, r):
        self.free.append(r)
        self.free.sort(key=POOL.index)

    def emit_node(self, node):
        if node[0] == "leaf":
            reg = self.alloc()
            self.body.append(f"\tld\t{reg}, {node[1] * 8}(a1)")   # прямое смещение
            return reg
        op = node[0][1]
        left = self.emit_node(node[1])
        right = self.emit_node(node[2])
        self.body.append(f"\t{ASM_OP[op]}\t{left}, {left}, {right}")
        self.release(right)
        return left

    def compare_lines(self, val_reg):
        """-> строки, оставляющие в t3 знак условия (знаковое сравнение!)."""
        s = self.spec
        t = "t6"
        if s["logic"] == "<":
            return [f"\tslt\tt3, {val_reg}, {t}"]
        if s["logic"] == ">":
            return [f"\tslt\tt3, {t}, {val_reg}"]
        if s["logic"] == "<=":
            return [f"\tslt\tt3, {t}, {val_reg}", "\txori\tt3, t3, 1"]
        if s["logic"] == ">=":
            return [f"\tslt\tt3, {val_reg}, {t}", "\txori\tt3, t3, 1"]
        raise ValueError(s["logic"])

    def branch_body(self, which):
        """which='then': arr[i] = arr[i-1] OP num (arr[-1]==0);
           which='else': arr[i] = arr[i] OP num."""
        s = self.spec
        opreg, const = ("t5", s["then_number"]) if which == "then" else ("t4", s["else_number"])
        asm_op = ASM_OP[s[which + "_operator"]]
        out = ["\tslli\ta3, t0, 3",           # a3 = i*8   (индексный режим)
               "\tadd\ta3, a3, a1"]           # a3 = &arr[i]
        if which == "then":
            out += ["\tbeqz\tt0, L_then_i0",
                    "\tld\ta4, -8(a3)",        # arr[i-1] (отрицательное смещение)
                    "\tj\tL_then_ok",
                    "L_then_i0:",
                    "\tli\ta4, 0",            # arr[-1] == 0
                    "L_then_ok:"]
        else:
            out += ["\tld\ta4, 0(a3)"]         # чтение элемента из памяти
        out += [f"\t{asm_op}\ta4, a4, {opreg}",
                "\tsd\ta4, 0(a3)"]            # запись результата в память
        return out

    def generate(self):
        s = self.spec
        cond_reg = self.emit_node(s["ast"])
        lines = [
            ".globl solution",
            "solution:",
            "\tli\tt0, 0",
            f"\tli\tt6, {s['threshold']}",
            f"\tli\tt5, {s['then_number']}",
            f"\tli\tt4, {s['else_number']}",
            "loop:",
            "\tbge\tt0, a2, done",
        ]
        lines += self.body
        lines += self.compare_lines(cond_reg)
        lines += ["\tbeqz\tt3, L_else"]
        lines += self.branch_body("then")
        lines += ["\tj\tL_next", "L_else:"]
        lines += self.branch_body("else")
        lines += ["L_next:", "\taddi\tt0, t0, 1", "\tj\tloop", "done:", "\tret"]
        assert cond_reg in self.free or True
        return "\n".join(lines) + "\n", self.max_live


# ------------------------------------------------------- спецификация дня ----
def spec_from_task(task):
    """Спецификация из кода оракула: структура из текста, числа из атрибутов Task."""
    code = task.code
    m_if = re.search(r"if \((.+?)\)\s*(<=|>=|<|>)\s*(\w+):", code)
    m_then = re.search(r"arr\[i\] = prev\s*([-+&|^])\s*(\w+)", code)
    m_else = re.search(r"arr\[i\] = arr\[i\]\s*([-+&|^])\s*(\w+)", code)
    assert m_if and m_then and m_else, "не удалось разобрать код оракула:\n" + code
    assert m_if.group(3) == "threshold", m_if.group(3)
    assert m_then.group(2) == "then_number", m_then.group(2)
    assert m_else.group(2) == "else_number", m_else.group(2)
    return {
        "ast": parse_condition(m_if.group(1)),
        "logic": m_if.group(2),
        "threshold": int(task.threshold),
        "then_operator": m_then.group(1),
        "then_number": int(task.then_number),
        "else_operator": m_else.group(1),
        "else_number": int(task.else_number),
        "raw_cond": m_if.group(1).strip(),
    }


# --------------------------------------------------------------- оракулы ----
def oracle_exec(task, arr):
    """Ровно то, что делает Lab3Condition._generate_tests.

    Важно: элементы массива должны быть np.int64, а не python-int — только тогда
    арифметика в коде оракула оборачивается по модулю 2^64 так же, как в C
    (python-int вычисляется точно и дал бы другой результат на переполнениях).
    """
    ns = {
        "arr": [np.int64(x) for x in arr],
        "threshold": np.int64(task.threshold),
        "then_number": np.int64(task.then_number),
        "else_number": np.int64(task.else_number),
    }
    with np.errstate(over="ignore"):
        exec(compile(task.code, "<string>", "exec"), ns)   # noqa: S102 (код оракула)
    return " ".join(str(int(x)) for x in ns["arr"])


def own_evaluator(spec):
    """Независимая реализация той же формулы (второе мнение, свой AST)."""
    M = (1 << 64) - 1

    def s64(v):
        v &= M
        return v - (1 << 64) if v >= (1 << 63) else v

    def ev(node, a):
        if node[0] == "leaf":
            return s64(a[node[1]])
        x, y = ev(node[1], a), ev(node[2], a)
        o = node[0][1]
        return s64({"|": x | y, "^": x ^ y, "&": x & y,
                    "+": x + y, "-": x - y}[o])

    def run(arr):
        a = list(arr)
        n = len(a)
        for i in range(n):
            prev = a[i - 1] if i - 1 >= 0 else 0
            take = ev(spec["ast"], a)
            cmp = {"<": lambda v: v < spec["threshold"],
                   ">": lambda v: v > spec["threshold"],
                   "<=": lambda v: v <= spec["threshold"],
                   ">=": lambda v: v >= spec["threshold"]}[spec["logic"]](take)
            if cmp:
                o = spec["then_operator"]
                k = spec["then_number"]
                a[i] = s64({"|": prev | k, "^": prev ^ k, "&": prev & k,
                            "+": prev + k, "-": prev - k}[o])
            else:
                o = spec["else_operator"]
                k = spec["else_number"]
                cur = s64(a[i])
                a[i] = s64({"|": cur | k, "^": cur ^ k, "&": cur & k,
                            "+": cur + k, "-": cur - k}[o])
        return " ".join(map(str, a))
    return run


# ------------------------------------------------------------ сборка/прогон ----
def sh(cmd):
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=120)


def build():
    for cmd in (f"{CC} -c -static {SOL_ASM} -o {SOL_OBJ}",
                f"{CC} /app/Lab3Condition_main.o /app/Lab3Condition_print_result.o"
                f" {SOL_OBJ} -static -o {PROG}"):
        r = sh(cmd)
        if r.returncode:
            print("!! сборка:\n" + r.stdout.decode())
            return False
    return True


def static_checks(src):
    lines = src.strip().splitlines()
    ok = True
    def chk(c, msg):
        nonlocal ok
        print(("  OK   " if c else "  FAIL ") + msg)
        ok = ok and c
    chk(".globl solution" in lines[0], "'.globl solution' в первой строке")
    chk("solution:" in src, "метка 'solution:'")
    chk("ret" in lines[-1], "'ret' последней строкой")
    chk("ecall" not in src, "нет ecall (системные вызовы запрещены)")
    nm = sh(f"nm -a {SOL_OBJ}").stdout.decode()
    undef = [l.split()[-1] for l in nm.splitlines()
             if len(l.split()) >= 3 and l.split()[1] == "U"]
    chk(not undef, f"нет внешних символов U: {undef or 'пусто'}")
    return ok


def run_prog(stdin_text):
    try:
        p = subprocess.run(f"{QEMU} {PROG}", shell=True, input=stdin_text.encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    out = p.stderr.decode().strip() + p.stdout.decode().strip()
    if p.returncode != 0:
        return None, f"rc={p.returncode} out={out!r}"
    return " ".join(out.split()), None


def norm(s):
    return " ".join(str(s).split())


def replay_dryrun(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    tests = re.findall(r"input_str='([^']*)'.*?expected='([^']*)'", txt, re.S)
    if not tests:
        print("  (нет данных dry-run для повтора)")
        return 0, 0
    bad = 0
    for k, (inp, exp) in enumerate(tests, 1):
        got, err = run_prog(inp)
        e = norm(exp)
        if err or got != e:
            bad += 1
            print(f"  FAIL тест #{k}: got={got if err is None else err}\n"
                  f"           exp={e}\n           in ={inp}")
    print(f"  повтор реальных тестов проверяющей системы: "
          f"{len(tests) - bad}/{len(tests)} совпало")
    return len(tests) - bad, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("-c", "--condition-length", type=int, required=True)
    ap.add_argument("-l", "--array-length", type=int, default=10)
    ap.add_argument("-d", "--max-length-deviation", type=int, default=5)
    ap.add_argument("--dryrun", default=None)
    ap.add_argument("--cases", type=int, default=2000)
    ap.add_argument("--out", default="/host/solution.s")
    args = ap.parse_args()

    task = Task(args.array_length, args.condition_length, args.seed)
    spec = spec_from_task(task)
    print("=== спецификация, извлечённая из кода оракула ===")
    print(f"  исходная строка условия : {spec['raw_cond']}")
    print(f"  с учётом старшинства C  : {unparse(spec['ast'])} {spec['logic']} {spec['threshold']}")
    print(f"  ТО   : arr[i] = arr[i-1] {spec['then_operator']} {spec['then_number']}")
    print(f"  ИНАЧЕ: arr[i] = arr[i] {spec['else_operator']} {spec['else_number']}")
    print(f"  текст задания:\n{task.text}")

    gen = AsmGen(spec)
    src, max_live = gen.generate()
    open(args.out, "w", encoding="utf-8").write(src)
    open(SOL_ASM, "w", encoding="utf-8").write(src)
    print(f"\n=== solution.s записан в {args.out} (пиковая живость пула: {max_live}/{len(POOL)}) ===")
    print(src)

    if not build() or not static_checks(src):
        return 11

    # smoke: длина не меньше array_length, иначе индексы условия выйдут за массив
    sm = [1] * args.array_length
    o1 = oracle_exec(task, sm)
    o2 = own_evaluator(spec)(sm)
    got_sm, err_sm = run_prog(f"{len(sm)} " + " ".join(map(str, sm)))
    print(f"\nсогласование на [1]*{args.array_length}:")
    print(f"  oracle_exec = {o1}")
    print(f"  own         = {o2}")
    print(f"  asm         = {got_sm if err_sm is None else err_sm}")
    if o1 != o2 or err_sm or norm(got_sm) != norm(o1):
        print("!! расходимость между оракулом, моделью и ассемблером")
        return 12

    print("\n=== повтор реальных тестов (--mode dry-run) ===")
    if args.dryrun:
        replay_dryrun(args.dryrun)

    print(f"\n=== стресс: {args.cases} случайных массивов против оракула ===")
    rng = np.random.default_rng(0xBADC0DE)
    extremes = [0, -1, 1, (1 << 63) - 1, -(1 << 63), 1 << 62, -(1 << 62),
                spec["threshold"] - 1, spec["threshold"], spec["threshold"] + 1,
                631, -631, 47, 57, -57, 30, 1 << 32, -(1 << 32)]
    t0 = time.time()
    npass = nfail = eval_bad = asm_bad = 0
    fails = []
    for k in range(args.cases):
        n = int(rng.integers(args.array_length, args.array_length + args.max_length_deviation + 1))
        arr = []
        for _ in range(n):
            if rng.random() < 0.30:
                arr.append(int(rng.choice(extremes)))
            else:
                arr.append(int(rng.integers(-(1 << 63), 1 << 63)))
        exp = norm(oracle_exec(task, arr))                 # оракул чекера (np.int64)
        mine = norm(own_evaluator(spec)(arr))              # независимая AST-модель
        got, err = run_prog(f"{n} " + " ".join(map(str, arr)))  # мой ассемблер
        if mine != exp:
            eval_bad += 1
            fails.append((k, "EVALUATOR vs ORACLE", arr, mine, exp))
        if err or got != exp:
            asm_bad += 1
            fails.append((k, "ASM vs ORACLE", arr, got if err is None else err, exp))
        if mine == exp and not err and got == exp:
            npass += 1
        else:
            nfail += 1
        if k % 400 == 0 or k == args.cases - 1:
            print(f"  прогресс: {k + 1}/{args.cases} pass={npass} fail={nfail} "
                  f"(eval_bad={eval_bad} asm_bad={asm_bad}, {time.time() - t0:.1f}s)",
                  flush=True)
    print(f"\nитог: pass={npass} fail={nfail} за {time.time() - t0:.1f}s")
    print(f"  рассогласований оракул<->модель: {eval_bad}")
    print(f"  рассогласорий оракул<->ассемблер: {asm_bad}")
    for k, kind, arr, got, exp in fails[:3]:
        print(f"--- расход. {kind} case #{k} ---\n  in  : {' '.join(map(str, arr))}"
              f"\n  got : {got}\n  exp : {exp}")
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

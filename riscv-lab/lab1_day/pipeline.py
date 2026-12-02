#!/usr/bin/env python3
"""Верификация решения lab1_asm_intro (суточное, SEED = годмесяцдень по МСК).

Почему нельзя полагаться только на официальные тесты:
Lab1AsmInto._generate_tests вызывает random.seed(int(time.time())) -- набор
тестов НЕ ВОСПРОИЗВОДИМ ни по seed, ни иначе. Воспроизводимо только само
выражение (get_expression сидируется self.seed). Поэтому проверка такая:

  1. условие дня генерируется ТЕМ ЖЕ объектом Lab1AsmInto, что использует
     --mode check, и сверяется с прямым вызовом get_expression;
  2. разбор выражения делает НЕЗАВИСИМЫЙ парсер с приоритетами и
     ассоциативностью C; он сверяется с numpy-eval той же строки (это ровно
     тот оракул, что в _generate_tests: eval(compiled_expr) над np.int64) на
     исчерпывающей сетке значений;
  3. решение ГЕНЕРИРУЕТСЯ из разобранного дерева (post-order во временные
     регистры, корень пишет в a0), поэтому "порядок операций в Си" обеспечен
     конструктивно, а не ручной расстановкой скобок;
  4. пререквизит, сборка и официальные тесты проходятся РЕАЛЬНЫМИ методами
     класса (check_sol_prereq, compile -> _compile_internal, run_tests);
  5. затем независимое покрытие: граничная сетка int64, мутационный набор
     (каждая поломка обязана быть отличима) и синтетические пробы старшинств
     и унарного минуса, которых в самом условии нет.

Особенности протокола lab1, учтённые здесь:
  * check_sol_prereq ищет подстроку 'ecall' по ВСЕМУ тексту решения, включая
    комментарии, поэтому это слово не встречается нигде в файле;
  * ret обязан быть в ПОСЛЕДНЕЙ строке (lines[-1]);
  * allowed_symbols пуст => ни одного неопределённого символа;
  * int64: add/sub/mul на rv64 заворачиваются по модулю 2**64 точно как
    np.int64; &,|,^ в Python для отрицательных дают тот же результат, что и
    в 64-битном дополнительном коде (ответ всё равно маскируется mask64).
"""
import argparse
import itertools
import os
import random
import re
import subprocess
import sys
import warnings

import numpy as np
from riscv_course.lab1_asm_intro.lab1_asm_intro import Lab1AsmInto
from riscv_course.random_expressions.random_expressions import get_expression

warnings.filterwarnings("ignore")
np.seterr(all="ignore")

VARS = ["a2", "a3", "a4"]
I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1
M64 = 2 ** 64

# приоритеты C: больше = сильнее. & , ^ , | МЛАДШЕ аддитивных, аддитивные
# младше множительных -- на этом чаще всего и ломается ручная расстановка скобок
PREC = {"|": 1, "^": 2, "&": 3, "+": 4, "-": 4, "*": 5}
# правдоподобная ошибка студента: считать побитовые старше аддитивных
FAKE_PREC = {"|": 9, "^": 9, "&": 9, "+": 4, "-": 4, "*": 5}
MNEM = {"+": "add", "-": "sub", "*": "mul", "&": "and", "|": "or", "^": "xor"}
UNSUPPORTED = ["//", "%", "<<", ">>", "<", "**"]
ALL_BIN_OPS = set(PREC) | set(UNSUPPORTED)
TEMP_REGS = ["t0", "t1", "t2", "t3", "t4", "t5", "t6"]


def mask64(x):
    """Python-int -> signed int64 (заворот по модулю 2**64)."""
    x &= (M64 - 1)
    return x - M64 if x >= 2 ** 63 else x


# ------------------------------------------------------------------ разбор ----
TOK = re.compile(r"\s*(\(|\)|//|%|<<|>>|&|\||\^|[-+*/<>]|\*\*|a[234]\b|\d+)")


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


class Parser:
    """Precedence climbing. Узлы: ('var', имя), ('const', число), ('neg', x),
    ('bin', оп, лев, прав). Все бинарные операции C в нашем наборе -- левые
    ассоциативности, поэтому правое поддерево берётся на уровень старше."""

    def __init__(self, toks, prec=None):
        self.t, self.i, self.prec = toks, 0, (prec if prec is not None else PREC)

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
            v = self.level(0)
            self.eat(")")
            return v
        if tok == "-":
            self.eat()
            return ("neg", self.atom())
        if tok == "+":
            self.eat()
            return self.atom()
        if tok in VARS:
            return ("var", self.eat())
        if tok is not None and tok.isdigit():
            return ("const", int(self.eat()))
        raise ValueError(f"неожиданный токен {tok!r}")

    def level(self, min_prec):
        left = self.atom()
        while True:
            tok = self.peek()
            if tok is None or tok not in self.prec or self.prec[tok] < min_prec:
                return left
            self.eat()
            right = self.level(self.prec[tok] + 1)   # левая ассоциативность
            left = ("bin", tok, left, right)


def parse_expr(s, prec=None):
    p = Parser(tokenize(s), prec)
    ast = p.level(0)
    if p.peek() is not None:
        raise ValueError(f"неразобранный хвост: {p.peek()!r}")
    return ast


def unparse(n):
    if n[0] in ("var", "const"):
        return str(n[1])
    if n[0] == "neg":
        return f"(-{unparse(n[1])})"
    return f"({unparse(n[2])} {n[1]} {unparse(n[3])})"


def iter_nodes(n):
    yield n
    if n[0] == "neg":
        yield from iter_nodes(n[1])
    elif n[0] == "bin":
        yield from iter_nodes(n[2])
        yield from iter_nodes(n[3])


def all_ops(n):
    return sorted({x[1] for x in iter_nodes(n) if x[0] == "bin"})


def n_ops(n):
    return sum(1 for x in iter_nodes(n) if x[0] in ("bin", "neg"))


def model_eval(ast, env):
    """НЕЗАВИСИМЫЙ оракул: чистый Python, int64 с заворотом, без numpy."""
    def ev(node):
        kind = node[0]
        if kind == "const":
            return mask64(node[1])
        if kind == "var":
            return env[node[1]]
        if kind == "neg":
            return mask64(-ev(node[1]))
        op, lv, rv = node[1], ev(node[2]), ev(node[3])
        if op == "+":
            return mask64(lv + rv)
        if op == "-":
            return mask64(lv - rv)
        if op == "*":
            return mask64(lv * rv)
        if op == "&":
            return mask64(lv & rv)
        if op == "|":
            return mask64(lv | rv)
        if op == "^":
            return mask64(lv ^ rv)
        raise ValueError(f"операция {op!r} не поддерживается")

    return ev(ast)


# ------------------------------------------------------------ мутации AST ----
def map_ops(node, m):
    if node[0] == "bin":
        return ("bin", m.get(node[1], node[1]),
                map_ops(node[2], m), map_ops(node[3], m))
    if node[0] == "neg":
        return ("neg", map_ops(node[1], m))
    return node


def mutant_ast(kind, ast, expr):
    k = kind[0]
    if k == "opmap":
        return map_ops(ast, kind[1])
    if k == "drop_root":
        return ast[2] if ast[0] == "bin" else ast
    if k == "swap":
        if ast[0] == "bin":
            return ("bin", ast[1], ast[3], ast[2])
        return ast
    if k == "prec":
        # та же строка условия, но разобранная с ложным старшинством:
        # ровно та ошибка, которую делает человек, расставляя скобки руками
        return parse_expr(expr, prec=FAKE_PREC)
    if k == "dest":
        return ast
    raise ValueError(kind)


def differs(mast, ast, sets):
    """Меняет ли мутация хотя бы одно значение (иначе она тождественна)."""
    for a2, a3, a4 in sets:
        env = {"a2": mask64(a2), "a3": mask64(a3), "a4": mask64(a4)}
        if model_eval(mast, env) != model_eval(ast, env):
            return True
    return False


# ------------------------------------------------------------------ эмиттер ----
class Pool:
    def __init__(self, regs):
        self.regs = list(regs)
        self.free = list(regs)

    def alloc(self):
        if not self.free:
            raise RuntimeError(f"пул регистров исчерпан: {self.regs}")
        return self.free.pop(0)

    def release(self, r):
        if r in self.regs and r not in self.free:
            self.free.append(r)
            self.free.sort(key=self.regs.index)


def emit(ast, dest="a0"):
    """post-order: листья НЕ копируются -- a2/a3/a4 читаются напрямую как
    источники; каждый внутренний узел пишет во временный регистр, КОРЕНЬ
    пишет в dest (по умолчанию a0 -- результат по условию)."""
    pool = Pool(TEMP_REGS)
    body = []

    def child(node):
        # лист-переменную НЕ копируем: a2/a3/a4 — caller-saved входы, их можно
        # читать как источник напрямую, не расходуя временный регистр. Копия
        # (`mv`) нужна была только в векторной лабе, где регистры перезаписываются.
        if node[0] == "var":
            return node[1]
        r = pool.alloc()
        go(node, r)
        return r

    def go(node, dst):
        kind = node[0]
        if kind == "const":
            body.append(f"\tli\t{dst}, {node[1]}")
            return
        if kind == "var":
            if node[1] != dst:
                body.append(f"\tmv\t{dst}, {node[1]}")
            return
        if kind == "neg":
            src = child(node[1])
            body.append(f"\tsub\t{dst}, x0, {src}")
            pool.release(src)
            return
        l, r = child(node[2]), child(node[3])
        body.append(f"\t{MNEM[node[1]]}\t{dst}, {l}, {r}")
        pool.release(l)
        pool.release(r)

    go(ast, dest)
    lines = [
        ".globl solution",
        "\t# lab1_asm_intro: скалярное выражение int64.",
        "\t# a2, a3, a4 -- начальные данные, результат в a0.",
        "\t# Вычисление идёт post-order по дереву с приоритетами ЯЗЫКА C:",
        "\t# побитовые | ^ & младше аддитивных + -, аддитивные младше",
        "\t# множительных *; все они левоассоциативны. Отсюда корректный",
        "\t# порядок инструкций без единой ручной скобки.",
        "\t# Временные регистры t0..t6 -- caller-saved. Вызовов функций и",
        "\t# системных интеракций нет, стек не нужен. Единственный ret --",
        "\t# в последней строке, как требует статическая проверка.",
        "\t.text",
        "solution:",
    ] + body + ["\tret", ""]
    return "\n".join(lines)


# ------------------------------------------------------------------ прогоны ----
def sh(cmd):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode()


def run_prog(binname, a2, a3, a4, jail="/tmp/jail", timeout=10):
    """Вывод ровно как _run_solution_internal: stderr.strip() + stdout.strip()."""
    try:
        p = subprocess.run(
            f"chroot {jail} /qemu-riscv64 {binname}", shell=True,
            input=f"{a2} {a3} {a4}".encode(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    return p.returncode, (p.stderr.decode().strip() + p.stdout.decode().strip())


def numpy_oracle(expr, a2, a3, a4):
    """Тот же оракул, что в _generate_tests: eval над np.int64."""
    env = {"a2": np.int64(a2), "a3": np.int64(a3), "a4": np.int64(a4)}
    return str(np.int64(eval(compile(expr, "<string>", "eval"),
                             {"__builtins__": None}, dict(env))))


def make_task(args):
    return Lab1AsmInto(length=args.length, minuses=args.minuses,
                       brackets=args.brackets, operations=args.operations,
                       seed=args.seed, tests_num=args.n_tests,
                       fail_on_first_test=False, jail_exec="chroot",
                       jail_path="/tmp/jail")


def build_with(task, src):
    """Реальные пререквизит + сборка чекера (возвращают их же коды возврата)."""
    task.load_student_solution(solcode=src)
    pre = task.check_sol_prereq()
    comp = None if pre is not None else task.compile()
    return pre, comp


def audit(src, ast):
    """Собственная статика: то, что чекер не проверяет, но что обязано быть."""
    problems = []
    if src.count("ecall"):
        problems.append("слово 'ecall' встречается в файле (пререквизит отклонит)")
    body = src[src.find("solution:"):]
    mnems = []
    for raw in body.splitlines():
        tk = raw.split("#")[0].strip().split()
        if tk and tk[0].rstrip(":") not in ("solution", ""):
            mnems.append(tk[0].rstrip(":"))
    arith = [m for m in mnems if m in ("add", "sub", "mul", "and", "or", "xor")]
    if len(arith) != n_ops(ast):
        problems.append(f"арифметических инструкций {len(arith)} при {n_ops(ast)} "
                        f"операциях дерева (потерян или добавлен узел)")
    regs = set(re.findall(r"\b(?:s\d+|fp|gp|tp|ra)\b", body))
    if regs:
        problems.append(f"используются сохраняемые/служебные регистры {sorted(regs)}")
    for k in ("jal", "jr", "jalr", "ecall"):
        if re.search(rf"^\s*{k}\b", body, re.M):
            problems.append(f"есть переход/вызов {k}")
    w0 = [l.split("#")[0].strip() for l in body.splitlines()
          if re.match(r"^\s*(?:add|sub|mul|and|or|xor|mv|li)\s+a0,",
                      l.split("#")[0].strip())]
    if len(w0) != 1:
        problems.append(f"записей в a0: {len(w0)} (должна быть ровно одна -- корень)")
    return problems, mnems, arith, w0


# --------------------------------------------------------------------- main ----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("-l", "--length", type=int, default=7)
    ap.add_argument("-m", "--minuses", type=float, default=0.1)
    ap.add_argument("-b", "--brackets", type=float, default=0.8)
    ap.add_argument("-o", "--operations", default="+,-,*,&,|")
    ap.add_argument("-n", "--n-tests", type=int, default=50)
    ap.add_argument("--solution", default="/host/solution.s")
    ap.add_argument("--random", type=int, default=1500)
    ap.add_argument("--probe-sets", type=int, default=24,
                    help="сколько наборов значений на каждое пробное выражение")
    args = ap.parse_args()

    ops = args.operations.split(",")
    for bad in ops:
        if bad not in MNEM:
            print(f"ОПА: операция {bad!r} нет ни в эмиттере, ни в оракуле "
                  f"(поддерживаются {sorted(MNEM)})")
            return 20

    os.makedirs("/tmp/w1", exist_ok=True)
    rc, out = sh("cp -f /app/Lab1AsmInto_main.o /app/Lab1AsmInto_print_result.o /tmp/w1/")
    if rc:
        print("!! не удалось подготовить статические объекты чекера:\n" + out)
        return 21
    os.chdir("/tmp/w1")

    # ================================================== 1. условие дня ========
    task = make_task(args)
    task.generate_task()
    expr = task.expression
    direct = get_expression(VARS, ops, args.length, args.seed,
                            args.minuses, args.brackets)
    print("=== условие lab1_asm_intro (реальный Lab1AsmInto.generate_task) ===")
    print(f"  seed={args.seed} -l {args.length} -b {args.brackets} "
          f"-m {args.minuses} -o {args.operations}")
    print(f"  выражение чекера : {expr}")
    print(f"  get_expression   : {direct}")
    if expr != direct:
        print("  !! рассогласование генераторов")
        return 2
    ast = parse_expr(expr)
    print(f"  моё дерево       : {unparse(ast)}")
    print(f"  операций: {n_ops(ast)}; регистров-листьев: "
          f"{sorted({x[1] for x in iter_nodes(ast) if x[0] == 'var'})}")

    # ================================================== 2. оракулы ===========
    base = [0, 1, -1, 2, -2, 3, I64MAX, I64MIN, I64MIN + 1, I64MAX - 1,
            5, -7, 2 ** 31, -(2 ** 31), 2 ** 62]
    rnd = random.Random(args.seed)
    combos = list(itertools.product(base, base, base))
    rand_sets = [(rnd.randint(I64MIN, I64MAX), rnd.randint(I64MIN, I64MAX),
                  rnd.randint(I64MIN, I64MAX)) for _ in range(args.random)]
    small = [(rnd.randint(-8, 8), rnd.randint(-8, 8), rnd.randint(-8, 8))
             for _ in range(500)]
    allsets, seen = [], set()
    for c in combos + rand_sets + small:
        if c not in seen:
            seen.add(c)
            allsets.append(c)

    bad = 0
    for a2, a3, a4 in allsets:
        env = {"a2": mask64(a2), "a3": mask64(a3), "a4": mask64(a4)}
        if model_eval(ast, env) != int(numpy_oracle(expr, a2, a3, a4)):
            bad += 1
            if bad <= 3:
                print(f"  RAZNOE {(a2, a3, a4)}: numpy="
                      f"{numpy_oracle(expr, a2, a3, a4)} model={model_eval(ast, env)}")
    negs = sum(1 for c in allsets if int(numpy_oracle(expr, *c)) < 0)
    print(f"\n=== сверка оракулов на {len(allsets)} наборах (граничная сетка "
          f"{len(combos)} + случайные + малые): расхождений {bad} ===")
    print(f"  отрицательных результатов: {negs} из {len(allsets)} -> побитовые "
          f"операции реально проверяются на знаковых значениях")
    if bad:
        return 3

    # ============================================ 3. эмит + статика ===========
    src = emit(ast)
    assert not src.startswith("\ufeff"), "BOM в начале решения"
    fl = src.splitlines()[0]
    ll = src.strip().splitlines()[-1]
    assert fl == ".globl solution", fl
    assert "ret" in ll, ll
    with open(args.solution, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(src)
    with open(args.solution, "rb") as fh:
        head = fh.read(4)
    has_bom = head[:3] == b"\xef\xbb\xbf"
    hexhead = head.hex()
    print(f"\n=== байтовый контроль записанного файла: {hexhead} "
          f"({'BOM!' if has_bom else 'OK: без BOM'}) ===")
    if has_bom:
        return 4
    print(src)

    problems, mnems, arith, w0 = audit(src, ast)
    print("=== собственный аудит решения ===")
    print(f"  все инструкции: {mnems}")
    print(f"  арифметика: {arith}  (операций в дереве: {n_ops(ast)})")
    print(f"  записи в a0: {w0}")
    print(f"  замечания: {problems or 'нет'}")
    if problems:
        return 5

    pre, comp = build_with(task, src)
    print(f"  реальный check_sol_prereq -> {pre!r} "
          f"({'пройдено' if pre is None else 'ОТКЛОНЁН'})")
    if pre is not None:
        return 6
    rc, nmout = sh("nm -a /tmp/jail/studwork.o")
    syms = [x.split() for x in nmout.splitlines() if len(x.split()) >= 3]
    undef = [s[-1] for s in syms if s[-2] == "U"]
    print(f"  неопределённые символы studwork.o: {undef} "
          f"(allowed_symbols = {task.allowed_symbols})")
    if comp is not None:
        print("  !! компиляция:\n" + comp)
        return 7
    print("  компиляция и линковка (реальный compile -> _compile_internal, "
          "-static): OK -> /tmp/jail/prog.x")
    sh("cp -f /tmp/jail/prog.x /tmp/jail/good.x")

    # ====================================== 4. официальные тесты ============
    task._generate_tests()
    passed, msg = task.run_tests()
    print(f"\n=== официальные тесты ({len(task.tests)} шт, сид time.time()) ===")
    print(f"  run_tests -> passed={passed} {'(OK)' if passed else repr(msg[:300])}")
    if not passed:
        return 8
    dbad = 0
    for t in task.tests:
        a2, a3, a4 = (int(x) for x in t.input_str.split())
        rc, got = run_prog("good.x", a2, a3, a4)
        if got != t.expected or got != numpy_oracle(expr, a2, a3, a4):
            dbad += 1
            if dbad <= 2:
                print(f"  RAZNOE {(a2, a3, a4)}: prog={got!r} exp={t.expected!r}")
    print(f"  независимая перепроверка тех же наборов (свой прогон + свой "
          f"оракул): расхождений {dbad}")
    if dbad:
        return 9

    # ================================= 5. исчерпывающее покрытие ============
    print(f"\n=== прогон бинарника на всех {len(allsets)} наборах ===")
    hbad, fd = 0, None
    for a2, a3, a4 in allsets:
        exp = numpy_oracle(expr, a2, a3, a4)
        rc, got = run_prog("good.x", a2, a3, a4)
        if rc != 0 or got != exp:
            hbad += 1
            if fd is None:
                fd = ((a2, a3, a4), rc, got, exp)
    if fd:
        (a2, a3, a4), rc, got, exp = fd
        print(f"  первое расхождение {(a2, a3, a4)}: rc={rc} got={got!r} exp={exp!r}")
    print(f"  расхождений: {hbad}")
    if hbad:
        return 10

    # ============================================ 6. мутации =================
    print("\n=== мутационные тесты (каждая поломка обязана быть отличима) ===")
    ctrl = allsets[len(combos):len(combos) + 64]
    ops_present = all_ops(ast)
    mutants = [(f"op_{a}_as_{b}", ("opmap", {a: b}), f"все '{a}' -> '{b}'")
               for a, b in itertools.permutations(ops_present, 2)]
    mutants += [
        ("drop_root_op", ("drop_root",), "потерян внешний оператор"),
        ("swap_operands", ("swap",), "переставлены операнды корня"),
        ("wrong_precedence", ("prec",), "ложное старшинство: побитовые старше +/-"),
        ("result_not_a0", ("dest", "t0"), "результат в t0, a0 не задан"),
    ]
    caught = missed = vacuous = 0
    for name, kind, note in mutants:
        mast = mutant_ast(kind, ast, expr)
        if kind[0] != "dest" and not differs(mast, ast, ctrl):
            vacuous += 1
            print(f"  [ПУСТО     ] {name:17s} {note} -> тождественно, отброшено осознанно")
            continue
        msrc = emit(mast, dest=("t0" if kind[0] == "dest" else "a0"))
        pre, comp = build_with(task, msrc)
        if pre is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {name:17s} {note}\n             -> пререквизит: {pre[:80]!r}")
            continue
        if comp is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {name:17s} {note}\n             -> не собрался: {comp[:80]!r}")
            continue
        mbad, mfd = 0, None
        for a2, a3, a4 in ctrl:
            exp = numpy_oracle(expr, a2, a3, a4)
            rc, got = run_prog("prog.x", a2, a3, a4)
            if rc != 0 or got != exp:
                mbad += 1
                if mfd is None:
                    mfd = (a2, a3, a4, rc, got, exp)
        if mbad:
            caught += 1
            a2, a3, a4, rc, got, exp = mfd
            print(f"  [ПОЙМАНО   ] {name:17s} {note} -> {mbad}/{len(ctrl)} наборов "
                  f"неверно; первый {(a2, a3, a4)}: получено {got!r}, ожидалось {exp!r}")
        else:
            missed += 1
            print(f"  [НЕ ПОЙМАНО] {name:17s} {note} -> совпадает на всём контроле")
    for tname, tmut, tnote in [
        ("no_ret", lambda s: s.rstrip().rsplit("\n", 1)[0] + "\n\tj\tsolution",
         "нет ret в последней строке"),
        ("ecall_word", lambda s: s + "\t# sys call here: ecall\n\tret\n",
         "запрещённая подстрока в комментарии"),
        ("no_globl", lambda s: s.replace(".globl solution", "# .globl solution", 1),
         "нет видимости solution"),
        ("label_absent", lambda s: s.replace("solution:", "solucija:", 1),
         "метка solution переименована"),
    ]:
        pre, comp = build_with(task, tmut(src))
        if pre is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {tname:17s} {tnote} -> пререквизит: {pre[:70]!r}")
        elif comp is not None:
            caught += 1
            first_line = comp.strip().splitlines()[0][:100]
            print(f"  [ПОЙМАНО   ] {tname:17s} {tnote} -> сборка отклонена: {first_line!r}")
        else:
            missed += 1
            print(f"  [НЕ ПОЙМАНО] {tname:17s} {tnote} -> прошёл и пререквизит, "
                  f"и сборку")
    print(f"  итого: поймано {caught}, не поймано {missed}, тождественно пустых {vacuous}")
    sh("cp -f /tmp/jail/good.x /tmp/jail/prog.x")
    if missed:
        return 11

    # ============================================ 7. синтетические пробы =====
    print("\n=== пробы на синтетических выражениях (реальная сборка и прогон) ===")
    addi = [o for o in ops if o in ("+", "-", "*")]
    bitw = [o for o in ops if o in ("&", "|", "^")]
    trio = (addi + bitw) if (addi and bitw) else ops
    psets = allsets[:args.probe_sets]

    def run_probe(tag, items, note):
        nb = 0
        for i, p in enumerate(items):
            psrc = emit(parse_expr(p))
            pre, comp = build_with(task, psrc)
            if pre is not None or comp is not None:
                print(f"  [{tag} {i}] {p}: НЕ СОБРАЛОСЬ {str(pre or comp)[:90]!r}")
                nb += 1
                continue
            for a2, a3, a4 in psets:
                exp = numpy_oracle(p, a2, a3, a4)
                rc, got = run_prog("prog.x", a2, a3, a4)
                if rc != 0 or got != exp:
                    print(f"  [{tag} {i}] {p} на {(a2, a3, a4)}: РАСХОЖДЕНИЕ "
                          f"получено {got!r}, ожидалось {exp!r}")
                    nb += 1
                    break
        print(f"  проба {tag}: {len(items)} выражений по {len(psets)} наборов "
              f"= {len(items) * len(psets)} сверок на железе; расхождений: {nb}  ({note})")
        return nb

    pbad = 0
    probes_a = [f"a2 {t[0]} a3 {t[1]} a4 {t[2]} a2"
                for t in itertools.product(trio, repeat=3)]
    pbad += run_probe("старшинство", probes_a,
                      "цепочки без скобок -> приоритеты C и левая ассоциативность")
    probes_b = [f"(-a2) {t[0]} a3 {t[1]} (-a4)" for t in itertools.product(trio, repeat=2)]
    probes_b += [f"-a2 {t[0]} -a3" for t in trio]
    pbad += run_probe("унарный-минус", probes_b,
                      "путь эмит (sub rd, x0, rs), включая заворот -INT64_MIN")
    probes_c, seen_c = [], set()
    for s in range(1, 4001):
        if len(probes_c) >= 30:
            break
        try:
            cand = get_expression(list(VARS), ops, args.length, s,
                                  args.minuses, args.brackets)
        except ValueError:
            continue
        if cand not in seen_c:
            seen_c.add(cand)
            probes_c.append(cand)
    pbad += run_probe("глубина", probes_c,
                      f"тот же генератор чекера: длина {args.length} операторов, "
                      f"скобки {args.brackets}, минусы {args.minuses}")
    print(f"  итоговых расхождений по всем пробам: {pbad}")
    if pbad:
        return 12

    print(f"\nИТОГ: условие {expr}\n  дерево {unparse(ast)}\n"
          f"  официальные run_tests passed={passed}; независимое покрытие "
          f"{len(allsets)} наборов;\n  мутации: поймано {caught}, "
          f"тождественно пустых {vacuous}, не поймано {missed};\n  пробы: "
          f"{len(probes_a) + len(probes_b) + len(probes_c)} выражений "
          f"без расхождений -> решение готово к --mode check")
    return 0


if __name__ == "__main__":
    sys.exit(main())

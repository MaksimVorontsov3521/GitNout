#!/usr/bin/env python3
"""Верификация решения lab1_asm_intro (суточное, "сложное выражение").

SEED = годмесяцдень3 по МСК. Флаги дня: -l 5 -b 0.5 -m 0.4 -o "+,-,^,&,|,>>,<<"

ЧЕМ ЭТОТ ВАРИАНТ ОТЛИЧАЕТСЯ ОТ ПРОШЛЫХ И ПОЧЕМУ ТУТ НЕЛЬЗЯ СПЕШИТЬ
------------------------------------------------------------------
В наборе операций появились `<<` и `>>`. В языке C сдвиг на величину >= 64
или на отрицательную величину есть НЕОПРЕДЕЛЁННОЕ поведение, а ожидаемый ответ
чекер считает так: `result = eval(compiled_expr)`, где a2,a3,a4 -- np.int64
(Lab1AsmInto._generate_tests). То есть ЭТАЛОНОМ является семантика numpy, а не
"как в Си" и не то, что делает железо.

Замерено эмпирически (probe_shift.py: 1258 сверок "numpy vs sll/sra в
qemu-riscv64"; probe_rule.py: различающие случаи и 60000 случайных сверок):
  * в диапазоне 0..63 numpy и RISC-V совпадают полностью;
  * вне диапазона -- 605 расхождений из 605, и все объясняются тем, что
    sll/sra берут младшие 6 бит величины сдвига (по модулю 64), тогда как
    numpy НАСЫЩАЕТ: `x << c` -> 0, `x >> c` -> заполнение знаком
    (0 для неотрицательных x, -1 для отрицательных);
  * насыщение проверяется по БЕЗЗНАКОВОМУ сравнению величины с 64, поэтому
    отрицательные величины сдвига тоже дают насыщение. Различающий пример:
    np.int64(-1) >> np.int64(-1) = -1 (не 0).

Отсюда главное требование к эмиттеру: узел сдвига -- это НЕ одна инструкция
sll/sra, а безветлевая последовательность с маской насыщения. Наивный
перевод "порядок операций в Си" проваливает проверку, и мутационный набор
ниже обязан это доказать (мутант naive_sll_sra пойман).

Прочие особенности протокола lab1, учтённые здесь
  * _generate_tests сидируется random.seed(int(time.time())) => официальный
    набор тестов НЕ ВОСПРОИЗВОДИМ; обязательно независимое покрытие;
  * check_sol_prereq ищет подстроку 'ecall' по ВСЕМУ тексту, включая
    комментарии, и требует 'ret' в последней строке;
  * allowed_symbols пуст => ни одного неопределённого символа;
  * int64: add/sub/mul заворачиваются по модулю 2**64 точно как np.int64.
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
INPUTS = ("a2", "a3", "a4")
I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1
M64 = 2 ** 64
UMAX = M64 - 1

# Старшинства C в относительном порядке: множительные > аддитивные >
# сдвиги > побитовые & > ^ > |.
PREC = {"|": 1, "^": 2, "&": 3, "<<": 4, ">>": 4, "+": 5, "-": 5, "*": 6}
# правдоподобные ошибки ручной расстановки скобок
WRONG_PREC = {
    "shift_above_add": {"|": 2, "^": 3, "&": 4, "<<": 9, ">>": 9, "+": 6, "-": 6, "*": 8},
    "shift_below_bit": {"|": 3, "^": 4, "&": 5, "<<": 1, ">>": 1, "+": 7, "-": 7, "*": 8},
    "bitwise_above_add": {"|": 6, "^": 5, "&": 4, "<<": 3, ">>": 3, "+": 2, "-": 2, "*": 8},
}
BIN_MNEM = {"+": "add", "-": "sub", "*": "mul", "&": "and", "|": "or", "^": "xor"}
SHIFT_MNEM = {"<<": "sll", ">>": "sra"}
# сколько инструкций эмитит узел в режиме saturate (см. emit)
EMIT_COUNT = {"+": 1, "-": 1, "*": 1, "&": 1, "|": 1, "^": 1, "<<": 4, ">>": 5,
              "neg": 1}
# Пул временных регистров. t0..t6 -- стандартные caller-saved temporaries.
# Дополнительно a5, a6, a7: это argument-регистры, но main.s передаёт аргументы
# только в a2..a4 (`la a0,x; la a1,y; la a2,z; call read_data`, затем
# `ld a2,x; ld a3,y; ld a4,z; call solution; call print_result_result`), поэтому
# a5..a7 вызывающей стороной не инициализируются и после возврата не читаются
# (a7 перезаписывается уже НАШЕМ выходе: `addi a7,x0,93; ecall`). Их можно
# легально использовать как дополнительные временные. Это нужно, потому что
# проба "глубина" на выражениях той же длины -l 5 показала деревья, которым
# требуется 8 одновременных временных (вложенные `<<`/`neg`), а t0..t6 даёт 7.
TEMP_REGS = ["t0", "t1", "t2", "t3", "t4", "t5", "t6", "a5", "a6", "a7"]


def mask64(x):
    x &= UMAX
    return x - M64 if x >= 2 ** 63 else x


def model_shl(v, c):
    """Семантика оракула чекера для `<<`."""
    if (c & UMAX) >= 64:
        return 0
    return mask64(v << c)


def model_shr(v, c):
    """Семантика оракула чекера для `>>`: арифметический сдвиг внутри
    диапазона и ЗАПОЛНЕНИЕ ЗНАКОМ вне него (не ноль!)."""
    if (c & UMAX) >= 64:
        return -1 if v < 0 else 0
    return v >> c


# ------------------------------------------------------------------ разбор ----
TOK = re.compile(r"\s*(\(|\)|//|%|<<|>>|&|\||\^|\*\*|[-+*/<>]|a[234]\b|\d+)")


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
    """Precedence climbing; все бинарные операции C в нашем наборе
    левоассоциативны, поэтому правое поддерево берётся на уровень старше."""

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
            right = self.level(self.prec[tok] + 1)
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


def count_kind(n, kind):
    return sum(1 for x in iter_nodes(n) if x[0] == "bin" and x[1] == kind)


def expected_instr_count(n):
    tot = 0
    for x in iter_nodes(n):
        if x[0] == "neg":
            tot += EMIT_COUNT["neg"]
        elif x[0] == "bin":
            tot += EMIT_COUNT[x[1]]
    return tot


def model_eval(ast, env, shift_sat=True):
    """НЕЗАВИСИМЫЙ оракул: чистый Python.

    shift_sat=True  -- семантика оракула чекера (насыщение numpy),
    shift_sat=False -- семантика железа (sll/sra берут младшие 6 бит величины),
    то есть ровно то, что получится, если перевести "порядок операций в Си"
    дословно одной инструкцией сдвига. Разница этих двух моделей и есть риск
    этого варианта, поэтому она нужна как отдельная функция, а не как комментарий.
    """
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
        if op == "<<":
            if shift_sat:
                return model_shl(lv, rv)
            return mask64(lv << (rv & 63))
        if op == ">>":
            if shift_sat:
                return model_shr(lv, rv)
            return lv >> (rv & 63)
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
        return ("bin", ast[1], ast[3], ast[2]) if ast[0] == "bin" else ast
    if k == "prec":
        return parse_expr(expr, prec=WRONG_PREC[kind[1]])
    if k in ("dest", "shift"):
        return ast
    raise ValueError(kind)


def differs(mast, ast, sets):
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
        self.live = 0
        self.peak = 0

    def alloc(self):
        if not self.free:
            raise RuntimeError(f"пул регистров исчерпан: {self.regs} "
                               f"(живых одновременно {self.live})")
        r = self.free.pop(0)
        self.live += 1
        self.peak = max(self.peak, self.live)
        return r

    def release(self, r):
        if r in self.regs and r not in self.free:
            self.free.append(r)
            self.free.sort(key=self.regs.index)
            self.live -= 1


def emit(ast, dest="a0", shift_mode="saturate"):
    """post-order. Листья-переменные НЕ копируются: a2/a3/a4 читаются как
    источники напрямую (в отличие от векторной лабы, где регистры перезаписываются).
    Корень пишет в dest (a0 -- результат по условию).

    shift_mode:
      saturate    -- корректный режим, воспроизводит насыщение numpy:
        `x << c`  (4 инструкции, 1 временный регистр)
            sltiu m, c, 64      # 1, если (c как unsigned) < 64
            sub   m, x0, m      # маска: 0xFFFF... в диапазоне, 0 вне
            sll   d, x, c       # аппаратный сдвиг (младшие 6 бит величины)
            and   d, d, m       # вне диапазона -> 0
        `x >> c`  (5 инструкций, 1 временный)
            sltiu m, c, 64      # 1 в диапазоне
            sub   m, x0, m      # -1 в диапазоне, 0 вне
            xori  m, m, -1      # 0 в диапазоне, -1 вне  (~m)
            or    m, c, m       # величина: c, а вне диапазона -1
            sra   d, x, m       # -1 имеет младшие 6 бит = 63, поэтому sra сам
                                # выдаёт заполнение знаком. Это и есть
                                # насыщение, но без второго временного регистра.
        Отрицательные величины sltiu тоже относит к "вне диапазона"
        (беззнаковое сравнение) -- ровно вывод probe_rule.py.
      naive       -- один sll/sra без маски (типичная ошибка: дословный
                     перевод "порядок операций в Си")
      logic_fill  -- `>>` без насыщения и логическим (srl) сдвигом
      shl_only    -- насыщение только для `<<`, для `>>` один sra
    """
    pool = Pool(TEMP_REGS)
    body = []

    def child(node):
        if node[0] == "var":
            return node[1]
        r = pool.alloc()
        go(node, r)
        return r

    def shl_seq(dst, l, r):
        if shift_mode == "naive":
            body.append(f"\tsll\t{dst}, {l}, {r}")
            return
        m = pool.alloc()
        body.append(f"\tsltiu\t{m}, {r}, 64")
        body.append(f"\tsub\t{m}, x0, {m}")
        body.append(f"\tsll\t{dst}, {l}, {r}")
        body.append(f"\tand\t{dst}, {dst}, {m}")
        pool.release(m)

    def shr_seq(dst, l, r):
        if shift_mode == "naive" or shift_mode == "shl_only":
            body.append(f"\tsra\t{dst}, {l}, {r}")
            return
        # Насыщение для `>>` достигается НЕ маской результата, а ОГРАНИЧЕНИЕМ
        # самой величины сдвига: вне диапазона подставляем -1, чьи младшие
        # 6 бит равны 63, и sra сам выдаёт заполнение знаком. Один временный
        # регистр вместо двух -- проба "глубина" показала, что на глубоких
        # деревьях с несколькими `>>` двухрегистровая схема исчерпывала пул.
        m = pool.alloc()
        fill = "srl" if shift_mode == "logic_fill" else "sra"
        body.append(f"\tsltiu\t{m}, {r}, 64")     # 1 в диапазоне [0,63]
        body.append(f"\tsub\t{m}, x0, {m}")       # -1 в диапазоне, 0 вне
        body.append(f"\txori\t{m}, {m}, -1")      # 0 в диапазоне, -1 вне
        body.append(f"\tor\t{m}, {r}, {m}")       # величина: c или -1 (=63)
        body.append(f"\t{fill}\t{dst}, {l}, {m}")
        pool.release(m)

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
            if node[1][0] != "var":
                pool.release(src)
            return
        op = node[1]
        l, r = child(node[2]), child(node[3])
        if op == "<<":
            shl_seq(dst, l, r)
        elif op == ">>":
            shr_seq(dst, l, r)
        else:
            body.append(f"\t{BIN_MNEM[op]}\t{dst}, {l}, {r}")
        pool.release(l)
        pool.release(r)

    go(ast, dest)
    return body, pool


HEADER = [
    ".globl solution",
    "\t# lab1_asm_intro: скалярное выражение int64.",
    "\t# a2, a3, a4 -- начальные данные, результат в a0.",
    "\t# Вычисление идёт post-order по дереву с приоритетами ЯЗЫКА C:",
    "\t# множительные * старше аддитивных + -, аддитивные старше сдвигов",
    "\t# << >>, те старше побитовых & ^ |; все операции левоассоциативны.",
    "\t# СДВИГИ. В C сдвиг на величину >= 64 или отрицательную есть",
    "\t# неопределённое поведение, а система проверки сверяет ответ с",
    "\t# numpy int64 (эталон считается eval'ем над np.int64). numpy при",
    "\t# этом НАСЫЩАЕТ: x << c -> 0, x >> c -> заполнение знаком, тогда как",
    "\t# sll/sra используют младшие 6 бит величины сдвига. Поэтому каждый",
    "\t# узел сдвига -- безветлевая последовательность с маской насыщения",
    "\t# (sltiu/sub/...), подобранная так, чтобы совпадать с numpy и внутри",
    "\t# диапазона 0..63, и вне его. Переходов в этих последовательностях нет.",
    "\t# Временные регистры t0..t6 и a5..a7 -- все caller-saved, и main.s",
    "\t# не передаёт в нас ничего, кроме a2..a4, так что a5..a7 свободны",
    "\t# (проба 'глубина' на выражениях той же длины показала деревья, которым",
    "\t# нужно 8 одновременных временных, а t0..t6 даёт только 7). Вызовов",
    "\t# функций нет, стек не нужен, системных интеракций нет. Единственный",
    "\t# ret -- в последней строке.",
    "\t.text",
    "solution:",
]


def render(body):
    # ВАЖНО: ровно ОДИН перевод строки в конце. Чекер при чтении файла делает
    # f.read().strip() (load_student_solution), а check_sol_prereq требует 'ret'
    # в lines[-1]; лишний "\n" превращает последнюю строку в пустую и решение
    # отклоняется ("Ошибка: Инструкция ret не найдена").
    return "\n".join(HEADER + body + ["\tret"]) + "\n"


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
    """Оракул чекера: eval над np.int64 (ровно _generate_tests)."""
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
    # имитируем ровно то, что делает чекер с файлом: load_student_solution
    # из файла применяет .strip(), поэтому и здесь solution стриппится
    task.load_student_solution(solcode=src.strip())
    pre = task.check_sol_prereq()
    comp = None if pre is not None else task.compile()
    return pre, comp


def split_instr(raw):
    """('mnem', [операнды]) либо None для комментариев/меток/директив."""
    code = raw.split("#")[0].strip()
    if not code or code.endswith(":") or code.startswith("."):
        return None
    tk = code.split()
    mnem = tk[0]
    ops = [x.strip() for x in ",".join(tk[1:]).split(",") if x.strip()]
    return mnem, ops


def audit(src, ast):
    """Структурный аудит. Главное: КАЖДЫЙ узел сдвига обязан быть снабжён
    маской насыщения -- пропустить её ровно та ошибка, на которой лаба ловится."""
    problems, notes = [], []
    if src.count("ecall"):
        problems.append("слово 'ecall' встречается в файле (пререквизит отклонит)")
    body = src[src.find("solution:"):]
    instrs = []
    for raw in body.splitlines():
        si = split_instr(raw)
        if si:
            instrs.append(si)
    mnems = [m for m, _ in instrs]

    def cnt(m):
        return mnems.count(m)

    n_shl, n_shr = count_kind(ast, "<<"), count_kind(ast, ">>")
    n_shift = n_shl + n_shr
    exp_total = expected_instr_count(ast)
    checks = [
        ("sll", cnt("sll"), n_shl, "по одному на узел `<<`"),
        ("sra", cnt("sra"), n_shr, "по одному на узел `>>`"),
        ("xori", cnt("xori"), n_shr,
         "цепочка ограничения величины сдвига на каждый узел `>>`"),
        ("sltiu", cnt("sltiu"), n_shift,
         f"маска насыщения на каждый узел сдвига (всего {n_shift})"),
        ("srai/srli", cnt("srai") + cnt("srli"), 0,
         "заполнение делается величиной сдвига -1, а не отдельным сдвигом"),
        ("инструкций (без ret)", len(mnems) - 1, exp_total,
         "по таблице EMIT_COUNT"),
        ("ret", cnt("ret"), 1, "ровно один, в последней строке"),
    ]
    for name, got, want, note in checks:
        ok = got == want
        notes.append(f"    {name:22s} = {got:3d} (ожидалось {want:3d}) "
                     f"{'OK' if ok else '!!! ' + note}")
        if not ok:
            problems.append(f"{name}={got}, ожидалось {want}: {note}")
    # входы не должны портиться
    written = set()
    for m, ops in instrs:
        if m == "ret" or not ops:
            continue
        written.add(ops[0])
    bad_inputs = sorted(written & set(INPUTS))
    if bad_inputs:
        problems.append(f"портятся входные регистры {bad_inputs}")
    notes.append(f"    записи в a0: {sum(1 for m, o in instrs if o and o[0] == 'a0')}"
                 f" (входные регистры не перезаписываются: {not bad_inputs})")
    # a0 никогда не бывает источником ДО того, как в него записали корень:
    # проверяем слабое, но полезное -- что последний оператор перед ret пишет в a0
    if not (instrs[-2][1] and instrs[-2][1][0] == "a0"):
        problems.append("предпоследняя инструкция не пишет в a0")
    regs = set(re.findall(r"\b(?:s\d+|fp|gp|tp|ra)\b", body))
    if regs:
        problems.append(f"используются сохраняемые/служебные регистры {sorted(regs)}")
    for k in ("jal", "jr", "jalr", "ecall", "j"):
        if k in mnems:
            problems.append(f"есть переход/вызов {k}")
    print("\n".join(notes))
    return problems, mnems, written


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
    ap.add_argument("--random", type=int, default=3000)
    ap.add_argument("--probe-sets", type=int, default=24)
    args = ap.parse_args()

    ops = args.operations.split(",")
    for bad in ops:
        if bad not in BIN_MNEM and bad not in SHIFT_MNEM:
            print(f"ОПА: операция {bad!r} не поддерживается (известны "
                  f"{sorted(set(BIN_MNEM) | set(SHIFT_MNEM))})")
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
    print(f"  операций: {n_ops(ast)}; узлов сдвига: << {count_kind(ast, '<<')} / "
          f">> {count_kind(ast, '>>')}; регистров-листьев: "
          f"{sorted({x[1] for x in iter_nodes(ast) if x[0] == 'var'})}")

    # ============================================ 2. граничные наборы ========
    # В набор значений ОБЯЗАНЫ входить величины сдвига 0..63, 64, 65,
    # отрицательные и огромные: именно на них семантика расходится.
    base = [0, 1, -1, 2, -2, 3, 5, -7, 63, 64, 65, -63, -64, -65, 100,
            I64MAX, I64MIN, I64MIN + 1, I64MAX - 1, 2 ** 31, -(2 ** 31), 2 ** 62]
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
    zeros = sum(1 for c in allsets if int(numpy_oracle(expr, *c)) == 0)
    print(f"\n=== сверка оракулов на {len(allsets)} наборах (граничная сетка "
          f"{len(combos)} + случайные + малые): расхождений {bad} ===")
    print(f"  отрицательных: {negs}; нулевых: {zeros} из {len(allsets)} -> "
          f"насыщение сдвига попадает в выборку сплошь, а не на редких значениях")
    if bad:
        return 3
    # Ненулевые наборы: только они способны отличить правильное решение от
    # поломанного (на нулевых совпадает всё). Используются для мутантов и проб.
    nonzero = [c for c in allsets if int(numpy_oracle(expr, *c)) != 0]
    print(f"  ненулевых наборов: {len(nonzero)}")

    # Насколько опасен дословный перевод "порядок операций в Си" одной
    # инструкцией сдвига: сравниваем две модели на всей выборке.
    n_naive_diff = 0
    for a2, a3, a4 in allsets:
        env = {"a2": mask64(a2), "a3": mask64(a3), "a4": mask64(a4)}
        if model_eval(ast, env, shift_sat=True) != model_eval(ast, env, shift_sat=False):
            n_naive_diff += 1
    print(f"  наборов, где насыщение numpy ОТЛИЧАЕТСЯ от аппаратного sll/sra "
          f"(сдвиг по модулю 64): {n_naive_diff} из {len(allsets)} "
          f"= {100.0 * n_naive_diff / len(allsets):.1f}% -> наивное решение "
          f"провалило бы примерно столько же официальных тестов")

    # ============================================ 3. эмит + статика ===========
    body, pool = emit(ast)
    src = render(body)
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
    print(f"  пик живых временных регистров: {pool.peak} из {len(TEMP_REGS)} {TEMP_REGS}")
    print(src)

    print("=== собственный аудит решения ===")
    problems, mnems, written = audit(src, ast)
    print(f"  все инструкции: {mnems}")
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
    print("  компиляция и линковка (реальный compile -> _compile_internal): OK")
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
    print(f"  независимая перепроверка тех же наборов: расхождений {dbad}")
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
    # Контрольный набор ОБЯЗАН быть нетривиальным. Это условие из-за насыщения
    # даёт 0 на подавляющем большинстве входов (см. "нулевых: ..." выше), и если
    # брать первые попавшиеся наборы, то любая семантическая поломка будет
    # выглядеть "не пойманной" просто потому, что и правильно, и неправильно
    # получается 0. Берём НЕНУЛЕВые комбинации граничной сетки, где величины
    # сдвигов заведомо торкают 63/64/65 и отрицательные значения.
    ctrl_pool = nonzero
    if len(ctrl_pool) < 32:
        print(f"  !! ненулевых наборов всего {len(ctrl_pool)} -> берём всю выборку")
        ctrl_pool = allsets
    step = max(1, len(ctrl_pool) // 96)
    ctrl = ctrl_pool[::step][:96]
    uniq_exp = len({int(numpy_oracle(expr, *c)) for c in ctrl})
    print(f"  контрольный набор: {len(ctrl)} наборов, различных ожидаемых "
          f"значений: {uniq_exp} (из {len(ctrl_pool)} ненулевых)")
    if uniq_exp < 2:
        print("  !! контрольный набор вырожден, мутации неразличимы")
        return 13
    ops_present = all_ops(ast)
    mutants = [(f"op_{a}_as_{b}", ("opmap", {a: b}), f"все '{a}' -> '{b}'")
               for a, b in itertools.permutations(ops_present, 2)]
    mutants += [
        ("drop_root_op", ("drop_root",), "потерян внешний оператор"),
        ("swap_operands", ("swap",), "переставлены операнды корня"),
        ("result_not_a0", ("dest", "t0"), "результат в t0, a0 не задан"),
    ]
    for wp in WRONG_PREC:
        mutants.append((f"prec_{wp}", ("prec", wp), f"ложное старшинство {wp}"))
    print("  --- семантические мутации дерева ---")
    caught = missed = vacuous = 0
    for name, kind, note in mutants:
        mast = mutant_ast(kind, ast, expr)
        if kind[0] != "dest" and not differs(mast, ast, ctrl):
            vacuous += 1
            print(f"  [ПУСТО     ] {name:20s} {note} -> тождественно, отброшено")
            continue
        msrc = render(emit(mast, dest=("t0" if kind[0] == "dest" else "a0"))[0])
        pre, comp = build_with(task, msrc)
        if pre is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {name:20s} {note} -> пререквизит: {pre[:60]!r}")
            continue
        if comp is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {name:20s} {note} -> не собрался: "
                  f"{comp.strip().splitlines()[0][:60]!r}")
            continue
        mbad, mfd = 0, None
        for a2, a3, a4 in ctrl:
            exp = numpy_oracle(expr, a2, a3, a4)
            rc, got = run_prog("prog.x", a2, a3, a4)
            if rc != 0 or got != exp:
                mbad += 1
                if mfd is None:
                    mfd = (a2, a3, a4, got, exp)
        if mbad:
            caught += 1
            a2, a3, a4, got, exp = mfd
            print(f"  [ПОЙМАНО   ] {name:20s} {note} -> {mbad}/{len(ctrl)} неверно; "
                  f"первый {(a2, a3, a4)}: получено {got!r}, ожидалось {exp!r}")
        else:
            missed += 1
            print(f"  [НЕ ПОЙМАНО] {name:20s} {note}")

    print("  --- мутации сдвиговой последовательности (главный риск варианта) ---")
    # Отдельный, СПЕЦИАЛЬНО дифференцирующий контрольный набор. Общий ctrl отобран
    # по ненулевому результату, а ненулевой результат бывает ровно тогда, когда
    # величина сдвига ВНУТРИ 0..63, где насыщение не срабатывает: на таком наборе
    # наивный sll и правильный насыщенный дают одно и то же, и мутант был бы
    # помечен "не пойман" по ошибке отбора, а не по делу. Поэтому для сдвиговых
    # мутантов берём наборы, где две модели расходятся по построению.
    shift_ctrl = []
    for a2, a3, a4 in allsets:
        env = {"a2": mask64(a2), "a3": mask64(a3), "a4": mask64(a4)}
        if model_eval(ast, env, True) != model_eval(ast, env, False):
            shift_ctrl.append((a2, a3, a4))
            if len(shift_ctrl) >= 96:
                break
    uniq_sc = len({model_eval(ast, {"a2": mask64(a2), "a3": mask64(a3),
                                    "a4": mask64(a4)}, True)
                   for a2, a3, a4 in shift_ctrl})
    print(f"  дифференцирующий набор для сдвигов: {len(shift_ctrl)} наборов, "
          f"различных ожидаемых значений: {uniq_sc}")
    n_shl = count_kind(ast, "<<")
    n_shr = count_kind(ast, ">>")
    for mname, mode, mnote, needs in [
        ("naive_sll_sra", "naive",
         "один sll/sra без насыщения (дословный перевод C)", n_shl + n_shr),
        ("logic_fill", "logic_fill",
         "`>>` с логическим (srl) вместо арифметического (sra) заполнения", n_shr),
        ("shl_only_saturate", "shl_only",
         "насыщение только для `<<`, для `>>` один sra", n_shr),
    ]:
        if not needs:
            vacuous += 1
            print(f"  [ПУСТО     ] {mname:20s} {mnote} -> в условии нет "
                  f"соответствующих узлов сдвига, мутация тождественна")
            continue
        msrc = render(emit(ast, shift_mode=mode)[0])
        pre, comp = build_with(task, msrc)
        mbad, mfd = 0, None
        if pre is None and comp is None:
            for a2, a3, a4 in shift_ctrl:
                exp = numpy_oracle(expr, a2, a3, a4)
                rc, got = run_prog("prog.x", a2, a3, a4)
                if rc != 0 or got != exp:
                    mbad += 1
                    if mfd is None:
                        mfd = (a2, a3, a4, got, exp)
        if mbad:
            caught += 1
            a2, a3, a4, got, exp = mfd
            print(f"  [ПОЙМАНО   ] {mname:20s} {mnote} -> {mbad}/{len(shift_ctrl)} "
                  f"неверно; первый {(a2, a3, a4)}: получено {got!r}, "
                  f"ожидалось {exp!r}")
        elif pre is not None or comp is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {mname:20s} {mnote} -> отклонён сборкой")
        else:
            missed += 1
            print(f"  [НЕ ПОЙМАНО] {mname:20s} {mnote} -> совпал даже на "
                  f"дифференцирующем наборе")

    print("  --- мутации статической формы ---")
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
            print(f"  [ПОЙМАНО   ] {tname:20s} {tnote} -> пререквизит: {pre[:60]!r}")
        elif comp is not None:
            caught += 1
            print(f"  [ПОЙМАНО   ] {tname:20s} {tnote} -> сборка: "
                  f"{comp.strip().splitlines()[0][:60]!r}")
        else:
            missed += 1
            print(f"  [НЕ ПОЙМАНО] {tname:20s} {tnote}")
    print(f"  итого: поймано {caught}, не поймано {missed}, тождественно пустых {vacuous}")
    sh("cp -f /tmp/jail/good.x /tmp/jail/prog.x")
    if missed:
        return 11

    # ============================================ 7. синтетические пробы =====
    print("\n=== пробы на синтетических выражениях (реальная сборка и прогон) ===")
    # Наборы для проб обязаны торкать режим насыщения: если брать только
    # ненулевые наборы исходного условия, все величины сдвига окажутся внутри
    # 0..63 и пробы не увидят ни одного расхождения с наивным сдвигом. Поэтому
    # берём 8 наборов, где хотя бы одна координата -- пограничная величина
    # сдвига, и 8 ненулевых по результату.
    EDGE = {63, 64, 65, -1, -63, -64, -65, 100, 2 ** 31, -(2 ** 31), 2 ** 62}
    shiftish = [c for c in combos if any(v in EDGE for v in c)]
    psets = shiftish[:8] + nonzero[:max(1, args.probe_sets - 8)]
    print(f"  наборы для проб: {len(psets)} "
          f"(пограничные величины сдвига: {len(shiftish[:8])}, "
          f"ненулевые по результату: {len(psets) - len(shiftish[:8])})")

    def run_probe(tag, items, note):
        nb, peak = 0, 0
        for i, p in enumerate(items):
            try:
                pb, pp = emit(parse_expr(p))
            except RuntimeError as exc:
                print(f"  [{tag} {i}] {p}: ПУЛ ИСЧЕРПАН -> {exc}")
                nb += 1
                continue
            peak = max(peak, pp.peak)
            pre, comp = build_with(task, render(pb))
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
              f"= {len(items) * len(psets)} сверок на железе; расхождений: {nb}; "
              f"пик регистров {peak}  ({note})")
        return nb

    pbad = 0
    probes_a = [f"a2 {t[0]} a3 {t[1]} a4 {t[2]} a2"
                for t in itertools.product(ops, repeat=3)]
    pbad += run_probe("старшинство", probes_a,
                      "цепочки без скобок -> приоритеты C и левая ассоциативность")
    probes_b = [f"(-a2) {t[0]} a3 {t[1]} (-a4)"
                for t in itertools.product(ops, repeat=2)]
    pbad += run_probe("унарный-минус", probes_b,
                      "путь эмит (sub rd, x0, rs), включая заворот -INT64_MIN")
    # сдвиги, вложенные дважды, и сдвиги, сдвигающие результат сдвига
    probes_c = [f"a2 {t[0]} (a3 {t[1]} a4)" for t in itertools.product(ops, repeat=2)]
    probes_c += [f"(a2 {t[0]} a3) {t[1]} a4" for t in itertools.product(ops, repeat=2)]
    pbad += run_probe("вложенные-сдвиги", probes_c,
                      "сдвиг аргумента и сдвиг результата: величины сдвига сами "
                      "лежат вне 0..63 сплошь")
    probes_d, seen_d = [], set()
    for s in range(1, 6001):
        if len(probes_d) >= 30:
            break
        try:
            cand = get_expression(list(VARS), ops, args.length, s,
                                  args.minuses, args.brackets)
        except ValueError:
            continue
        if cand not in seen_d:
            seen_d.add(cand)
            probes_d.append(cand)
    pbad += run_probe("глубина", probes_d,
                      f"тот же генератор чекера: длина {args.length} операторов, "
                      f"скобки {args.brackets}, минусы {args.minuses}")
    print(f"  итоговых расхождений по всем пробам: {pbad}")
    if pbad:
        return 12

    print(f"\nИТОГ: условие {expr}\n  дерево {unparse(ast)}\n"
          f"  официальные run_tests passed={passed}; независимое покрытие "
          f"{len(allsets)} наборов;\n  мутации: поймано {caught}, "
          f"тождественно пустых {vacuous}, не поймано {missed};\n  пробы: "
          f"{len(probes_a) + len(probes_b) + len(probes_c) + len(probes_d)} "
          f"выражений без расхождений -> решение готово к --mode check")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Генерация и верификация решения lab7_vectors (расширение V, простая сложность).

Протокол лаборатории (сверено с _rc/lab7_vectors/lab7_vectors.py и
_rc/base_module/base_task.py, а не по описанию из методички):

  * подпись solution(uint32_t *arr1, *arr2, *arr3, *arr4, int len, uint32_t *res)
    -> a0..a5; main.c читает '<len> ' и 4 строки по len чисел, печатает res в
    stderr; сравнение -- строковое равенство (base_task._compare_default);
  * сборка: gcc -c -march=rv64iv -static sol.s -> /tmp/jail/studwork.o, затем
    линковка main.o + studwork.o -> /tmp/jail/prog.x; запуск:
    chroot /tmp/jail /qemu-riscv64 -cpu rv64,v=true,vlen=256,elen=64,
    vext_spec=v1.0 prog.x   => VLEN=256, e32 -> 8 дорожек;
  * allowed_symbols = [] => studwork.o не должен иметь внешних символов
    (кверик: падает только при len(forbidden) > 1, но мы не вводим ни одного);
  * check_sol_prereq: '.globl solution' ПЕРВОЙ строкой, 'solution:', 'ret'
    ПОСЛЕДНЕЙ строкой, наличие vsetvli / vle32 / vse32 и >=1 инструкции
    обработки из (vadd,vaddi,vsub,vmul,vdiv,vsl,vsr,vand,vor,vxor);
  * элементы -- np.int32, поэтому '+' заворачивается по модулю 2**32, а '&'
    побитовый в дополнительном коде (проверено на numpy 2.0.0 в контейнере);
  * порядок операций в формуле -- как в C, то есть аддитивные СТАРШЕ побитовых;
  * тесты: random.seed(seed) сидирует только ДЛИНЫ (array_length..+deviation),
    значения рисует np.random БЕЗ сидирования -> официальные тесты
    воспроизводимы по длине, но не по содержимому. Отсюда требование к
    верификации: проверять не угаданный набор значений, а ИСЧЕРПЫВАЮЩУЮ сетку
    граничных значений int32 и границы длины.

Стратегия обработки -- strip mining (как в примере из методички): vsetvli
возвращает VL = min(8, остаток), поэтому последний частичный прогон читает и
пишет ровно VL элементов и НЕ выходит за malloc. Длина массива не обязана быть
кратна 8: официальные длины 70..100 кратны не будут никогда кратности 8.

Верификация строится на РЕАЛЬНОМ объекте чекера (его compile/run_solution/
run_tests/check_sol_prereq), плюс второй независимый оракул и мутационные
тесты: если поломка не проваливается, моя верификация ничего не доказывает.
"""
import argparse
import hashlib
import itertools
import os
import re
import sys
import time
import warnings

import numpy as np

from riscv_course.base_module import TestItem
from riscv_course.lab7_vectors.lab7_vectors import Lab7Vectors
# Настоящий генератор условий чекера: пробы "глубины" строятся ИМ ИМ, чтобы
# форма выражений (расстановка скобок и минусов) совпадала с сегодняшним
# условием, а не с моей догадкой о ней.
from riscv_course.random_expressions.random_expressions import get_expression

warnings.filterwarnings("ignore")
np.seterr(all="ignore")

I32MIN = int(np.iinfo(np.int32).min)
I32MAX = int(np.iinfo(np.int32).max)
M32 = (1 << 32) - 1
LANES = 256 // 32          # VLEN=256, элемент 32 бита -> 8 дорожек

# Старшинство C: аддитивные (4,5) старше побитовых (1,2,3); левая ассоц.
PREC = {"|": 1, "^": 2, "&": 3, "+": 4, "-": 4, "*": 5, "/": 5, "%": 5}
VINSTR = {"+": "vadd.vv", "-": "vsub.vv", "*": "vmul.vv",
          "&": "vand.vv", "|": "vor.vv", "^": "vxor.vv"}
BASE_VEC = {"arr1": "v1", "arr2": "v2", "arr3": "v3", "arr4": "v4"}
# "Неприятная" вариация (-e 10) даёт 10 операторов / 11 листьев и глубину
# вложенности 5, поэтому пик живости временных векторов больше 8. Пул расширяем
# до v5..v31: v0 не берём (в RISC-V V он штатно служит регистром маски),
# v1..v4 заняты загруженными массивами и никогда не бывают назначением операции.
TEMP_VEC = [f"v{i}" for i in range(5, 32)]
POINTER_REGS = ("a0", "a1", "a2", "a3", "a5")     # a4 -- счётчик, НЕ указатель
ABI_FORBIDDEN = [f"s{i}" for i in range(12)] + ["fp", "gp", "tp", "ra"]


# ================================================================== парсер ====
def tokenize(s):
    import re as _re
    out, pos = [], 0
    while pos < len(s):
        if s[pos].isspace():
            pos += 1
            continue
        for pat in (r"arr[1-4]", r"[()+\-*&|^]", r"\d+"):
            m = _re.match(pat, s[pos:])
            if m:
                out.append(m.group(0))
                pos += m.end()
                break
        else:
            raise ValueError(f"не разобрано: {s[pos:pos + 24]!r}")
    return out


class Parser:
    def __init__(self, toks, prec=None):
        self.t, self.i, self.prec = toks, 0, (prec or PREC)

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def eat(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("неожиданный конец выражения")
        self.i += 1
        return tok

    def atom(self):
        tok = self.peek()
        if tok == "(":
            self.eat()
            v = self.level(1)
            if self.eat() != ")":
                raise ValueError("нет закрывающей скобки")
            return v
        if tok == "-":
            self.eat()
            return ("neg", self.atom())
        if tok == "+":
            self.eat()
            return self.atom()
        if tok and tok.startswith("arr"):
            return ("leaf", self.eat())
        if tok is not None and tok.isdigit():
            return ("const", int(self.eat()))
        raise ValueError(f"неожиданный токен {tok!r}")

    def level(self, min_prec):
        """Precedence climbing: сначала левый операнд, затем ЖАДНО поглощаем
        все операторы с приоритетом >= min_prec (левая ассоциативность C).
        Прежняя версия возвращала atom() без проверки следующего токена и
        теряла левые операнды вида `arr2 + ...`."""
        left = self.atom()
        while True:
            tok = self.peek()
            if tok is None or tok not in self.prec or self.prec[tok] < min_prec:
                return left
            op = self.eat()
            right = self.level(self.prec[op] + 1)
            left = ("bin", op, left, right)


def parse_expr(s, wrong_prec=False):
    """wrong_prec=True -> намеренно НЕверное старшинство ('&' старше '+'),
    для мутационного теста: проверяет, что чекер реально ловит приоритеты."""
    prec = dict(PREC)
    if wrong_prec:
        prec.update({"|": 6, "^": 6, "&": 6})
    p = Parser(tokenize(s), prec)
    v = p.level(1)
    if p.peek() is not None:
        raise ValueError(f"неразобранный хвост: {p.peek()!r} в {s!r}")
    return v


def unparse(node):
    k = node[0]
    if k == "leaf":
        return node[1]
    if k == "const":
        return str(node[1])
    if k == "neg":
        return f"(-{unparse(node[1])})"
    return f"({unparse(node[2])} {node[1]} {unparse(node[3])})"


def iter_nodes(node):
    yield node
    if node[0] == "neg":
        yield from iter_nodes(node[1])
    elif node[0] == "bin":
        yield from iter_nodes(node[2])
        yield from iter_nodes(node[3])


# ------------------------------------------------------ независимая модель ----
def s32(v):
    v &= M32
    return v - (1 << 32) if v >> 31 else v


def model_eval(node, cols, n):
    """Своя семантика int32 (двоичное дополнение, заворот по модулю 2**32),
    вычисляемая БЕЗ numpy -- второй независимый оракул."""
    k = node[0]
    if k == "leaf":
        return [s32(x) for x in cols[node[1]][:n]]
    if k == "const":
        return [s32(node[1])] * n
    if k == "neg":
        return [s32(-x) for x in model_eval(node[1], cols, n)]
    op = node[1]
    L = model_eval(node[2], cols, n)
    R = model_eval(node[3], cols, n)
    f = {"&": lambda x, y: x & y, "|": lambda x, y: x | y,
         "^": lambda x, y: x ^ y, "+": lambda x, y: x + y,
         "-": lambda x, y: x - y, "*": lambda x, y: x * y}[op]
    return [s32(f(x, y)) for x, y in zip(L, R)]


# ================================================================== эмит ====
class Pool:
    def __init__(self, regs):
        self.regs, self.free, self.peak = list(regs), list(regs), 0

    def alloc(self):
        if not self.free:
            raise RuntimeError("пул векторных регистров исчерпан")
        r = self.free.pop(0)
        self.peak = max(self.peak, len(self.regs) - len(self.free))
        return r

    def release(self, r):
        # освобождаем только регистры пула: мутант alias_base_reg возвращает
        # базовый v1 (не из пула) и иначе ронял sort(key=index)
        if r in self.regs and r not in self.free:
            self.free.append(r)
            self.free.sort(key=self.regs.index)


def emit_leaf(node, pool, L, mutant):
    dst = pool.alloc()
    src = node[1]
    if mutant and str(mutant).startswith("swap:"):
        _, from_var, to_var = str(mutant).split(":")
        if src == from_var:
            L.append(f"\tvmv.v.v\t{dst}, {BASE_VEC[to_var]}\t\t"
                     f"# МУТАНТ: {from_var} -> {to_var}")
            return dst
    L.append(f"\tvmv.v.v\t{dst}, {BASE_VEC[src]}\t\t# копия {src}")
    return dst


def emit_node(node, pool, L, mutant=None):
    k = node[0]
    if k == "leaf":
        return emit_leaf(node, pool, L, mutant)
    if k == "const":
        dst = pool.alloc()
        L.append(f"\tli\tt2, {node[1]}\t\t# константа {node[1]}")
        L.append(f"\tvmv.v.x\t{dst}, t2")
        return dst
    if k == "neg":
        r = emit_node(node[1], pool, L, mutant)
        z = pool.alloc()
        L.append(f"\tvmv.v.x\t{z}, x0\t\t# нулевой вектор")
        L.append(f"\tvsub.vv\t{z}, {z}, {r}\t\t# (-x)")
        pool.release(r)
        return z
    op = node[1]
    if op not in VINSTR:
        raise ValueError(f"векторной инструкции для '{op}' нет")
    left = emit_node(node[2], pool, L, mutant)
    right = emit_node(node[3], pool, L, mutant)
    L.append(f"\t{VINSTR[op]}\t{left}, {left}, {right}\t\t# {op}")
    pool.release(right)
    return left


# ------------------------------------------------- трансформации дерева ----
def transform(ast, kind):
    """Варианты того же дерева, КОТОРЫЕ МЕНЯЮТ ФУНКЦИЮ: мутация, не меняющая
    результат, ничего не проверяет (пустой мутант отсекается отдельно).

    kind: "drop_root_op" | ("opmap", {из: в}) | ("swap", источник: приёмник)
    Подмены задаются ДИНАМИЧЕСКИ из операций, реально присутствующих в
    выражении: фиксированный список ('&'->'|') бесполезен, когда '&' в условии
    нет, -- именно так я получил две ложные 'не поймано' на среднем условии.
    """
    if ast[0] in ("leaf", "const"):
        if isinstance(kind, tuple) and kind[0] == "swap" and ast[0] == "leaf" \
                and ast[1] == kind[1]:
            return ("leaf", kind[2])
        return ast
    if ast[0] == "neg":
        return ("neg", transform(ast[1], kind))
    _, op, l, r = ast
    if kind == "drop_root_op":
        return l                       # самый внешний оператор отброшен
    if isinstance(kind, tuple) and kind[0] == "opmap":
        mapping = kind[1]
        return ("bin", mapping.get(op, op),
                transform(l, kind), transform(r, kind))
    if isinstance(kind, tuple) and kind[0] == "swap":
        return ("bin", op, transform(l, kind), transform(r, kind))
    raise ValueError(f"неизвестная мутация {kind!r}")


def all_ops(node):
    return {n[1] for n in iter_nodes(node) if n[0] == "bin"}


def changes_function(kind, ast, expr, cols, n):
    """Пустой мутант (не меняет выход ни на одном элементе) не доказывает
    ничего: например, подмена старшинств бесполезна, если все побитовые
    операции уже обёрнуты в явные скобки, а подмена '&'->'|' бессмысленна,
    когда '&' в условии отсутствует."""
    try:
        mutated = transform(ast, kind)
    except ValueError:
        return False
    alt = model_eval(mutated, cols, n)
    ref = model_eval(ast, cols, n)
    return any(a != b for a, b in zip(alt, ref))


def emit(ast, mutant=None):
    # check_sol_prereq ищет подстроки vsetvli/vle32/vse32 find()ом по ВСЕМУ
    # тексту файла, включая комментарии. Поэтому для мутанта "без конфигурации"
    # заголовок не должен содержать это слово вовсе.
    cfg_word = "конфигурирующая инструкция" if mutant == "no_vsetvli" else "vsetvli"
    L = [".globl solution"]
    L.append("# lab7_vectors: поэлементная обработка массивов расширением V")
    L.append("# a0=arr1 a1=arr2 a2=arr3 a3=arr4 a4=len(счётчик) a5=res")
    L.append("# элементы int32; VLEN=256 -> 8 дорожек; strip mining:")
    L.append(f"# {cfg_word} даёт VL = min(8, a4), поэтому последний частичный")
    L.append("# прогон обрабатывает ровно VL элементов и не выходит за malloc")
    L.append("# (официальные длины 70..100 не кратны 8).")
    L.append("# Регистровая дисциплина: скалярно используются только a0..a5 и")
    L.append("# t0 (VL), t1 (шаг в байтах), t2 (константа); сохраняемые")
    L.append("# вызываемым кодом регистры (s*, fp, gp, tp, ra) не затрагиваются")
    L.append("# -- main.c чекера компилируется без -O и может держать в них")
    L.append("# живые значения через вызов solution(); вызовов нет -> стека нет;")
    L.append("# векторно: v1..v4 хранят загруженные массивы и НИКОГДА не служат")
    L.append("# назначением операции (каждый лист копируется в свой t-регистр),")
    L.append("# поэтому повторное использование arr_i в выражении корректно.")
    L.append("solution:")
    if mutant == "no_vsetvli":
        # ВАЖНО: в комментариях не должно быть подстрок vsetvli/vle32/vse32 --
        # check_sol_prereq ищет их простым find() по всему тексту файла, иначе
        # мутант "без конфигурации" был бы принят статикой.
        L.append("\tli\tt0, 8\t\t\t# МУТАНТ: нет конфигурирующей инструкции")
        L.append("\tmv\tt3, t0\t\t# МУТАНТ: лишний скалярный регистр")
    elif mutant == "fixed_vl8":
        L.append("\tli\tt0, 8\t\t\t# МУТАНТ: VL всегда 8, игнорируем остаток")
    else:
        L.append("\tvsetvli\tt0, a4, e32\t\t# t0 = VL = min(8, a4)")
    L.append("\tslli\tt1, t0, 2\t\t# t1 = VL*4 -- шаг указателей в байтах")
    for i, name in enumerate(("arr1", "arr2", "arr3", "arr4")):
        L.append(f"\tvle32.v\t{BASE_VEC[name]}, (a{i})\t\t# {name}[0..VL)")

    pool = Pool(TEMP_VEC)
    res = emit_node(ast, pool, L,
                    mutant=mutant if str(mutant or "").startswith("swap:")
                    else None)
    L.append(f"\tvse32.v\t{res}, (a5)\t\t# res[0..VL) = результат")
    L.append(f"\t# пик живости t-векторов: {pool.peak} из {len(TEMP_VEC)}")

    if mutant == "no_advance":
        L.append("\t# МУТАНТ: указатели не сдвигаем -> бесконечно повторяем кусок")
    elif mutant == "advance_counter":
        L.append("\t# МУТАНТ: a4 тоже считаем указателем")
        for r in POINTER_REGS:
            L.append(f"\tadd\t{r}, {r}, t1")
        L.append("\tadd\ta4, a4, t1")
    elif mutant in ("no_vsetvli", "fixed_vl8"):
        for r in POINTER_REGS:
            L.append(f"\tadd\t{r}, {r}, t1")
    else:
        for r in POINTER_REGS:
            L.append(f"\tadd\t{r}, {r}, t1\t\t# следующий кусок")
    if mutant == "single_chunk":
        L.append("\t# МУТАНТ: цикла нет -> обработаны только первые 8 элементов")
    elif mutant in ("no_vsetvli", "fixed_vl8"):
        L.append("\tsub\ta4, a4, t0\t\t# осталось")
        L.append("\tbgt\ta4, x0, solution")
    else:
        L.append("\tsub\ta4, a4, t0\t\t# осталось элементов")
        L.append("\tbgt\ta4, x0, solution\t\t# пока a4 > 0")
    if mutant == "clobber_s0":
        L.append("\tli\ts0, 0\t\t\t# МУТАНТ: портим callee-saved регистр")
    L.append("ret")
    return "\n".join(L) + "\n"


# ======================================================= оракулы и прогон ----
def numpy_oracle(expr, cols, n):
    """Ровно вычисление Lab7Vectors._generate_tests: eval над np.int32-массивами."""
    ns = {k: np.array(cols[k][:n], dtype=np.int32) for k in BASE_VEC}
    return eval(expr, {"__builtins__": None}, ns)      # noqa: S307


def make_input(cols, n):
    lines = [f"{n} "]
    lines += [" ".join(str(int(x)) for x in cols[k][:n]) for k in BASE_VEC]
    return "\n".join(lines)


def _md5(path):
    """Контроль пересборки бинарника: без него мутационный тест может молча
    гонять СТАРОЕ решение и показывать 'поймано' там, где проверки не было."""
    if not os.path.exists(path):
        return "НЕТ ФАЙЛА"
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def run_case(task, expr, cols, n, timeout):
    """Один прогон через РЕАЛЬНЫЙ код-путь чекера (тот же бинарник, тот же jail)."""
    exp_arr = numpy_oracle(expr, cols, n)
    expected = " ".join(map(str, exp_arr))
    test = TestItem(input_str=make_input(cols, n), showed_input=None,
                    expected=expected, compare_func=task._compare_default)
    old = task.run_timeout
    task.run_timeout = timeout
    t0 = time.monotonic()
    try:
        got = task.run_solution(test)
    finally:
        task.run_timeout = old
    return got, expected, time.monotonic() - t0


def adaptive_runs(task, expr, cols_total, chunk, timeout, label):
    """Гоняем сетку чанками; при таймауте чанк уменьшается вдвое (официальный
    лимит 5 с -- прогон обязан успевать, иначе верификация нереалистична).
    Уменьшение имеет нижнюю границу в один виток (LANES): дальше дробить нечего,
    и мы обязаны завершиться ошибкой, а не крутиться бесконечно."""
    n_all = len(cols_total["arr1"])
    done, runs, max_dt, cur, i = 0, 0, 0.0, chunk, 0
    floor = LANES * max(1, (n_all + chunk - 1) // chunk)   # ~1 виток на чанк
    floor = max(LANES, min(chunk, floor))
    while i < n_all:
        n = min(cur, n_all - i)
        sub = {k: cols_total[k][i:i + n] for k in BASE_VEC}
        got, _, dt = run_case(task, expr, sub, n, timeout)
        max_dt = max(max_dt, dt)
        if got is not None and "превысило ограничение" in str(got[0]):
            if cur <= floor:
                return (got, done, runs, max_dt,
                        f"чанк {cur} не укладывается в {timeout} с и дальше "
                        f"дробить некуда (floor={floor})")
            cur = max(floor, cur // 2)
            print(f"  {label}: чанк {n} не успел за {timeout} с -> уменьшен до {cur}")
            continue
        if got is not None:
            print(f"  {label}: FAIL на элементе [{i}:{i + n}]:\n"
                  f"     получено  {str(got[0])[:200]!r}\n"
                  f"     ожидалось {str(got[1])[:200]!r}")
            return got, done, runs, max_dt, None
        i += n
        done += n
        runs += 1
        cur = chunk
    return None, done, runs, max_dt, None


# ================================================================== main ----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("-e", "--exp-length", type=int, default=8)
    ap.add_argument("-o", "--operations", default="+,-,*,&,|")
    ap.add_argument("-b", "--brackets", type=float, default=0.5)
    ap.add_argument("-m", "--minuses", type=float, default=0.0)
    ap.add_argument("-l", "--array-length", type=int, default=70)
    ap.add_argument("-d", "--max-length-deviation", type=int, default=30)
    ap.add_argument("--n-tests", type=int, default=50)
    ap.add_argument("--solution", default="/host/solution.s")
    ap.add_argument("--pool-size", type=int, default=16,
                    help="размер граничного пула int32 (pool**4 комбинаций)")
    ap.add_argument("--random-cases", type=int, default=20000,
                    help="дополнительных случайных элементов int32")
    ap.add_argument("--chunk", type=int, default=4096)
    ap.add_argument("--run-timeout", type=float, default=5.0,
                    help="официальный RUN_TIMEOUT чекера")
    ap.add_argument("--no-mutants", action="store_false", dest="mutants")
    ap.add_argument("--mutant-elems", type=int, default=64,
                    help="размер контрольного набора для мутантов. Брать его "
                         "надо из СЛУЧАЙНОЙ части сетки: первые элементы "
                         "граничной сетки имеют arr1=0 (pool_vals[0]), а "
                         "выражение заканчивается на '& arr1', поэтому результат "
                         "тождественно 0 и любая семантическая поломка "
                         "выглядит 'не пойманной'. Это не свойство чекера, а "
                         "вырожденный контрольный набор -- см. самопроверку ниже.")
    ap.add_argument("--deep-probes", type=int, default=30,
                    help="сколько выражений той же формы (тот же генератор "
                         "чекера, другие сиды) прогнать на глубину: проверяет "
                         "достаточность пула временных векторных регистров и "
                         "порядок их освобождения на деревьях длины -e")
    args = ap.parse_args()

    for bad in ("/", "%", "<<", ">>"):
        if bad in args.operations.split(","):
            print(f"ОПА: операции {bad!r} нет ни в векторном наборе, ни в "
                  f"numpy-int32-семантике чекера")
            return 25

    # артефакты чекера (main.c, sol.s, prog.x) -- в отдельный каталог
    os.makedirs("/tmp/w7", exist_ok=True)
    os.chdir("/tmp/w7")

    task = Lab7Vectors(length=args.exp_length, minuses=args.minuses,
                       brackets=args.brackets, operations=args.operations,
                       array_length=args.array_length,
                       max_length_deviation=args.max_length_deviation,
                       seed=args.seed, tests_num=args.n_tests,
                       fail_on_first_test=False, jail_exec="chroot",
                       jail_path="/tmp/jail")
    task.generate_task()
    expr = task.expression
    print(f"=== условие (Lab7Vectors.generate_task, seed={args.seed}) ===")
    print(f"  выражение      : {expr}")
    print(f"  со старшинством C: {unparse(parse_expr(expr))}")
    print(f"  операции={task.operations} длина={task.length} скобки={task.brackets} "
          f"минусы={task.minuses}")
    print(f"  массивы        : {task.array_length}..{task.array_length + task.max_length_deviation} "
          f"элементов, значения [{task.min_value}, {task.max_value}] ({task.elem_class.__name__})")
    print(f"  дорожек в регистре: {LANES} (VLEN=256 / e32)")

    ast = parse_expr(expr)
    leaves = sorted({n[1] for n in iter_nodes(ast) if n[0] == "leaf"})
    ops_used = sorted({n[1] for n in iter_nodes(ast) if n[0] == "bin"})
    print(f"  массивы в выражении: {leaves}   операции: {ops_used}")
    if not set(leaves) <= set(BASE_VEC):
        return 19
    for op in ops_used:
        if op not in VINSTR:
            print(f"ОПА: нет векторной инструкции для {op!r}")
            return 26

    # ---------- два оракула ДО запуска машины ----------
    pool_vals = [0, 1, -1, 2, -2, 3, I32MIN, I32MIN + 1, I32MAX, I32MAX - 1,
                 -(1 << 16), (1 << 16) - 1, 0x0F0F0F0F, -17, 17,
                 (1 << 30), -(1 << 30), 0x5A5A5A5A, -0x5A5A5A5A,
                 (1 << 31) - 8][:args.pool_size]
    combos = list(itertools.product(pool_vals, repeat=4))
    cols = {name: [c[i] for c in combos] for i, name in enumerate(BASE_VEC)}
    print(f"\n=== граничный пул int32: {len(pool_vals)} значений -> "
          f"{len(combos)} комбинаций (arr1,arr2,arr3,arr4) ===")
    print("  " + " ".join(str(v) for v in pool_vals))

    rng = np.random.default_rng(args.seed)
    if args.random_cases:
        # high ИСКЛЮЧИТЕЛЕН у default_rng.integers -> +1, чтобы I32MAX попадал
        rnd = {name: [int(x) for x in rng.integers(I32MIN, I32MAX + 1,
                                                   size=args.random_cases,
                                                   dtype=np.int64)]
               for name in BASE_VEC}
        for name in BASE_VEC:
            cols[name] += rnd[name]
        print(f"  + {args.random_cases} случайных элементов int32")
    n_all = len(cols["arr1"])

    ref = [int(x) for x in numpy_oracle(expr, cols, n_all)]
    mine = model_eval(ast, cols, n_all)
    bad = [(i, ref[i], mine[i]) for i in range(n_all) if ref[i] != mine[i]]
    print(f"=== сверка оракулов на {n_all} элементах: numpy-eval (как в чекере) "
          f"vs мой независимый int32-разбор: расхождений {len(bad)} ===")
    for b in bad[:3]:
        print(f"   idx={b[0]}: numpy={b[1]} модель={b[2]} "
              f"(arr=({cols['arr1'][b[0]]},{cols['arr2'][b[0]]},"
              f"{cols['arr3'][b[0]]},{cols['arr4'][b[0]]}))")
    if bad:
        return 12
    neg = sum(1 for v in ref if v < 0)
    print(f"  отрицательных результатов: {neg} из {n_all} -> побитовые операции "
          f"над значениями со знаком реально проверяются (не только «положительные»)")

    # ---------- эмит, байтовый контроль, статика ----------
    src = emit(ast)
    assert not src.startswith("\ufeff"), "BOM в начале решения"
    assert src.splitlines()[0] == ".globl solution", src.splitlines()[0]
    assert src.splitlines()[-1] == "ret", src.splitlines()[-1]
    for path in (args.solution, "/tmp/w7/solution.s"):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(src)
    with open(args.solution, "rb") as fh:
        head = fh.read(4)
    has_bom = head[:3] == b"\xef\xbb\xbf"
    print(f"\n=== байтовый контроль записанного файла: {head.hex()} "
          f"({'BOM!' if has_bom else 'OK: без BOM'}) ===")
    if has_bom:
        return 22
    print(f"=== solution.s -> {args.solution} ===")
    print(src)

    print("=== статические требования: РЕАЛЬНЫЙ check_sol_prereq чекера ===")
    task.load_student_solution(args.solution)
    prereq_err = task.check_sol_prereq()
    print(f"  check_sol_prereq -> {prereq_err if prereq_err else 'None (пройдено)'}")
    if prereq_err:
        return 11
    # сверх требований чекера: регистровая дисциплина и отсутствие вызовов
    ok = True
    for kw in ("jal", "ecall", "jr", "jalr"):
        hits = [l.strip() for l in src.splitlines() if kw in l.split("#")[0].split()]
        print(f"  инструкций '{kw}': {len(hits)}"
              f"{'' if not hits else ' ' + str(hits[:3])}")
        if hits:
            ok = False
    used_scalar = set()
    for l in src.splitlines():
        for tok in re.findall(r"\b(?:s[0-9]{1,2}|fp|gp|tp|ra)\b", l.split("#")[0]):
            used_scalar.add(tok)
            ok = False
    print(f"  callee-saved/ra упомянуты: {sorted(used_scalar) or 'нет (OK)'}")
    # strip-mining цикл обязан завершаться: a4 уменьшается на VL каждый виток
    body = src[src.index("solution:"):]
    # (backslash внутри выражения f-строки запрещён до Python 3.12 -> выносим)
    sets_vl = re.search(r"vsetvli\s+t0,\s*a4", body)
    dec_a4 = re.search(r"sub\s+a4,\s*a4,\s*t0", body)
    adv = sorted(set(re.findall(r"add\s+(a[05]),\s*\1,\s*t1", body)))
    counts_as_ptr = re.search(r"add\s+a4,\s*a4,\s*t1", body)
    print(f"  vsetvli задаёт t0 из a4: {bool(sets_vl)}")
    print(f"  a4 уменьшается на t0: {bool(dec_a4)}")
    print(f"  сдвиг указателей: {adv} (a4 среди них нет: {not counts_as_ptr})")
    if not (sets_vl and dec_a4):
        ok = False
    if counts_as_ptr:
        print("  !! a4 (счётчик) сдвигается как указатель -- цикл не завершится")
        ok = False
    if not ok:
        return 13

    # ---------- сборка РЕАЛЬНЫМ кодом чекера ----------
    print("=== сборка (Lab7Vectors.compile -> _compile_internal, -march=rv64iv -static) ===")
    err = task.compile()
    if err is not None:
        print("!! " + err[:1200])
        return 14
    print("  компиляция и линковка: OK (внешних символов нет)")

    # ---------- официальные тесты: ровно тот путь, что --mode check ----------
    print(f"\n=== официальные тесты ({args.n_tests} шт, run_tests чекера) ===")
    task._generate_tests()
    lens = [int(t.input_str.split()[0]) for t in task.tests]
    t0 = time.monotonic()
    passed, msg = task.run_tests()
    dt = time.monotonic() - t0
    print(f"  длины: min={min(lens)} max={max(lens)}; кратных 8: "
          f"{sum(1 for x in lens if x % LANES == 0)} (частичный хвост есть всегда)")
    print(f"  run_tests -> passed={passed} ({msg}) за {dt:.2f} с "
          f"({dt / max(1, len(task.tests)):.2f} с/тест при лимите {task.run_timeout})")
    if not passed:
        print(msg[:1500])
        return 15

    # ---------- исчерпывающая сетка граничных значений ----------
    print(f"\n=== исчерпывающая сетка: {n_all} элементов чанками по {args.chunk} "
          f"(лимит {args.run_timeout} с, как в официальной проверке) ===")
    got, done, runs, max_dt, why = adaptive_runs(
        task, expr, cols, args.chunk, args.run_timeout, "сетка")
    if got is not None or why:
        return 16
    print(f"  проверено элементов: {done} в {runs} прогона(ах), "
          f"максимум {max_dt:.2f} с/прогон -> все совпали с оракулом чекера")

    # ---------- границы длины ----------
    # Список границ СТРОИТСЯ ИЗ УСЛОВИЯ, а не хардкодится: официальные длины
    # равны array_length..array_length+deviation (здесь 200..230), поэтому
    # проверяем всё вокруг них плюс кратности числу дорожек (частичный хвост).
    al, dv = args.array_length, args.max_length_deviation
    lens = {0, 1, 2, 3, LANES - 1, LANES, LANES + 1, 2 * LANES - 1, 2 * LANES,
            2 * LANES + 1, al - 2, al - 1, al, al + 1, al + 2,
            al + dv - 1, al + dv, al + dv + 1}
    lens |= {k * LANES + d for k in range(1, 5) for d in (-1, 0, 1)}
    lens = sorted(n for n in lens if 0 <= n <= al + dv + 8)
    print(f"\n=== границы длины (условие: {al}..{al + dv} элементов, "
          f"{len(lens)} значений, частичный последний VL-чанк) ===")
    for n in lens:
        sub = {name: [int(x) for x in
                      rng.integers(I32MIN, I32MAX + 1, size=max(n, 1),
                                   dtype=np.int64)]
               for name in BASE_VEC}
        for name in BASE_VEC:          # подмешиваем граничные значения в начало
            for j, v in enumerate([I32MIN, I32MAX, -1, 0, 1, I32MIN + 1]):
                if j < n:
                    sub[name][j] = v
        got, _, dtx = run_case(task, expr, sub, n, args.run_timeout)
        if got is not None:
            print(f"  FAIL n={n}: получено {str(got[0])[:160]!r}\n"
                  f"     ожидалось {str(got[1])[:160]!r}")
            return 17
        print(f"  n={n:4d}: OK (витков {-( -n // LANES) if n else 0}, "
              f"последний VL={n % LANES or LANES}, {dtx:.2f} с)")

    # ---------- мутационные тесты ----------
    if args.mutants:
        print("\n=== мутационные тесты ===")
        print("Цель: показать, что мой прогон СПОСОБЕН отличить неправильное "
              "решение от правильного. Если поломка не поймана, верификация "
              "ничего не доказывает (ровно так я нашёл фейковый прогон в lab6).")
        # берём элементы из СЛУЧАЙНОЙ части сетки: там все четыре массива
        # произвольные, поэтому любая семантическая поломка меняет вывод
        rnd_start = len(combos)
        small = {name: cols[name][rnd_start:rnd_start + args.mutant_elems]
                 for name in BASE_VEC}
        n_small = len(small["arr1"])
        # Мутант fixed_vl8 (VL принудительно 8) ОТЛИЧАЕТСЯ от правильного
        # решения только когда длина НЕ кратна числу дорожек: иначе он просто
        # совпадает с корректным прогоном и "не поймать" его было бы моей
        # ошибкой в дизайне теста, а не свойством чекера.
        if n_small % LANES == 0:
            n_small -= 1
            small = {name: small[name][:n_small] for name in BASE_VEC}
            print(f"  контрольный набор укорочен до {n_small}, чтобы длина не "
                  f"была кратна {LANES} дорожкам (иначе мутант fixed_vl8 "
                  f"тождественно совпадает с правильным решением)")
        # самотест контрольного набора: если ожидаемый вывод КОНСТАНТЕН
        # (например все нули из-за внешнего '& arr1' при arr1=0), то ни одна
        # семантическая поломка на нём не будет видна -- набор вырожден.
        exp_small = [int(x) for x in numpy_oracle(expr, small, n_small)]
        distinct = len(set(exp_small))
        print(f"  контрольный набор мутантов: {n_small} элементов, "
              f"различных ожидаемых значений: {distinct}")
        if distinct < 2:
            print("  !! ВЫРОЖДЕННЫЙ НАБОР: ожидаемый результат одинаков во всех "
                  "элементах, мутации на нём проверять бессмысленно")
            return 21
        ops_here = sorted(all_ops(ast))
        leaves_here = sorted({n[1] for n in iter_nodes(ast) if n[0] == "leaf"})
        print(f"  операции в выражении: {ops_here}; массивы: {leaves_here}")
        mutants = []
        vacuous = []
        # (A) подмена КАЖДОЙ присутствующей операции на КАЖДУЮ другую:
        # фиксированный набор ('&'->'|') бессилен, когда '&' в условии нет.
        for a in ops_here:
            for b in ops_here:
                if a == b:
                    continue
                kind = ("opmap", {a: b})
                if not changes_function(kind, ast, expr, small, n_small):
                    vacuous.append(f"{a}->{b}")
                    continue
                def mk(k=kind):
                    return emit(transform(ast, k))
                mutants.append((f"op_{a}_as_{b}",
                                f"все '{a}' заменены на '{b}' "
                                f"({VINSTR[a]} -> {VINSTR[b]})", mk, "run"))
        if vacuous:
            print(f"  пустые подмены (не меняют функцию, отброшены осознанно): "
                  f"{', '.join(vacuous)}")
        # (B) потеря внешнего оператора
        if changes_function("drop_root_op", ast, expr, small, n_small):
            mutants.append(("drop_root_op", "потерян внешний оператор выражения",
                            lambda: emit(transform(ast, "drop_root_op")), "run"))
        # (C) лист одного массива загружается из другого
        if len(leaves_here) >= 2:
            src, dst = leaves_here[0], leaves_here[1]
            mtag = f"swap:{src}:{dst}"

            def mk_swap(t=mtag):
                return emit(ast, mutant=t)
            if changes_function(("swap", src, dst), ast, expr, small, n_small):
                mutants.append((f"swap_{src}_{dst}",
                                f"лист {src} загружается как {dst}", mk_swap, "run"))
        # (D) структурные поломки самого векторного кода
        mutants += [
            ("no_advance", "указатели не сдвигаются между витками",
             lambda: emit(ast, mutant="no_advance"), "run"),
            ("single_chunk", "нет цикла: обработаны только первые 8 элементов",
             lambda: emit(ast, mutant="single_chunk"), "run"),
            ("fixed_vl8", "VL фиксирован 8 -> выход за границы malloc на хвосте",
             lambda: emit(ast, mutant="fixed_vl8"), "run"),
            ("advance_counter", "a4 (счётчик) сдвигается как указатель",
             lambda: emit(ast, mutant="advance_counter"), "run"),
            ("no_vsetvli", "нет конфигурирующей векторной инструкции",
             lambda: emit(ast, mutant="no_vsetvli"), "prereq"),
            ("clobber_s0", "портится сохраняемый регистр s0",
             lambda: emit(ast, mutant="clobber_s0"), "audit"),
        ]
        miss = []
        for name, desc, build_src, kind in mutants:
            msrc = build_src()
            with open("/tmp/w7/mutant.s", "w", encoding="utf-8", newline="\n") as fh:
                fh.write(msrc)
            body = msrc[msrc.index("solution:"):]
            audited = {
                "clobber_s0": bool(re.search(r"\bs[0-9]\b", body)),
                "advance_counter": bool(re.search(r"add\s+a4,\s*a4,\s*t1", body)),
            }.get(name, False)
            mtask = Lab7Vectors(length=args.exp_length, minuses=args.minuses,
                                brackets=args.brackets, operations=args.operations,
                                array_length=args.array_length,
                                max_length_deviation=args.max_length_deviation,
                                seed=args.seed, jail_exec="chroot",
                                jail_path="/tmp/jail")
            mtask.generate_task()
            mtask.load_student_solution("/tmp/w7/mutant.s")
            layers, bad = [], False
            # md5 бинарника снимаем ДО компиляции мутанта: сравнение "после
            # компиляции и после прогона" всегда равно само себе и ничего не
            # доказывает (именно так я получил ложные 10 'не поймано').
            before = _md5("/tmp/jail/prog.x")
            e_prereq = mtask.check_sol_prereq()
            if e_prereq is not None:
                layers.append("статика чекера: " + e_prereq[:60].replace("\n", " "))
            else:
                cerr = mtask.compile()
                after = _md5("/tmp/jail/prog.x")
                if cerr is not None:
                    layers.append("сборка чекера: " + cerr[:60].replace("\n", " "))
                else:
                    if before == after:
                        # бинарник не пересобран -> прогон был бы фейком
                        layers.append("!! бинарник НЕ пересобрался, мутант "
                                      "фактически не проверялся")
                        bad = True
                    else:
                        g, exp_head, _ = run_case(mtask, expr, small, n_small,
                                                   args.run_timeout)
                        if g is not None:
                            obt = str(g[0]).replace("\n", " ")
                            # Показываем ПЕРВОЕ расхождение, а не голые префиксы:
                            # у мутантов "не сдвигать указатели" / "без цикла"
                            # первые 8 элементов совпадают с эталоном (res[8:]
                            # просто не инициализирован), и по префиксу в 60
                            # символов отказ выглядел бы как ложный.
                            o_tok, e_tok = obt.split(), exp_head.split()
                            numeric = all(re.fullmatch(r"-?\d+", t)
                                          for t in o_tok)
                            if not numeric:
                                # прогон отказал не значением, а кодом выхода
                                # (SEGFAULT при выходе за malloc) или таймаутом
                                layers.append("отказ прогона (не значением): "
                                              + obt[:90])
                            else:
                                diff_at = next(
                                    (i for i in range(min(len(o_tok), len(e_tok)))
                                     if o_tok[i] != e_tok[i]), None)
                                if diff_at is None and len(o_tok) != len(e_tok):
                                    diff_at = min(len(o_tok), len(e_tok))
                                if diff_at is None:      # защита от None в отчёте
                                    diff_at = len(o_tok)
                                rng_txt = (f"первое расхождение в элементе #{diff_at}: "
                                           f"получено {o_tok[diff_at]}, "
                                           f"ожидалось {e_tok[diff_at]}"
                                           if diff_at is not None else
                                           f"длины строк {len(o_tok)} vs {len(e_tok)}")
                                layers.append(f"отказ прогона: совпало префиксом "
                                              f"из {diff_at} элементов, "
                                              f"всего в прогоне {n_small}")
                                layers.append("             " + rng_txt)
            caught = bool(layers) and not bad
            note = ""
            if kind == "audit" and audited and not layers:
                note = " (ловится только моим аудитом: чекер ABI не сверяет)"
                caught = True
            print(f"  [{'ПОЙМАНО' if caught else 'НЕ ПОЙМАНО':10}] {name:16} "
                  f"{desc}{note}")
            for lay in layers:
                print(f"             -> {lay}")
            if not caught:
                miss.append(name)
        if miss:
            print(f"\n!! не поймано: {miss} -> верификация не доказывает")
            return 18
        task.load_student_solution(args.solution)
        if task.compile() is not None:
            return 20
        print("  все поломки пойманы; правильное решение пересобрано")

    # ---------- проба старшинств ----------
    # Если сегодняшнее выражение целиком расставлено явными скобками, подмена
    # старшинств НЕ меняет дерево, и мутационный тест на него бессилен. Но
    # завтра условие может быть без скобок, поэтому старшинство проверяется
    # отдельно: синтетические выражения из ТОГО ЖЕ набора операций, без скобок,
    # прогоняются через железо и сверяются с numpy (у Python и C приоритеты
    # + - & | ^ совпадают, так что numpy -- независимый эталон).
    print("\n=== проба старшинств C на синтетических выражениях ===")
    same = (unparse(parse_expr(expr)) == unparse(parse_expr(expr, True)))
    if same:
        print("  сегодняшнее выражение НЕ проверяет старшинство: все побитовые")
        print("  операции обёрнуты в явные скобки, поэтому подмена приоритетов")
        print("  даёт идентичное дерево (мутация пуста -> проверяем здесь)")
    else:
        print("  сегодняшнее выражение САМО проверяет старшинство "
              "(подмена приоритетов меняет дерево)")
    ops_present = sorted(all_ops(ast))
    bitw = [o for o in ops_present if PREC[o] <= 3]
    addi = [o for o in ops_present if PREC[o] >= 4]
    print(f"  набор операций условия: {ops_present} "
          f"(аддитивные {addi}, побитовые {bitw})")
    pstart = len(combos)
    pn = 24
    pcols = {name: cols[name][pstart:pstart + pn] for name in BASE_VEC}
    ptask = Lab7Vectors(length=args.exp_length, minuses=args.minuses,
                        brackets=args.brackets, operations=args.operations,
                        array_length=args.array_length,
                        max_length_deviation=args.max_length_deviation,
                        seed=args.seed, jail_exec="chroot", jail_path="/tmp/jail")
    ptask.generate_task()

    def run_probe(tag, items, note):
        """Дифференциальная проба: эмитим СИНТЕТИЧЕСКИЕ выражения тем же
        генератором и сверяем каждый прогон с numpy-эталоном на железе."""
        bad = 0
        for i, p in enumerate(items):
            try:
                psrc = emit(parse_expr(p))
            except RuntimeError as exc:
                # исчерпан пул временных векторных регистров: на условиях этой
                # формы решение перестало собираться -> это провал, не шум
                print(f"  [{tag} {i}] {p}: ПУЛ РЕГИСТРОВ ИСЧЕРПАН -> {exc}")
                bad += 1
                continue
            with open("/tmp/w7/probe.s", "w", encoding="utf-8", newline="\n") as fh:
                fh.write(psrc)
            ptask.load_student_solution("/tmp/w7/probe.s")
            if ptask.check_sol_prereq() is not None or ptask.compile() is not None:
                print(f"  [{tag} {i}] {p}: НЕ СОБРАЛОСЬ")
                bad += 1
                continue
            g, _, _ = run_case(ptask, p, pcols, pn, args.run_timeout)
            if g is not None:
                print(f"  [{tag} {i}] {p}: РАСХОЖДЕНИЕ -> {str(g[0])[:70]!r}")
                bad += 1
        print(f"  проба {tag}: {len(items)} выражений по {pn} элементов "
              f"= {len(items) * pn} сверок на железе; расхождений: {bad}"
              f"  ({note})")
        return bad

    pbad = 0
    # (A) старшинство и ассоциативность: цепочки из 4 операндов БЕЗ скобок
    trio_src = (addi + bitw) if (bitw and addi) else ops_present
    probes_a = [f"arr1 {t[0]} arr2 {t[1]} arr3 {t[2]} arr4"
                for t in itertools.product(trio_src, repeat=3)]
    pbad += run_probe("старшинство", probes_a,
                      "цепочки без скобок -> приоритеты C и левая ассоциативность")

    # (B) унарный минус: сегодняшнее условие его НЕ содержит (хотя -m 0.5
    # задан), поэтому путь эмит (-x) = vsub от нулевого вектора остался бы
    # непроверенным вовсе. Проверяем его на синтетике, включая переполнение
    # -INT32_MIN.
    probes_b = []
    for t in itertools.product(ops_present, repeat=3):
        probes_b.append(f"(-arr1) {t[0]} arr2 {t[1]} (-arr3) {t[2]} arr4")
    probes_b += [f"-arr1 {t[0]} -arr2" for t in ops_present]
    pbad += run_probe("унарный-минус", probes_b,
                      "путь эмит (-x), включая заворот -INT32_MIN")

    # (C) глубокие деревья той же ФОРМЫ, что у этого варианта условий: берём
    # НАСТОЯЩИЙ генератор чекера (get_expression) с ДРУГИМИ сидами -- тогда
    # расстановка скобок/минусов, длина и набор операций идентичны сегодняшним.
    # Здесь ловится нехватка временных векторных регистров и ошибки порядка
    # освобождения пула: на плоском условии (-e 3) этого не видно вовсе.
    probes_c, seen = [], set()
    for s in range(1, 4001):
        if len(probes_c) >= args.deep_probes:
            break
        try:
            cand = get_expression(list(BASE_VEC), ops_present, args.exp_length,
                                  s, args.minuses, args.brackets)
        except ValueError:
            continue
        if cand in seen:
            continue
        seen.add(cand)
        probes_c.append(cand)
    depths = max(len(unparse(parse_expr(p))) for p in probes_c)
    pbad += run_probe("глубина", probes_c,
                      f"выражения того же генератора: длина {args.exp_length} "
                      f"операторов, скобки {args.brackets}, минусы "
                      f"{args.minuses}; макс. длина дерева {depths} символов")
    print(f"  итоговых расхождений по всем пробам: {pbad}")
    if pbad:
        return 23
    task.load_student_solution(args.solution)
    if task.compile() is not None:
        return 20
    print("  правильное решение пересобрано после проб")

    print(f"\nИТОГ: официальные run_tests passed={passed}; сетка {done} элементов; "
          f"границы длины; мутации пойманы; пробы старшинства/минуса/глубины "
          f"без расхождений -> решение готово к --mode check")
    return 0


if __name__ == "__main__":
    sys.exit(main())

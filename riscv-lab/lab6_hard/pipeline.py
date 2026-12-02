#!/usr/bin/env python3
"""Генерация и верификация решения lab6_interrupt (таблица обработчиков прерываний).

Условие берётся из того же кода, что использует проверяющая система
(Lab6Interrupt.generate_task -> random_expressions.get_expression), поэтому
генератор работает для ЛЮБОГО seed'а, а не только для сегодняшнего.

Протокол (главный источник -- main.cpp системы проверки, packed-структуры):

    table_t:  int8_t unused[6]; int32_t n; entry_t data[32]
    entry_t:  int64_t (*function_ptr)(); int16_t cnt        -- 10 байт на строку

    offsets:  n            -> listener_table + 6   (int32, НЕвыровненно!)
              data[i].ptr  -> listener_table + 10 + 10*i    (int64)
              data[i].cnt  -> listener_table + 10 + 10*i + 8 (int16, 2 байта)

    init_table(): memset всей таблицы 0x7F, n := n_entries, строки 0..n-1
    получают cnt = rand() и function_ptr = basic_handler; stud_entry_index =
    n_entries, то есть наша строка -- ПЕРВАЯ СВОБОДНАЯ, и она же последняя
    использованная после load.

Три вещи, которые ломают проверку, если их упустить:

  1. Счётчик -- 2 байта. Запись 8 байтами (sd) по смещению +8 затирает первые
     6 байт СЛЕДУЮЩЕЙ строки -> check_integrity() падает с "поменяла не ту
     строку в таблице". Поэтому везде sh/lh, а указатель пишется отдельно, 8
     байтами по смещению +0.
  2. Заголовок n -- int32 по смещению 6, то есть НЕвыровненно. Проверено: этот
     QEMU такие обращения выполняет (см. ниже), а сам GCC для этой же packed-
     структуры генерирует ld/sd/lw (137/87/37 вхождений в Lab6Interrupt_main.o).
  3. ABI. main.cpp компилируется без оптимизации, поэтому вызывающий код может
     держать живые значения в callee-saved регистрах. Мы не трогаем s0..s11/fp
     вообще: только t0..t6 и a0..a7 (caller-saved). Работы с стеком нет, ra не
     меняется (ни одного jal), поэтому ret возвращает управление вызывающему.

Обработчик узнаёт СВОЮ строку из приватной переменной my_row в .bss своего же
объекта: load сохраняет туда адрес строки. Приватный символ не мешает фильтру
разрешённых внешних символов (allowed_symbols = a, b, c, listener_table),
потому что nm -a помечает его как локальный (b), а фильтр смотрит только U.

Верификация:
  * воспроизведение сборки чекера (g++ -c -static studwork.o, nm -a, линковка с
    /app/Lab6Interrupt_main.o, запуск chroot /tmp/jail /qemu-riscv64 prog.x);
  * 50 ОФИЦИАЛЬНЫХ тестов: _generate_tests() сидируется random.seed(seed), так
    что набор полностью воспроизводим;
  * ПОВЫШЕННАЯ СЛОЖНОСТЬ = аргументы лежат во всём int64 (CLI без --*-min/--*-max
    даёт None -> np.iinfo(int64).min/max), поэтому вместо перебора по маленькому
    диапазону гоняем ГРАНИЧНУЮ СЕТКУ int64 (границы типа и их соседи, степени
    двойки, все знаковые комбинации побитовых операций) плюс случайные наборы,
    и отдельно считаем наборы, где унарный минус переполняет;
  * независимый оракул: свой разбор выражения с явным заворачиванием в int64,
    сверенный с numpy-eval чекера на ВСЕХ наборах прогона;
  * МУТАЦИОННЫЕ тесты: намеренно сломанные варианты обязаны проваливаться теми
    же сообщениями системы проверки, иначе моя верификация ничего не доказывает.

Примечание 3 из задания ("задержку лучше реализовывать в начале цикла") к lab6
НЕ ПРИМЕНИМО: в этой лаборатории нет никакого цикла в нашем коде -- main.cpp
системы проверки сам вызывает обработчик n_calls раз из своего while (n_calls--),
а load/on_event/unload — прямолинейные процедуры без циклов. Проверено по
тексту решения: ни одного переходящего обратно на метку внутри (см. аудит jal/jr
и отсутствие циклических структур в эмите).
"""
import argparse
import itertools
import re
import subprocess
import sys
import warnings

import numpy as np

# Повышенная сложность: переполнение int64 в выражении возникает на многих
# граничных наборах НАМЕРЕННО (b = INT64_MIN -> -b не представимо). Именно его
# семантику мы сверяем, поэтому предупреждения numpy глушим глобально -- они
# шумят и в _generate_tests системы проверки.
warnings.filterwarnings("ignore")
np.seterr(all="ignore")
from riscv_course.lab6_interrupt.lab6_interrupt import (
    Lab6Interrupt, DEFAULT_BINARY_OPERATIONS, DEFAULT_LENGTH,
    DEFAULT_MINUSES_THRESHOLD, DEFAULT_BRACKETS_THRESHOLD,
    DEFAULT_N_CALLS_PER_TEST, DEFAULT_N_ENTRIES_AT_START,
)
import riscv_course.random_expressions.random_expressions as gen

CXX = "riscv64-unknown-linux-gnu-g++"
NM = "nm -a"
JAIL = "/tmp/jail"
MAIN_OBJ = "/app/Lab6Interrupt_main.o"
ALLOWED_SYMBOLS = ["a", "b", "c", "listener_table"]

# layout таблицы (из main.cpp, #pragma pack(push,1))
OFF_N = 6           # int32_t n в заголовке
HDR_SIZE = 10       # unused[6] + n[4]
ROW_SIZE = 10       # function_ptr[8] + cnt[2]
OFF_PTR = 0
OFF_CNT = 8
MAX_ENTRIES = 32

MAGIC = 0x1122334455667788

# пулы регистров: a0 зарезервирован под результат, t5/t6 под обновление счётчика
EXPR_POOL = ["t0", "t1", "t2", "t3", "t4", "a1", "a2", "a3", "a4", "a5", "a6", "a7"]
CNT_POOL = ["t5", "t6"]
ABI_FORBIDDEN = (
    [f"s{i}" for i in range(12)] + ["fp", "gp", "tp"]
    + [f"x{i}" for i in [3, 4, 8, 9] + list(range(18, 28))]
)
ASM_OP = {"+": "add", "-": "sub", "&": "and", "|": "or", "^": "xor"}
PREC = {"|": 1, "^": 2, "&": 3, "+": 4, "-": 4}


# ============================================================== парсер ====
TOK = re.compile(r"\s*(\(|\)|[-+&|^]|\*|//|%|a|b|c|\d+)")


def tokenize(s):
    pos, out = 0, []
    while True:
        if not s[pos:].strip():
            break
        m = TOK.match(s, pos)
        if not m:
            raise ValueError(f"не разобрано: {s[pos:pos + 24]!r}")
        out.append(m.group(1))
        pos = m.end()
    return out


class Parser:
    """Приоритеты Си: унарный минус, затем *, затем +-, затем & ^ |."""

    def __init__(self, toks):
        self.t, self.i = toks, 0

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
            return ("neg", self.atom())
        if tok == "+":
            self.eat()
            return self.atom()
        if tok in ("a", "b", "c"):
            return ("leaf", self.eat())
        if tok is not None and tok.isdigit():
            return ("const", int(self.eat()))
        raise ValueError(f"неожиданный токен {tok!r}")

    def mul(self):
        v = self.atom()
        while self.peek() == "*":
            self.eat()
            v = ("bin", "*", v, self.atom())
        return v

    def add(self):
        v = self.mul()
        while self.peek() in ("+", "-"):
            op = self.eat()
            v = ("bin", op, v, self.mul())
        return v

    def band(self):
        v = self.add()
        while self.peek() == "&":
            self.eat()
            v = ("bin", "&", v, self.add())
        return v

    def bxor(self):
        v = self.band()
        while self.peek() == "^":
            self.eat()
            v = ("bin", "^", v, self.band())
        return v

    def bor(self):
        v = self.bxor()
        while self.peek() == "|":
            self.eat()
            v = ("bin", "|", v, self.bxor())
        return v


def parse_expr(s):
    p = Parser(tokenize(s))
    v = p.bor()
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


# ================================================== независимый оракул =====
M64 = (1 << 64) - 1


def s64(v):
    v &= M64
    return v - (1 << 64) if v >> 63 else v


def independent_eval(node, vals):
    """Своя семантика int64 (двоичное дополнение), без numpy."""
    k = node[0]
    if k == "leaf":
        return s64(vals[node[1]])
    if k == "const":
        return s64(node[1])
    if k == "neg":
        return s64(-independent_eval(node[1], vals))
    op = node[1]
    x = independent_eval(node[2], vals)
    y = independent_eval(node[3], vals)
    if op == "+":
        return s64(x + y)
    if op == "-":
        return s64(x - y)
    if op == "*":
        return s64(x * y)
    # Python-овские побитовые операции над отрицательными дают бесконечную
    # двоичную дополнение; s64() отбрасывает старшие биты -- то же, что и
    # аппаратное and/or/xor на rv64.
    return s64({"&": x & y, "|": x | y, "^": x ^ y}[op])


# ======================================================= генератор asm ====
class Pool:
    def __init__(self, regs):
        self.regs = list(regs)
        self.free = list(regs)
        self.peak = 0

    def alloc(self):
        if not self.free:
            raise RuntimeError("пул регистров исчерпан")
        r = self.free.pop(0)
        self.peak = max(self.peak, len(self.regs) - len(self.free))
        return r

    def release(self, r):
        self.free.append(r)
        self.free.sort(key=self.regs.index)


def emit_expr(node, pool, lines):
    """Эмитит вычисление node, возвращает регистр с результатом."""
    kind = node[0]
    if kind == "leaf":
        dst = pool.alloc()
        tmp = pool.alloc()
        lines.append(f"\tla\t{tmp}, {node[1]}\t\t# {node[1]} -- int64 в памяти")
        lines.append(f"\tld\t{dst}, 0({tmp})")
        pool.release(tmp)
        return dst
    if kind == "const":
        dst = pool.alloc()
        lines.append(f"\tli\t{dst}, {node[1]}")
        return dst
    if kind == "neg":
        r = emit_expr(node[1], pool, lines)
        lines.append(f"\tsub\t{r}, x0, {r}\t\t# (-x) = 0 - x")
        return r
    op = node[1]
    left = emit_expr(node[2], pool, lines)
    right = emit_expr(node[3], pool, lines)
    lines.append(f"\t{ASM_OP[op]}\t{left}, {left}, {right}\t\t# {op}")
    pool.release(right)
    return left


def row_addr(dst_base, idx_reg, lines, tmp1, tmp2, comment):
    """&data[idx] = listener_table + 10 + 10*idx; умножение сдвигом (без M-расш.)."""
    lines.append(f"\t{slli}\t{tmp1}, {idx_reg}, 3")
    lines.append(f"\t{slli}\t{tmp2}, {idx_reg}, 1")
    lines.append(f"\tadd\t{tmp1}, {tmp1}, {tmp2}\t\t# 10*{idx_reg}")
    lines.append(f"\tadd\t{dst_base}, {dst_base}, {tmp1}")
    lines.append(f"\taddi\t{dst_base}, {dst_base}, {HDR_SIZE}\t\t# {comment}")


def emit_solution(ast, mutant=None):
    """Генерация solution.s. mutant -- имя намеренно сломанного варианта."""
    L = []                     # .text
    L.append(".globl load")
    L.append(".globl unload")
    L.append("\t.text")
    L.append("# ----------------------------------------------------------------")
    L.append("# load: ставим обработчик в ПЕРВУЮ СВОБОДНУЮ строку таблицы")
    L.append("# ----------------------------------------------------------------")
    L.append("load:")
    L.append("\tla\tt0, listener_table")
    L.append(f"\tlw\tt1, {OFF_N}(t0)\t\t# int32 n по НЕвыровненному смещению 6")
    L.append("\tli\tt2, 10")
    L.append("\tslli\tt3, t1, 3")
    L.append("\tslli\tt4, t1, 1")
    L.append("\tadd\tt3, t3, t4\t\t# 10*n (умножение сдвигом: M-расширение не нужно)")
    L.append("\tadd\tt3, t3, t0")
    L.append(f"\taddi\tt3, t3, {HDR_SIZE}\t\t# t3 = &data[n] (заголовок {HDR_SIZE} байт)")
    if mutant == "no_ptr_init":
        L.append("\t\t\t\t# МУТАНТ: указатель на обработчик не устанавливаем")
    else:
        L.append("\tla\tt4, on_event")
        L.append(f"\tsd\tt4, {OFF_PTR}(t3)\t\t# указатель: 8 байт, строка 10 байт")
    if mutant == "wide_cnt":
        L.append(f"\tsd\tx0, {OFF_CNT}(t3)\t\t# МУТАНТ: 8 байтами вместо 2 ->")
        L.append("\t\t\t\t# затираем первые 6 байт СЛЕДУЮЩЕЙ строки")
    elif mutant == "cnt_int32":
        L.append(f"\tsw\tx0, {OFF_CNT}(t3)\t\t# МУТАНТ: 4 байтами вместо 2 ->")
        L.append("\t\t\t\t# затираем первые 2 байта указателя СЛЕДУЮЩЕЙ строки")
    elif mutant == "no_cnt_init":
        L.append("\t\t\t\t# МУТАНТ: счётчик не обнуляем (остаётся 0x7F7F)")
    else:
        L.append(f"\tsh\tx0, {OFF_CNT}(t3)\t\t# счётчик := 0, РОВНО 2 байта")
    L.append("\tla\tt4, my_row")
    L.append("\tsd\tt3, 0(t4)\t\t# запоминаем адрес своей строки для on_event/unload")
    if mutant == "no_header":
        L.append("\t\t\t\t# МУТАНТ: заголовок n не обновляется")
    else:
        L.append("\taddi\tt1, t1, 1")
        L.append(f"\tsw\tt1, {OFF_N}(t0)\t\t# n := n+1 (4 байта)")
    L.append("\tret")
    L.append("")
    L.append("# ----------------------------------------------------------------")
    L.append("# on_event: обработчик вызова; a0 -- результат, свой cnt ++")
    L.append("# ----------------------------------------------------------------")
    L.append("# Ни одного jal: ra не меняется, стека нет, callee-saved (s0..s11, fp)")
    L.append("# не трогаем вовсе -- вызывающий main.cpp компилируется без -O и может")
    L.append("# держать в них живые значения. Используем только t0..t6 и a0..a7.")
    L.append("on_event:")
    pool = Pool(EXPR_POOL)
    res = emit_expr(ast, pool, L)
    if res != "a0":
        L.append(f"\tmv\ta0, {res}\t\t# результат выражения в a0")
    L.append(f"\tla\tt5, my_row")
    L.append(f"\tld\tt6, 0(t5)\t\t# адрес своей строки")
    L.append(f"\tlh\tt5, {OFF_CNT}(t6)\t\t# текущий счётчик (int16, знаковое расширение)")
    if mutant == "no_cnt":
        L.append("\t\t\t\t# МУТАНТ: счётчик не увеличивается")
    else:
        L.append("\taddi\tt5, t5, 1")
        L.append(f"\tsh\tt5, {OFF_CNT}(t6)\t\t# запись РОВНО 2 байта: слот указателя цел")
    L.append("\tret")
    L.append("")
    L.append("# ----------------------------------------------------------------")
    L.append("# unload: снимаем свою строку с таблицы")
    L.append("# ----------------------------------------------------------------")
    L.append("# Наша строка -- последняя использованная (stud_entry_index = n_entries")
    L.append("# до load), поэтому удаление = уменьшение заголовка; сдвига остальных")
    L.append("# строк не происходит, и check_integrity() их находит нетронутыми.")
    L.append("unload:")
    if mutant == "unload_nothing":
        L.append("\t\t\t\t# МУТАНТ: ничего не снимаем (n остаётся n+1)")
        L.append("\tret")
    elif mutant == "unload_row0":
        L.append("\tla\tt1, listener_table")
        L.append(f"\tsd\tx0, {HDR_SIZE + OFF_PTR}(t1)\t\t# МУТАНТ: гасим СТРОКУ 0,")
        L.append("\t\t\t\t# а не свою -> check_integrity ловит подмену чужой строки")
        L.append(f"\tsh\tx0, {HDR_SIZE + OFF_CNT}(t1)")
        L.append("\tla\tt0, listener_table")
        L.append(f"\tlw\tt2, {OFF_N}(t0)")
        L.append("\taddi\tt2, t2, -1")
        L.append(f"\tsw\tt2, {OFF_N}(t0)")
        L.append("\tret")
    else:
        L.append("\tla\tt0, my_row")
        L.append("\tld\tt1, 0(t0)\t\t# адрес своей строки")
        L.append(f"\tsd\tx0, {OFF_PTR}(t1)\t\t# гасим указатель (8 байт внутри своей строки)")
        L.append(f"\tsh\tx0, {OFF_CNT}(t1)\t\t# и счётчик (2 байта)")
        L.append("\tla\tt0, listener_table")
        L.append(f"\tlw\tt2, {OFF_N}(t0)")
        L.append("\taddi\tt2, t2, -1")
        L.append(f"\tsw\tt2, {OFF_N}(t0)\t\t# n := n-1")
        L.append("\tret")
    L = [x for x in L if x is not None]

    data = ("\t.bss\n\t.align 3\n"
            "# приватная переменная: адрес нашей строки в таблице.\n"
            "# Локальный символ (nm: 'b'), поэтому фильтр разрешённых ВНЕШНИХ\n"
            "# символов (allowed_symbols) на него не реагирует.\n"
            "my_row:\n\t.space 8\n")
    return "\n".join(L) + "\n" + data


# ======================================================== сборка/запуск ====
def sh(cmd, timeout=120, stdin_bytes=None):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout,
                       input=stdin_bytes)
    return r.returncode, r.stdout.decode()


def build(src_path, prog=f"{JAIL}/prog.x"):
    rc, out = sh(f"{CXX} -c -static {src_path} -o {JAIL}/studwork.o")
    if rc:
        print("!! компиляция solution:\n" + out)
        return False, None
    rc, out = sh(f"{NM} {JAIL}/studwork.o")
    syms = [x.split() for x in out.splitlines() if len(x.split()) >= 3]
    forbidden = [s[-1] for s in syms if s[-2] == "U" and s[-1] not in ALLOWED_SYMBOLS]
    extern = [s[-1] for s in syms if s[-2] == "U"]
    print(f"  внешние (U) символы: {extern}")
    print(f"  запрещённые (вне allowed_symbols {ALLOWED_SYMBOLS}): {forbidden} "
          f"-> {'OK' if len(forbidden) <= 1 else 'ОШИБКА ЧЕКЕРА'}")
    if len(forbidden) > 1:
        return False, None
    rc, out = sh(f"{CXX} {MAIN_OBJ} {JAIL}/studwork.o -static -o {prog}")
    if rc:
        print("!! линковка:\n" + out)
        return False, None
    print(f"  линковка с {MAIN_OBJ}: OK -> {prog}")
    return True, prog


def run(inp, timeout=15):
    """Запуск в том же jail, что и у чекера, С ПЕРЕДАЧЕЙ stdin.

    Раньше stdin терялся (процесс получал EOF, main.cpp читал n_entries=0 и
    n_calls=0, молча возвращал 0) -- из-за этого прогон выглядел успешным, не
    выполнив НИ ОДНОГО вызова обработчика. Теперь это проверяется явно.
    """
    if not isinstance(inp, bytes):
        inp = inp.encode()
    rc, out = sh(f"chroot {JAIL} /qemu-riscv64 prog.x", timeout=timeout,
                 stdin_bytes=inp)
    return rc, out, inp


def expect_ran(inp, n_calls):
    """Подтверждаем, что прогон ДЕЙСТВИТЕЛЬНО обработал n_calls вызовов.

    Способ: тот же ввод, но с одним заведомо неверным ожидаемым результатом.
    Система проверки обязана сообщить "Неправильный ответ" -- значит все
    предыдущие вызовы были выполнены и сверены.
    """
    toks = inp.decode() if isinstance(inp, bytes) else inp
    bad = toks.split()
    idx = 2 + 4 * (n_calls - 1) + 3          # последнее expected
    bad[idx] = str(int(bad[idx]) ^ 0x5A5A)
    rc, out, _ = run(" ".join(bad))
    return ("Неправильный ответ" in out), out


def abi_audit(src):
    """Мы действительно не трогаем callee-saved? Проверка по тексту решения."""
    body = src[src.find("on_event:"):] if "on_event:" in src else src
    bad = []
    for raw in src.splitlines():
        code = raw.split("#")[0]
        toks = re.findall(r"[a-z0-9]+", code)
        for t in toks:
            if t in ABI_FORBIDDEN:
                bad.append((raw.strip(), t))
    if bad:
        print("  НАРУШЕНИЕ ABI:")
        for line, reg in bad[:8]:
            print(f"    {reg:4} в строке: {line}")
        return False
    print(f"  callee-saved (s0..s11, fp, gp, tp) не упоминаются нигде в файле: OK")
    # ни одного jal/ecall вне служебного кода чекера
    for kw in ("jal", "ecall", "jr"):
        hits = [l.strip() for l in src.splitlines()
                if kw in l.split("#")[0].split()]
        print(f"  инструкций '{kw}': {len(hits)} {'(OK: работаем без стека и без вызовов)' if not hits else hits[:3]}")
        if hits:
            return False
    # примечание 3 ("задержка в начале цикла"): у нас ЦИКЛОВ НЕТ вовсе, значит
    # ни одна ветка не может оказаться "в конце цикла". Проверяем это по тексту:
    # никаких backward-переходов (b*/j с целью выше текущей строки).
    labels = {}
    for i, l in enumerate(src.splitlines()):
        m = re.match(r"^([A-Za-z_]\w*):", l.split("#")[0].strip())
        if m:
            labels[m.group(1)] = i
    back = []
    for i, l in enumerate(src.splitlines()):
        code = l.split("#")[0].strip().split()
        if code and re.fullmatch(r"(b[a-z]*|j)", code[0]) and len(code) > 1:
            tgt = code[1].strip()
            if tgt in labels and labels[tgt] <= i:
                back.append((i, l.strip()))
    print(f"  обратных переходов (циклов): {len(back)} "
          f"{'(OK: решение прямолинейно, примечание 3 неприменимо)' if not back else back[:3]}")
    if back:
        return False
    return True


def prereq(src):
    ok = True

    def chk(c, msg):
        nonlocal ok
        print(("  OK   " if c else "  FAIL ") + msg)
        ok = ok and bool(c)

    chk(len(src.splitlines()) > 0, "файл не пуст")
    chk(src.find(".globl load") != -1, "'.globl load'")
    chk(src.find(".globl unload") != -1, "'.globl unload'")
    chk(src.find("load:") != -1, "метка 'load:'")
    chk(src.find("unload:") != -1, "метка 'unload:'")
    chk(src.find("on_event:") != -1, "метка 'on_event:'")
    return ok


# ============================================================= тесты ====
def make_input(n_entries, combos, expected_fn):
    parts = [str(n_entries), str(len(combos))]
    for a, b, c in combos:
        parts += [str(a), str(b), str(c), str(expected_fn(a, b, c))]
    return " ".join(parts)


def official_tests(seed, bounds, sol_path, n_tests=50):
    a_min, a_max, b_min, b_max, c_min, c_max = bounds
    task = Lab6Interrupt(a_min, a_max, b_min, b_max, c_min, c_max,
                         seed=seed, tests_num=n_tests,
                         fail_on_first_test=False, jail_exec="chroot",
                         jail_path=JAIL)
    task.load_student_solution(sol_path)
    task.generate_task()
    task._generate_tests()
    npass = nfail = 0
    msgs = []
    for t in task.tests:
        res = task._run_solution_internal(t)
        if res is None:
            npass += 1
        else:
            nfail += 1
            if len(msgs) < 2:
                msgs.append(str(res)[:400])
    print(f"  официальных тестов: {len(task.tests)}, pass={npass} fail={nfail}")
    for m in msgs:
        print("   " + m.replace("\n", "\n   "))
    return npass, nfail, task


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--a-min", type=int, default=None)
    ap.add_argument("--a-max", type=int, default=None)
    ap.add_argument("--b-min", type=int, default=None)
    ap.add_argument("--b-max", type=int, default=None)
    ap.add_argument("--c-min", type=int, default=None)
    ap.add_argument("--c-max", type=int, default=None)
    ap.add_argument("--random-cases", type=int, default=1500)
    ap.add_argument("--chunk", type=int, default=2000,
                    help="вызовов обработчика за один прогон (иначе stdin "
                         "слишком велик и упираемся в таймаут)")
    ap.add_argument("--solution", default="/host/solution.s")
    ap.add_argument("--n-tests", type=int, default=50)
    ap.add_argument("--mutants", action="store_true", default=True)
    args = ap.parse_args()

    # ---------- условие ----------
    expr = gen.get_expression(
        ["a", "b", "c"], DEFAULT_BINARY_OPERATIONS, DEFAULT_LENGTH, args.seed,
        DEFAULT_MINUSES_THRESHOLD, DEFAULT_BRACKETS_THRESHOLD, "-", True)
    print(f"=== выражение (seed={args.seed}, тот же вызов get_expression, "
          f"что и в generate_task) ===\n  {expr}")
    ast = parse_expr(expr)
    print(f"  дерево (мои приоритеты): {unparse(ast)}")
    leaves = sorted({n[1] for n in iter_nodes(ast) if n[0] == "leaf"})
    print(f"  переменные в выражении: {leaves}")
    if not set(leaves) <= {"a", "b", "c"}:
        return 19

    compiled = compile(expr, "<string>", "eval")

    def numpy_ref(a, b, c):
        """Ровно вычисление чекера: np.int64-аргументы, eval, astype(int64).

        Предупреждения о переполнении подавлены: в повышенной сложности они
        возникают НА МНОГИХ наборах намеренно (b = INT64_MIN даёт -INT64_MIN,
        что не представимо) -- именно это поведение и сверяется с rv64.
        """
        ns = {"a": np.int64(a), "b": np.int64(b), "c": np.int64(c)}
        with np.errstate(all="ignore"):
            return int(np.array(eval(compiled, {"__builtins__": None}, ns)
                                ).astype(np.int64))

    def indep_ref(a, b, c):
        return independent_eval(ast, {"a": a, "b": b, "c": c})

    # ---------- набор точек: граничная сетка int64 + случайные ----------
    bounds = (args.a_min, args.a_max, args.b_min, args.b_max, args.c_min, args.c_max)
    lo = {"a": args.a_min, "b": args.b_min, "c": args.c_min}
    hi = {"a": args.a_max, "b": args.b_max, "c": args.c_max}
    for k in lo:
        if lo[k] is None:
            lo[k] = np.iinfo(np.int64).min
        if hi[k] is None:
            hi[k] = np.iinfo(np.int64).max

    # Значения, которые реально могут попасть в выражение: границы типа,
    # соседи границы (переполнение -b и ^/| вокруг знака), степени двойки,
    # нули/единицы и значения, дающие все 4 комбинации знаков побитовых операций.
    I64MIN, I64MAX = np.iinfo(np.int64).min, np.iinfo(np.int64).max
    edge = sorted({0, 1, -1, 2, -2, 3, -3, 5, I64MAX, I64MIN, I64MIN + 1,
                   I64MAX - 1, -(2 ** 62), 2 ** 62, (1 << 63) - 1 >> 1,
                   1 << 32, -(1 << 32), 1 << 16, -(1 << 16), 0x5A5A, -0x5A5A,
                   I64MIN >> 1, I64MAX >> 1})
    edge = [v for v in edge if lo["a"] <= v <= hi["a"]]
    print(f"\n=== граничная сетка: {len(edge)} значений на переменную "
          f"({len(edge) ** 3} троек) ===")
    print("  " + " ".join(str(v) for v in edge))

    combos = list(itertools.product(edge, edge, edge))
    # случайные по всему диапазону: сетка не покрывает произвольные узоры битов
    import random as _rnd
    _rnd.seed(args.seed)
    for _ in range(args.random_cases):
        combos.append((_rnd.randint(lo["a"], hi["a"]),
                       _rnd.randint(lo["b"], hi["b"]),
                       _rnd.randint(lo["c"], hi["c"])))
    # и专门но случайные пары «граничное + случайное», чтобы переполнение
    # возникало на одном аргументе из трёх
    for _ in range(args.random_cases):
        v = [_rnd.randint(lo["a"], hi["a"]), _rnd.randint(lo["b"], hi["b"]),
             _rnd.randint(lo["c"], hi["c"])]
        j = _rnd.randrange(3)
        v[j] = _rnd.choice(edge)
        combos.append(tuple(v))

    disagree = [(a, b, c, numpy_ref(a, b, c), indep_ref(a, b, c))
                for a, b, c in combos if numpy_ref(a, b, c) != indep_ref(a, b, c)]
    print(f"\n=== сверка оракулов на {len(combos)} наборах (a,b,c) ===")
    print(f"  numpy-eval (как в чекере) vs мой независимый разбор: "
          f"расхождений {len(disagree)}")
    for d in disagree[:3]:
        print(f"   a={d[0]} b={d[1]} c={d[2]}: numpy={d[3]} indep={d[4]}")
    if disagree:
        return 12
    # отдельный счётчик: сколько наборов вообще дают переполнение знаковым
    over = sum(1 for a, b, c in combos if b == I64MIN)
    print(f"  наборов, где -b переполняет int64 (b = INT64_MIN): {over}")

    # ---------- эмит и статические проверки ----------
    src = emit_solution(ast)
    # BOM убивает сборку: чекер читает файл как utf-8, \ufeff попадает в первую
    # строку и ассемблер выдаёт "unrecognized opcode `<feff>.globl load'".
    # Windows PowerShell 5.1 добавляет BOM каждым Set-Content -Encoding UTF8,
    # поэтому файл должен писаться только отсюда и только без BOM.
    assert not src.startswith("\ufeff"), "BOM в начале решения"
    assert src.splitlines()[0] == ".globl load", src.splitlines()[0]
    for path in (args.solution, "/tmp/solution.s"):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(src)
    with open(args.solution, "rb") as fh:
        head = fh.read(4)
    has_bom = head[:3] == b"\xef\xbb\xbf"
    print(f"\n=== байтовый контроль записанного файла: {head.hex()} "
          f"({'BOM!' if has_bom else 'OK: без BOM'}) ===")
    if has_bom:
        return 22
    print(f"\n=== solution.s -> {args.solution} ===")
    print(src)
    print("=== статические требования (check_sol_prereq) ===")
    if not prereq(src):
        return 11
    print("=== аудит ABI и отсутствия внешних вызовов ===")
    if not abi_audit(src):
        return 13

    print("=== сборка (повторяет _compile_internal чекера) ===")
    ok, _ = build("/tmp/solution.s")
    if not ok:
        return 14

    # ---------- официальные тесты ----------
    print(f"\n=== официальные тесты (seed={args.seed}, воспроизводимо) ===")
    op, of, task = official_tests(args.seed, bounds, args.solution, args.n_tests)
    if of:
        return 15

    # ---------- исчерпывающий прогон по чанкам ----------
    # Арифметика выражения НЕ зависит от n_entries, поэтому полную сетку int64
    # гоняем на основном официальном значении n_entries=5, а для остальных
    # (0,1,4,6,31 -- границы размещения нашей строки в таблице) берём подмножество
    # граничных троек: там меняется только индекс строки, не вычисление.
    small = [t for t in combos if t[0] in edge and t[1] in edge and t[2] in edge]
    small = small[::max(1, len(small) // 600)][:600]
    print(f"\n=== прогон: полная сетка {len(combos)} наборов на n_entries=5, "
          f"{len(small)} граничных на остальных ===")
    total_calls = 0
    for n_entries in [DEFAULT_N_ENTRIES_AT_START - 1, DEFAULT_N_ENTRIES_AT_START,
                      DEFAULT_N_ENTRIES_AT_START + 1, 0, 1, MAX_ENTRIES - 1]:
        pts = combos if n_entries == DEFAULT_N_ENTRIES_AT_START else small
        chunks = [pts[i:i + args.chunk] for i in range(0, len(pts), args.chunk)]
        done = 0
        for ci, part in enumerate(chunks):
            inp = make_input(n_entries, part, numpy_ref)
            rc, out, _ = run(inp, timeout=120)
            if rc != 0 or out.strip():
                print(f"  n_entries={n_entries} чанк {ci + 1}/{len(chunks)}: "
                      f"FAIL rc={rc}")
                print("\n".join("     " + l for l in out.strip().splitlines()[:6]))
                return 16
            # подтверждение, что вызовы ДЕЙСТВИТЕЛЬНО выполнены (иначе прогон
            # получает EOF, читает n_calls=0 и молча возвращает 0)
            if ci == 0 or ci == len(chunks) - 1:
                ran, why = expect_ran(inp, len(part))
                if not ran:
                    print(f"  n_entries={n_entries} чанк {ci + 1}: ПРОГОН НЕ "
                          f"ПОДТВЕРЖДЁН -- подмена последнего результата не "
                          f"вызвала отказа")
                    print("     " + (why.strip().splitlines()[-1]
                                     if why.strip() else "пустой вывод"))
                    return 20
            done += len(part)
        total_calls += done
        print(f"  n_entries={n_entries:2d} (наша строка -> индекс {n_entries}): "
              f"вызовов={done} в {len(chunks)} чанг(ах), все приняты")
    print(f"  итого вызовов обработчика: {total_calls}, все результаты и "
          f"инкременты счётчика приняты системой проверки")

    # ---------- мутационные тесты ----------
    if args.mutants:
        print("\n=== мутационные тесты: ломаем решение, система проверки обязана "
              "поймать КОНКРЕТНЫМ сообщением ===")
        # (мутант, что ломаем, какое сообщение main.cpp ожидаем)
        mutants = [
            ("wide_cnt", "счётчик 8 байтами (sd вместо sh) в load",
             "поменяла не ту строку"),
            ("cnt_int32", "счётчик 4 байтами (sw вместо sh) в load",
             "поменяла не ту строку"),
            ("no_cnt_init", "не обнулять счётчик в load",
             "не установила значение счетчика"),
            ("no_ptr_init", "не устанавливать указатель в load",
             "не установила указатель"),
            ("no_header", "не обновлять заголовок n в load",
             "неправильно обновила заголовок таблицы (либо не обновила его вообще)"),
            ("no_cnt", "не увеличивать счётчик в on_event",
             "счетчик количества вызовов"),
            ("unload_nothing", "не снимать обработчик в unload",
             "неправильно обновила заголовок таблицы"),
            ("unload_row0", "гасить строку 0 вместо своей в unload",
             "поменяла не ту строку"),
        ]
        miss = 0
        for name, desc, want in mutants:
            msrc = emit_solution(ast, mutant=name)
            open("/tmp/mutant.s", "w", encoding="utf-8", newline="\n").write(msrc)
            ok, _ = build("/tmp/mutant.s")
            if not ok:
                print(f"  {desc}: сборка отказала (не считается пойманием)")
                miss += 1
                continue
            inp = make_input(5, combos[:20], numpy_ref)
            rc, out, _ = run(inp)
            first = next((l.strip() for l in out.splitlines() if l.strip()), "")
            caught = (rc != 0) and (want in out)
            print(f"  [{name}] {desc}: rc={rc} "
                  f"{'ПРИНЯТО' if caught else 'НЕ ПОЙМАНО КАК ОЖИДАЛОСЬ'}")
            print(f"      сообщение: {first[:110]}")
            if not caught:
                miss += 1
        # мутант с неверным выражением
        bad_ast = ("bin", "&", ("leaf", "a"), ("leaf", "b"))
        msrc = emit_solution(bad_ast)
        open("/tmp/mutant.s", "w", encoding="utf-8", newline="\n").write(msrc)
        ok, _ = build("/tmp/mutant.s")
        if not ok:
            return 21
        rc, out, _ = run(make_input(5, combos[:20], numpy_ref))
        first = next((l.strip() for l in out.splitlines() if l.strip()), "")
        caught = rc != 0 and "Неправильный ответ" in out
        print(f"  [bad_expr] подмена выражения на (a & b): rc={rc} "
              f"{'ПРИНЯТО' if caught else 'НЕ ПОЙМАНО'}")
        print(f"      сообщение: {first[:110]}")
        if not caught:
            miss += 1
        if miss:
            print(f"\n!! {miss} поломок НЕ подтверждены ожидаемым сообщением -- "
                  f"верификация не доказывает корректность")
            return 17

        # восстановить правильное решение в jail
        build("/tmp/solution.s")
        print("  все поломки ловятся конкретными сообщениями системы проверки")

    print(f"\nИТОГ: официальные pass={op} fail={of}; "
          f"исчерпывающий прогон {total_calls} вызовов принят; мутации ловятся")
    return 0


if __name__ == "__main__":
    sys.exit(main())

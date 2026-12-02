#!/usr/bin/env python3
"""Генератор и верификация solution для lab4_string.

Условие берётся из того же кода, которым пользуется проверяющая система
(riscv_course.random_expressions.string_operations), поэтому один и тот же
конвейер покрывает любой seed и любой набор/порядок операций:

  * DigitModuloStringOperation  -> таблица 256 байт, замена на месте
  * CaseStringOperation         -> таблица 256 байт, замена на месте
  * UnderscoreStringOperation   -> подсчёт '_' по всей строке, десятичная
                                   запись числа, замена каждого ' ' (меняет длину)
  * ReplaceSubstringStringOperation -> жадный непериодный скан слева направо
                                   (меняет длину)

Семантика Python сохранена буквально, включая:
  - условие применяется ПОСЛЕ предыдущих операций (порядок важен: вставленные
    цифры не проходят через уже применённую операцию над цифрами);
  - str.replace не перезаписывает уже заменённый фрагмент;
  - число '_' считается ДО замены пробелов (оно же вставляется).
"""
import argparse
import random
import subprocess
import sys

import riscv_course.random_expressions.string_operations as so
from riscv_course.base_module.base_task import TestItem
from riscv_course.lab4_string.lab4_string import Lab4String

CC = "riscv64-unknown-linux-gnu-gcc"
BUF_SIZE = 65536
VOWELS = so.VOWELS
CONSONANTS = so.CONSONANTS


class L:
    """Генератор уникальных меток."""

    def __init__(self, prefix=".L"):
        self.n = 0
        self.p = prefix

    def new(self, tag=""):
        self.n += 1
        return f"{self.p}{self.n}{tag}"


# ------------------------------------------------------------- таблицы ----
def digit_table(divisor):
    tab = list(range(256))
    for d in range(10):
        tab[ord("0") + d] = ord("0") + (d % divisor)
    return tab


def case_table(is_upper, is_vowel):
    letters = VOWELS if is_vowel else CONSONANTS
    tab = list(range(256))
    for b in range(128):
        ch = chr(b)
        if ch.upper() in letters:
            r = ch.upper() if is_upper else ch.lower()
            assert len(r) == 1 and ord(r) < 256, (ch, r)
            tab[b] = ord(r)
    return tab


# ------------------------------------------------------------- блоки ----
def blk_read(l, buf):
    """Читать весь stdin в buf (до EOF; перевод строки не требуется)."""
    a, b, c = l.new("rd_end"), l.new("rd_chk"), l.new("rd_loop")
    return f"""
	la	t0, {buf}
	li	t1, 0
{a}:
	li	t2, {BUF_SIZE - 4096}
	bge	t1, t2, {b}
	li	a7, 63
	li	a0, 0
	add	a1, t0, t1
	li	a2, 4096
	ecall
	bltz	a0, {b}
	beqz	a0, {b}
	add	t1, t1, a0
	j	{a}
{b}:
"""


def blk_translate(l, tab, buf):
    """Замена байтов по таблице 256 значений, на месте."""
    start, loop, cont, end = (l.new("tr_a"), l.new("tr_l"), l.new("tr_c"), l.new("tr_e"))
    return f"""
	la	t0, {buf}
	la	t2, {tab}
	li	t3, 0
{loop}:
	bge	t3, t1, {end}
	add	t4, t0, t3
	lbu	t5, 0(t4)
	add	t5, t5, t2
	lbu	t5, 0(t5)
	sb	t5, 0(t4)
	addi	t3, t3, 1
	j	{loop}
{end}:
"""


def blk_underscore(l, threshold, divisor, buf, other):
    """cnt = число '_'; rep = dec(cnt) если cnt <= threshold иначе dec(cnt % divisor);
    каждый ' ' -> rep. Длина меняется -> пишем в other."""
    cnt_l, cnt_c, cnt_inc, cnt_nx, cnt_e = (l.new("us_cl"), l.new("us_cc"), l.new("us_inc"),
                                            l.new("us_nx"), l.new("us_ce"))
    mod_l, mod_e = l.new("us_ml"), l.new("us_me")
    two, have = l.new("us_two"), l.new("us_have")
    rp_l, rp_sp, rp_cp, rp_cend, rp_ns, rp_nx, rp_e = (
        l.new("us_pl"), l.new("us_psp"), l.new("us_cl"), l.new("us_cend"),
        l.new("us_nsp"), l.new("us_nx"), l.new("us_pe"))
    return f"""
	la	t0, {buf}
	li	t2, 0
	li	t3, 0
{cnt_l}:
	bge	t3, t1, {cnt_e}
	add	t4, t0, t3
	lbu	t5, 0(t4)
	li	t6, 95
	beq	t5, t6, {cnt_inc}
	j	{cnt_nx}
{cnt_inc}:
	addi	t2, t2, 1
{cnt_nx}:
	addi	t3, t3, 1
	j	{cnt_l}
{cnt_e}:
	li	t6, {threshold}
	ble	t2, t6, {mod_e}
	li	t6, {divisor}
{mod_l}:
	blt	t2, t6, {mod_e}
	sub	t2, t2, t6
	j	{mod_l}
{mod_e}:
	# t2 = значение 0..14 -> десятичная запись в rep_buf, len в t3, ptr в t4
	li	t3, 1
	la	t4, rep_buf
	addi	t4, t4, 1
	li	t5, 10
	bge	t2, t5, {two}
	# однозначное: одна цифра в rep_buf+1
	li	t5, 48
	add	t5, t5, t2
	sb	t5, 0(t4)
	j	{have}
{two}:
	# двузначное: десятки ('1') в rep_buf+0, единицы в rep_buf+1
	addi	t4, t4, -1
	li	t5, 49
	sb	t5, 0(t4)
	li	t5, 10
	sub	t2, t2, t5
	li	t5, 48
	add	t5, t5, t2
	sb	t5, 1(t4)
	li	t3, 2
{have}:
	la	t2, {other}
	li	t5, 0
	li	a1, 0
{rp_l}:
	bge	a1, t1, {rp_e}
	add	a2, t0, a1
	lbu	a3, 0(a2)
	li	a4, 32
	bne	a3, a4, {rp_ns}
	li	a5, 0
{rp_cp}:
	bge	a5, t3, {rp_cend}
	add	a2, t4, a5
	lbu	a3, 0(a2)
	add	a2, t2, t5
	sb	a3, 0(a2)
	addi	t5, t5, 1
	addi	a5, a5, 1
	j	{rp_cp}
{rp_cend}:
	j	{rp_nx}
{rp_ns}:
	add	a2, t2, t5
	sb	a3, 0(a2)
	addi	t5, t5, 1
{rp_nx}:
	addi	a1, a1, 1
	j	{rp_l}
{rp_e}:
	add	t1, t5, x0
"""


def blk_replace(l, old, new, buf, other):
    """Жадная непериодная замена old -> new слева направо (семантика str.replace)."""
    loop, nomatch, cloop, cend, end = (l.new("rs_l"), l.new("rs_nm"), l.new("rs_cl"),
                                       l.new("rs_ce"), l.new("rs_e"))
    cmps = ""
    for k, ch in enumerate(old):
        cmps += f"""	lbu	a3, {k}(a2)
	li	a4, {ord(ch)}
	bne	a3, a4, {nomatch}
"""
    return f"""
	la	t0, {buf}
	la	a6, new_str
	la	t2, {other}
	li	t5, 0
	li	a1, 0
{loop}:
	bge	a1, t1, {end}
	add	a2, a1, {len(old)}
	bgt	a2, t1, {nomatch}
	add	a2, t0, a1
{cmps}	li	t6, {len(new)}
	li	a5, 0
{cloop}:
	bge	a5, t6, {cend}
	add	a3, a6, a5
	lbu	a3, 0(a3)
	add	a4, t2, t5
	sb	a3, 0(a4)
	addi	t5, t5, 1
	addi	a5, a5, 1
	j	{cloop}
{cend}:
	addi	a1, a1, {len(old)}
	j	{loop}
{nomatch}:
	add	a2, t0, a1
	lbu	a3, 0(a2)
	add	a4, t2, t5
	sb	a3, 0(a4)
	addi	t5, t5, 1
	addi	a1, a1, 1
	j	{loop}
{end}:
	add	t1, t5, x0
"""


def blk_write(l, buf):
    """Вывести [buf, buf+t1) в stdout через write (со зацикливанием на частичный write)."""
    loop, end = l.new("wr_l"), l.new("wr_e")
    return f"""
	la	t0, {buf}
	li	t2, 0
{loop}:
	bge	t2, t1, {end}
	li	a7, 64
	li	a0, 1
	add	a1, t0, t2
	sub	a2, t1, t2
	ecall
	bltz	a0, {end}
	add	t2, t2, a0
	j	{loop}
{end}:
	li	a0, 0
	li	a7, 93
	ecall
"""


# ------------------------------------------------------------- сборка ----
def emit(seed, num_operations):
    ops = so.generate_operations(seed, num_operations)
    return emit_ops(ops)


def emit_ops(ops):
    l = L()
    cur = "bufA"
    other = "bufB"
    data, text = [], []
    text.append(".globl main")
    text.append("\t.text")
    text.append("main:")
    text.append(blk_read(l, cur))

    for i, op in enumerate(ops, 1):
        name = type(op).__name__
        if name == "DigitModuloStringOperation":
            tab = f"tab{i}"
            data.append(f"{tab}:\n" + "\n".join(
                "\t.byte " + ",".join(str(v) for v in digit_table(op.divisor)[j:j + 8])
                for j in range(0, 256, 8)))
            text.append(f"\t# {i}. {op.get_text()}")
            text.append(blk_translate(l, tab, cur))
        elif name == "CaseStringOperation":
            tab = f"tab{i}"
            data.append(f"{tab}:\n" + "\n".join(
                "\t.byte " + ",".join(str(v) for v in case_table(op.is_upper, op.is_vowel)[j:j + 8])
                for j in range(0, 256, 8)))
            text.append(f"\t# {i}. {op.get_text()}")
            text.append(blk_translate(l, tab, cur))
        elif name == "UnderscoreStringOperation":
            text.append(f"\t# {i}. {op.get_text()}")
            text.append(blk_underscore(l, op.threshold, op.divisor, cur, other))
            cur, other = other, cur
        elif name == "ReplaceSubstringStringOperation":
            data.append("old_str:\t.ascii \"" + op.old.replace("\"", "\\\"") + "\"")
            data.append("new_str:\t.ascii \"" + op.new.replace("\"", "\\\"") + "\"")
            text.append(f"\t# {i}. {op.get_text()}")
            text.append(blk_replace(l, op.old, op.new, cur, other))
            cur, other = other, cur
        else:
            raise ValueError(f"неизвестная операция {name}")

    text.append("\t# вывод результата в stdout")
    text.append(blk_write(l, cur))

    body = "\n".join(text)
    tail = ("\n\t.data\n\t.align 3\nrep_buf:\n\t.space 4\n"
            + "\n".join(data)
            + f"\n\t.bss\n\t.align 4\nbufA:\n\t.space {BUF_SIZE}\n"
            + f"bufB:\n\t.space {BUF_SIZE}\n")
    return body + tail, ops, cur


# ------------------------------------------------------- верификация ----
def build(path, out="/tmp/prog.x"):
    for cmd in (f"{CC} -c -static {path} -o /tmp/sol.o",
                f"{CC} /tmp/sol.o -static -o {out}"):
        r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
        if r.returncode:
            print(f"!! {cmd}\n{r.stdout.decode()}")
            return False
    return True


def static_checks(src):
    lines = src.strip().splitlines()
    ok = True
    def chk(c, msg):
        nonlocal ok
        print(("  OK   " if c else "  FAIL ") + msg)
        ok = ok and c
    chk(".globl main" in lines[0], "'.globl main' в первой строке")
    chk("main:" in src, "метка 'main:'")
    def has_ecall(line):
        if "#" in line:
            line = line[:line.find("#")]
        return "ecall" in [c.strip() for c in line.split(";")]
    chk(any(has_ecall(x) for x in lines), "есть инструкция 'ecall'")
    return ok


def run_prog(text, prog="/tmp/prog.x", jail=True):
    if jail:
        cmd = f"chroot /tmp/jail /qemu-riscv64 prog.x"
    else:
        cmd = f"qemu-riscv64 {prog}"
    try:
        p = subprocess.run(cmd, shell=True, input=text.encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    # ровно как в BaseTaskClass._run_solution_internal
    out = p.stderr.decode().strip() + p.stdout.decode().strip()
    if p.returncode != 0:
        return None, f"rc={p.returncode} out={out!r}"
    return out, None


def prepare_jail(prog="/tmp/prog.x"):
    subprocess.run("cp -f /tmp/prog.x /tmp/jail/prog.x", shell=True)


def _case_before_replace(ops):
    """Есть ли CaseStringOperation СТРОГО раньше ReplaceSubstringStringOperation:
    тогда перевод регистра может СОЗДАТЬ новое совпадение для последующей замены."""
    ri = [i for i, o in enumerate(ops) if type(o).__name__ == "ReplaceSubstringStringOperation"]
    ci = [i for i, o in enumerate(ops) if type(o).__name__ == "CaseStringOperation"]
    return any(c < r for c in ci for r in ri)


def struct_alpha(ops, cap=4):
    """Структурный алфавит: только символы, определяющие совпадения и границы."""
    a = []

    def add(c):
        if c and len(c) == 1 and ord(c) < 128 and c not in a:
            a.append(c)

    for o in ops:
        if type(o).__name__ == "ReplaceSubstringStringOperation":
            for c in o.old:
                add(c)
            for c in o.new:
                add(c)
            # если регистр применяется РАНЬШЕ замены, строчный вариант тоже триггер
            if _case_before_replace(ops):
                add(o.old[0].lower())
    for o in ops:
        if type(o).__name__ == "UnderscoreStringOperation":
            add("_")
            add(" ")
    for c in " _":
        add(c)
    return "".join(a[:cap])


def mixed_alpha(ops, cap=7):
    """Смешанный алфавит: по одному представителю каждой категории воздействия."""
    a = []

    def add(c):
        if c and len(c) == 1 and ord(c) < 128 and c not in a:
            a.append(c)

    for o in ops:
        if type(o).__name__ == "ReplaceSubstringStringOperation":
            for c in o.old:
                add(c)
            for c in o.new:
                add(c)
    for o in ops:
        if type(o).__name__ == "UnderscoreStringOperation":
            add("_")
            add(" ")
    for o in ops:
        name = type(o).__name__
        if name == "DigitModuloStringOperation":
            add(str(o.divisor))          # цифра, которая МЕНЯЕТСЯ
            add("9")                     # максимальная цифра
        elif name == "CaseStringOperation":
            letters = VOWELS if o.is_vowel else CONSONANTS
            others = CONSONANTS if o.is_vowel else VOWELS
            add(letters[0].lower())      # буква, которая МЕНЯЕТСЯ
            add(others[0].lower())       # буква, которая НЕ меняется
    for c in " _0aA":
        add(c)
    return "".join(a[:cap])


def brute_plan(ops, budget_a=6000, budget_b=3000):
    """Два прохода: структурный (глубокий, ловит наложения) и смешанный (шире)."""
    maxlen_old = max([len(o.old) for o in ops
                      if type(o).__name__ == "ReplaceSubstringStringOperation"] + [2])
    sa, da = struct_alpha(ops), maxlen_old + 2
    while sum(len(sa) ** k for k in range(da + 1)) > budget_a:
        if da > maxlen_old:
            da -= 1
        elif len(sa) > 3:
            sa = sa[:-1]
        else:
            break
    ma = mixed_alpha(ops)
    db = 3
    while sum(len(ma) ** k for k in range(db + 2)) <= budget_b and db < 6:
        db += 1
    return [(sa, da, sum(len(sa) ** k for k in range(da + 1))),
            (ma, db, sum(len(ma) ** k for k in range(db + 1)))]


def gen_strings(alpha, depth):
    out, cur = [""], [""]
    for _ in range(depth):
        cur = [p + c for p in cur for c in alpha]
        out += cur
    return out


def replace_sweep(ops, maxlen=10):
    """Целевой перебор для жадной замены: все слова из {old[0], new[0]} длин 1..maxlen,
    плюс шаблоны old^i + X + old^j, которые ловят наложения и неполные хвосты."""
    reps = [o for o in ops if type(o).__name__ == "ReplaceSubstringStringOperation"]
    if not reps:
        return []
    out = []
    for o in reps:
        al = sorted({o.old[0], o.new[0]})
        cur = [""]
        for k in range(1, maxlen + 1):
            cur = [p + c for p in cur for c in al]
            out += cur
        # наложения с другими триггерными символами
        others = [" ", "_", "0", "1", "9", o.old[-1], o.new[-1]]
        for i in range(0, 5):
            for j in range(0, 5):
                for x in others:
                    out.append(o.old * i + x + o.old * j)
                    out.append(o.old * i + x + o.new * j)
    # дедупликация с сохранением порядка
    seen, res = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res


def underscore_sweep(ops, maxlen=260):
    """Целевой перебор для UnderscoreStringOperation: счётчик '_' должен пересекать
    порог и делитель, а вставленные цифры не должны влиять на сам счётчик."""
    us = [o for o in ops if type(o).__name__ == "UnderscoreStringOperation"]
    if not us:
        return []
    out = []
    for o in us:
        t, dv = o.threshold, o.divisor
        ks = sorted({0, 1, t - 1, t, t + 1, dv - 1, dv, dv + 1, t + dv,
                     2 * dv, 2 * dv + t, maxlen // 3, maxlen // 2, maxlen})
        for k in ks:
            if k < 0:
                continue
            for m in (1, 2, 3):
                out.append(("_" * k + " ") * m)
                out.append((" " + "_" * k) * m)
                out.append("_" * k + " " + "9" * m)
        out.append(" " * 8)
        out.append("_" * 40 + " " * 40)
    seen, res = set(), []
    for s in out:
        if s and s not in seen:
            seen.add(s)
            res.append(s)
    return res


def selftest_two_digit():
    """Самотест ветки, которая вставляет ДВУЗНАЧНОЕ число символов '_'.

    В этом дне такая ветка недостижима: порог/делитель сегодняшней операции дают
    значение 0..9, то есть всегда одну цифру. Но UnderscoreStringOperation выбирает
    divisor = randint(threshold, 15), поэтому в другой день cnt % divisor может дать
    10..14. Код остаётся общим, и его надо проверять синтетически, иначе баг уйдёт
    в завтрашнее условие. Дополнительно проверяем чередование буферов, когда длина
    РАСТЁТ на 2 символа одновременно с работой жадной замены.
    """
    def mk(kind, **kw):
        o = {"u": so.UnderscoreStringOperation,
             "r": so.ReplaceSubstringStringOperation,
             "d": so.DigitModuloStringOperation,
             "c": so.CaseStringOperation}[kind]()
        for k, v in kw.items():
            setattr(o, k, v)
        return o

    variants = []
    for th, dv in ((5, 15), (9, 15), (5, 11), (8, 12)):
        variants.append(([mk("u", threshold=th, divisor=dv)],
                         f"underscore threshold={th} divisor={dv}"))
    r2 = mk("r", old="AB", new="XYZ")
    u2 = mk("u", threshold=5, divisor=15)
    variants.append(([r2, u2], "replace AB->XYZ, затем underscore 5/15"))
    variants.append(([u2, r2], "underscore 5/15, затем replace AB->XYZ"))
    variants.append(([mk("d", divisor=2), u2, r2],
                     "digits mod 2, underscore 5/15, replace AB->XYZ"))

    fails = 0
    for ops_v, tag in variants:
        src, _, _ = emit_ops(ops_v)
        open("/tmp/selftest.s", "w", encoding="utf-8", newline="\n").write(src)
        if not build("/tmp/selftest.s", out="/tmp/selftest.x"):
            print(f"  FAIL сборка: {tag}")
            fails += 1
            continue
        strings = []
        for cnt in range(0, 41):
            strings += ["_" * cnt, "_" * cnt + " x", "_" * cnt + " ",
                        ("_" * cnt + " ") * 2, " " + "_" * cnt + " 9" * cnt,
                        "_" * cnt + " ABAB " + "_" * cnt]
        strings += [" ", "  ", "AB" * 6, "XYZ" * 4, "A" + "B" * 3 + " AB"]
        p = f = 0
        twodig = 0
        for s in strings:
            exp = so.apply_operations(s, ops_v)
            got, err = run_prog(s, prog="/tmp/selftest.x", jail=False)
            g = (got or "").strip()
            if err or g != exp.strip():
                f += 1
                if f <= 2:
                    print(f"  FAIL {tag} len={len(s)} in ={s[:50]!r}\n"
                          f"       got ={(got or str(err))[:50]!r}\n"
                          f"       exp ={exp[:50]!r}")
            else:
                p += 1
            if any(x in exp for x in ("10", "11", "12", "13", "14")):
                twodig += 1
        print(f"  {tag}: строк={p + f} pass={p} fail={f} "
              f"(двузначный результат встречался в {twodig} случаях)")
        fails += f
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("-N", "--num-operations", type=int, default=3)
    ap.add_argument("-m", "--min-test-length", type=int, default=100)
    ap.add_argument("-M", "--max-test-length", type=int, default=125)
    ap.add_argument("-n", "--tests", type=int, default=200)
    ap.add_argument("--budget", type=int, default=6000,
                    help="макс. число строк полного перебора")
    ap.add_argument("--out", default="/host/solution.s")
    args = ap.parse_args()

    src, ops, final_buf = emit(args.seed, args.num_operations)
    open(args.out, "w", encoding="utf-8", newline="\n").write(src)
    open("/tmp/solution.s", "w", encoding="utf-8", newline="\n").write(src)
    print("=== операции (из кода проверяющей системы) ===")
    for i, o in enumerate(ops, 1):
        print(f"  {i}. {type(o).__name__} {vars(o)}")
        print(f"     {o.get_text()}")
    print(f"\n=== solution.s -> {args.out} (итоговый буфер: {final_buf}) ===")
    print(src)

    if not build("/tmp/solution.s") or not static_checks(src):
        return 11
    # официальный запуск идёт через chroot-jail, куда check кладёт prog.x
    r = subprocess.run("cp -f /tmp/prog.x /tmp/jail/prog.x && ls -l /tmp/jail/prog.x",
                       shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(r.stdout.decode().strip())

    # --- официальные тесты: тот же Lab4String, что использует check ---
    task = Lab4String(min_test_length=args.min_test_length,
                      max_test_length=args.max_test_length,
                      num_operations=args.num_operations,
                      seed=args.seed, tests_num=args.tests,
                      fail_on_first_test=False, jail_exec="chroot",
                      jail_path="/tmp/jail")
    task.load_student_solution("/host/solution.s")
    task.generate_task()
    task._generate_tests()
    print(f"\n=== официальные тесты ({len(task.tests)} шт, генерируются тем же кодом) ===")
    npass = nfail = 0
    for t in task.tests:
        res = task._run_solution_internal(t)
        if res is None:
            npass += 1
        else:
            nfail += 1
            if nfail <= 2:
                print(task.make_failed_test_msg(t.showed_input, res[0], res[1]))
    print(f"  официальные: pass={npass} fail={nfail}")

    # --- дополнительные случайные тесты (другие потоки random) ---
    print("\n=== дополнительные случайные тесты ===")
    xpass = xfail = 0
    for k in range(args.tests):
        random.seed(1000 + k)
        s = so.generate_input_string(ops, args.min_test_length, args.max_test_length)
        exp = so.apply_operations(s, ops)
        got, err = run_prog(s)
        g = (got or "").strip()
        if err or g != exp.strip():
            xfail += 1
            if xfail <= 2:
                print(f"  FAIL in ={s!r}\n       got ={got if err is None else err!r}"
                      f"\n       exp ={exp!r}")
        else:
            xpass += 1
    print(f"  дополнительные: pass={xpass} fail={xfail}")

    # --- пограничные случаи, производные от реальных операций дня ---
    print("\n=== пограничные случаи ===")
    edges = ["", " ", "  ", "_", "__", "0123456789", "aieouyAIEOUY", "bcdfgBCDFG",
             "a b c", "x" * 40]
    for o in ops:
        name = type(o).__name__
        if name == "DigitModuloStringOperation":
            d = o.divisor
            edges += ["".join(map(str, range(10))), f"{d-1} {d} {d+1} 9", "9" * 5,
                      "".join(str((k % d)) for k in range(10))]
        elif name == "UnderscoreStringOperation":
            t, dv = o.threshold, o.divisor
            edges += [f"{'_' * t} x", f"{'_' * (t + 1)} x", f"{'_' * (dv + t)} x",
                      f"{'_' * (dv - 1)} x", f"{'_' * (dv * 3 + 1)} x",
                      f"{'_' * 12} " + "_" * 5 + " x", f"_{t} " * 3,
                      "_" * 60 + " " + "7" * 60, " " * 5, "_" * 200 + " x"]
        elif name == "CaseStringOperation":
            letters = VOWELS if o.is_vowel else CONSONANTS
            others = (CONSONANTS if o.is_vowel else VOWELS)
            edges += ["".join(letters).lower(), "".join(letters),
                      "".join(others).lower(), "".join(others),
                      f"{letters[0]} {letters[0]} {letters[0]}",
                      f"{letters[0].lower()}{letters[0]}{letters[0].lower()}"]
        elif name == "ReplaceSubstringStringOperation":
            ol, nw = o.old, o.new
            edges += [ol, ol + ol, ol + ol[0], ol[0] * len(ol) + ol, ol[0] * (len(ol) - 1),
                      nw, nw + ol, ol * 3, f"{ol}x{ol}", f" {ol} {ol} ", ol + " " + nw,
                      ol[0] * 9, (ol + " ") * 6, ol[0] * (len(ol) * 3), nw[0] * 8,
                      ol + nw + ol, (ol[0] + nw[0]) * 8]
    # длинные строки в диапазоне официальных длин и за его пределами
    L1, L2 = args.min_test_length, args.max_test_length
    for o in ops:
        if type(o).__name__ == "UnderscoreStringOperation":
            edges += ["_ " * (L1 // 2), "_" * L1 + " " + "9" * L1,
                      " ".join(["a"] * (L1 // 4)), "_" * (L2 + 50) + " x"]
        if type(o).__name__ == "ReplaceSubstringStringOperation":
            edges += [o.old * (L1 // len(o.old)), (o.old[0] + " ") * (L1 // 2),
                      (o.old + o.new) * (L1 // (2 * len(o.old)))]
    edges += ["E" * 1000, " " * 500, "_" * 500 + " " + "1" * 500]
    epass = efail = 0
    for s in edges:
        exp = so.apply_operations(s, ops)
        got, err = run_prog(s)
        g = (got or "").strip()
        if err or g != exp.strip():
            efail += 1
            if efail <= 3:
                print(f"  FAIL len={len(s)} in ={s[:80]!r}...\n"
                      f"       got ={(got or '')[:80]!r}{'...' if err is None else err}\n"
                      f"       exp ={exp[:80]!r}...")
        else:
            epass += 1
    print(f"  пограничные: pass={epass} fail={efail} ({len(edges)} шт, "
          f"макс. длина {max(len(s) for s in edges)})")

    # --- адаптивный полный перебор + целевые свипы ---
    def check_many(tag, strings, jail=True):
        seen, uniq = set(), []
        for s in strings:
            if s not in seen:
                seen.add(s)
                uniq.append(s)
        p = f = 0
        for s in uniq:
            exp = so.apply_operations(s, ops).strip()
            got, err = run_prog(s, jail=jail)
            g = (got or "").strip()
            if err or g != exp:
                f += 1
                if f <= 3:
                    print(f"  FAIL len={len(s)} in ={s[:70]!r}\n"
                          f"       got ={(got or str(err))[:70]!r}\n"
                          f"       exp ={exp[:70]!r}")
            else:
                p += 1
        print(f"  {tag}: строк={len(uniq)} pass={p} fail={f}")
        return p, f

    import time as _t
    t0 = _t.time()
    for _ in range(5):
        run_prog("EEEE _ 9", jail=True)
    t1 = _t.time()
    for _ in range(5):
        run_prog("EEEE _ 9", jail=False)
    t2 = _t.time()
    print(f"\n=== стоимость одного запуска: jail={(t1-t0)/5*1000:.0f} мс, "
          f"напрямую={(t2-t1)/5*1000:.0f} мс ===")

    ff1 = 0
    for alpha, depth, n_est in brute_plan(ops, budget_a=args.budget, budget_b=args.budget // 2):
        print(f"\n=== перебор: алфавит {alpha!r} ({len(alpha)} симв.), "
              f"длины 0..{depth} = {n_est} строк ===")
        _, f = check_many("перебор", gen_strings(alpha, depth), jail=False)
        ff1 += f

    rs = replace_sweep(ops)
    print(f"\n=== целевой свип жадной замены (~{len(rs)} строк) ===")
    _, ff2 = check_many("замена", rs, jail=False)

    us = underscore_sweep(ops, maxlen=args.max_test_length + 40)
    print(f"\n=== целевой свип счётчика '_' (~{len(us)} строк) ===")
    _, ff3 = check_many("подчёркивания", us, jail=False)

    print("\n=== синтетический самотест двузначной ветки (её не достигает условие дня) ===")
    ff4 = selftest_two_digit()

    ffail = ff1 + ff2 + ff3 + ff4
    total_fail = nfail + xfail + efail + ffail
    print(f"\nИТОГ: fail={total_fail}")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

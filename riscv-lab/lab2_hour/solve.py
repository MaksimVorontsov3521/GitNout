#!/usr/bin/env python3
"""lab2_debug: определение ответа для seed'а (почасовое условие).

Задача: найти значение a0 НЕПОСРЕДСТВЕННО перед обнуляющей инструкцией
(одной из ZEROING_COMMANDS, которые передают 0 в a0 косвенно, через x0 или
через самого себя).

Ключ к детерминизму (см. random_asm_generator/utils.py):
  generate_random_source_simple(...) вызывает seed(random_seed) в начале и строит
      START + init-последовательность + generate_plain_source(starting_section_length)
  а дальше ветвится:
      MODE_GENERATE -> + generate_zeroing_command() + generate_plain_source(ending)
      MODE_VALIDATE -> + call print_result
  Общая префиксная часть в обоих режимах потребляет ОДИНАКОВОЕ число вызовов
  random, поэтому стартовая секция идентична. Значит print_result печатает
  ровно то значение a0, которое в отлаживаемом бинарнике стоит ДО обнуления.

Отсюда два независимых способа получить ответ, которые мы и сверяем:
  1. АВТОРИТЕТНЫЙ: собрать и запустить MODE_VALIDATE-программу ровно так, как
     это делает Lab2Debug.run_tests (gcc -static + готовый
     /app/Lab2Debug_print_result.o, прогон в том же chroot-jail) -> её вывод
     и есть correct_answer, с которым сравнивается --answer.
  2. НЕЗАВИСИМЫЙ: разобрать MODE_GENERATE-источник (тот самый, из которого
     собирается отлаживаемый prog.x) интерпретатором на Python с 64-битной
     семантикой двоичного дополнения и взять a0 перед обнуляющей строкой.

Дополнительно проверяем по objdump реального prog.x, что обнуляющая инструкция
в бинарнике одна и находится там, где предсказывает разбор источника.
"""
import re
import subprocess
import sys

from riscv_course.random_asm_generator.utils import (
    MODE_GENERATE, MODE_VALIDATE, ZEROING_COMMANDS,
    generate_random_source_simple,
)

CC = "riscv64-unknown-linux-gnu-gcc"
OBJDUMP = "riscv64-unknown-linux-gnu-objdump"
START_LEN = 10          # DEFAULT_START_SECTION_LEN
END_LEN = 4             # DEFAULT_END_SECTION_LEN
MASK = (1 << 64) - 1


def s64(x):
    x &= MASK
    return x - (1 << 64) if x >> 63 else x


def u64(x):
    return x & MASK


def i32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x >> 31 else x


# ------------------------------------------------- интерпретатор источника ----
def simulate(source):
    """Возвращает (значение a0 перед намеренным обнулением, индекс, трассу, регистры).

    Останавливается на первом косвенном обнулении a0, которое НЕ является
    подготовкой выхода (запись 0 в a0 непосредственно перед 'addi a7, x0, 93').
    """
    reg = {"a0": 0, "a1": 0, "a2": 0, "a3": 0}
    trace = []
    zero_idx = None
    started = False
    lines = source.splitlines()
    norm_all = [re.sub(r"\s+", " ", l.split("#")[0].strip()) for l in lines]

    for idx, raw in enumerate(lines):
        line = raw.split("#")[0].strip()
        if not line:
            continue
        if line.startswith(".globl") or line.startswith(".text"):
            continue
        if line.endswith(":"):
            if line == "_start:":
                started = True
            continue
        if not started:
            continue
        if "ecall" in line:
            break
        if "call" in line:
            continue

        norm = re.sub(r"\s+", " ", line)
        if norm in ZEROING_COMMANDS:
            nxt = next((t for t in norm_all[idx + 1:] if t), "")
            if nxt.startswith("addi a7"):
                # служебное обнуление кода возврата -- не наша точка остановки
                break
            zero_idx = idx
            break

        m = re.match(r"(\w+)\s+(a[0-9]|x0)\s*,\s*(a[0-9]|x0)\s*,\s*(.+)$", norm)
        if not m:
            raise ValueError(f"не разобрал строку: {line!r}")
        op, rd, rs1, rs2 = m.group(1), m.group(2), m.group(3), m.group(4).strip()

        def val(r):
            return 0 if r == "x0" else reg[r]

        if re.fullmatch(r"-?\d+", rs2):          # немедленный операнд
            imm = int(rs2)
            if op == "addi":
                res = s64(val(rs1) + imm)
            elif op == "ori":
                res = s64(u64(val(rs1)) | u64(imm))
            elif op == "xori":
                res = s64(u64(val(rs1)) ^ u64(imm))
            elif op == "andi":
                res = s64(u64(val(rs1)) & u64(imm))
            else:
                raise ValueError(f"неизвестная операция с немедленным операндом: {op}")
        else:                                     # регистровый операнд
            if op == "add":
                res = s64(val(rs1) + val(rs2))
            elif op == "sub":
                res = s64(val(rs1) - val(rs2))
            elif op == "or":
                res = s64(u64(val(rs1)) | u64(val(rs2)))
            else:
                raise ValueError(f"неизвестная регистровая операция: {op}")

        trace.append((norm, dict(reg)))
        if rd != "x0":
            reg[rd] = res

    if zero_idx is None:
        raise ValueError("обнуляющая инструкция не найдена в источнике")
    return reg["a0"], zero_idx, trace, reg


def zeroing_occurrences(source):
    """Все кадры, косвенно обнуляющие a0, с пометкой служебных.

    ВАЖНО: в источнике ИХ МОЖЕТ БЫТЬ БОЛЬШЕ ОДНОГО. Блок выхода (константа END)
    содержит 'addi a0, x0, 0' перед 'addi a7, x0, 93' / 'ecall' -- это подготовка
    кода возврата 0, а не намеренное обнуление результата. Косвенный признак
    (следующий кадр -- запись в a7) отличает их друг от друга, иначе отладка
    остановится не там и ответ будет взят от служебного обнуления.
    """
    lines = source.splitlines()
    norm = [re.sub(r"\s+", " ", l.split("#")[0].strip()) for l in lines]
    out = []
    for idx, text in enumerate(norm):
        if text in ZEROING_COMMANDS:
            nxt = next((t for t in norm[idx + 1:] if t), "")
            out.append((idx, text, nxt.startswith("addi a7"), nxt))
    return out


# ------------------------------------------------- авторитетный способ ----
def run_validate_program(seed, jail="/tmp/jail"):
    """Ровно то, что делает Lab2Debug.run_tests, но возвращает сам вывод."""
    src = generate_random_source_simple(START_LEN, END_LEN, MODE_VALIDATE, seed)
    src = src.replace("_start", "main")
    open("/tmp/vmain.s", "w").write(src)
    sh(f"cp -f /app/Lab2Debug_print_result.o {jail}/print_result.o")
    for cmd in (f"{CC} -c -static /tmp/vmain.s -o {jail}/vmain.o",
                f"{CC} {jail}/vmain.o {jail}/print_result.o -static -o {jail}/vprog.x"):
        rc, out = sh(cmd)
        if rc:
            print(f"!! {cmd}\n{out}")
            return None, src
    rc, out = sh(f"chroot {jail} /qemu-riscv64 vprog.x < /dev/null")
    # print_result пишет в stderr; _run_solution_internal берёт stderr+stdout
    return out.strip(), src


def run_generate_binary(seed, jail="/tmp/jail"):
    """Собирает РЕАЛЬНЫЙ отлаживаемый prog.x из MODE_GENERATE-источника."""
    src = generate_random_source_simple(START_LEN, END_LEN, MODE_GENERATE, seed)
    open("/tmp/gmain.s", "w").write(src)
    rc, out = sh(f"{CC} -nostdlib -static -g /tmp/gmain.s -o {jail}/gprog.x")
    if rc:
        print("!! сборка prog.x:\n" + out)
        return None, src
    return src, src


ZERO_MNEMOS = {"addi", "add", "sub", "ori", "or", "xori", "xor", "andi", "and",
               "li", "mv"}


def guarantees_zero(text):
    """Семантически: гарантирует ли кадр objdump зануление a0.

    objdump рендерит машины псевдо-инструкциями иначе, чем в источнике
    (addi a0,x0,0 -> 'li a0,0'; ori a0,x0,0 -> 'or a0,zero,0'; addi r,x0,a ->
    'neg'), поэтому строковое сравнение с ZEROING_COMMANDS бесполезно. Выводим
    ноль из самих операций:
      * rs1 == zero и второй операнд == 0        (любая из add/sub/and/or/xor)
      * and/andi со вторым операндом 0           (покрывает andi a0,a0,0)
      * xor/sub двух ОДИНАКОВЫХ регистров        (a0^a0, a0-a0)
      * li a0,0 / mv a0,zero
    Отрицательный пример, который строковый подход пропустил бы: 'neg a0,a0'
    даёт -a0, а не 0.
    """
    parts = re.sub(r"\s+", " ", text).strip().split(" ")
    if len(parts) < 2:
        return False
    op = parts[0]
    args = [a.strip() for a in parts[1].split(",") if a.strip()]
    if op not in ZERO_MNEMOS or not args or args[0] != "a0":
        return False

    def is_zero_reg(a):
        return a in ("x0", "zero")

    def imm_of(a):
        return int(a) if re.fullmatch(r"-?\d+", a) else None

    if op == "li":
        return len(args) == 2 and imm_of(args[1]) == 0
    if op == "mv":
        return len(args) == 2 and is_zero_reg(args[1])
    if len(args) != 3:
        return False
    rs1, rs2 = args[1], args[2]
    imm = imm_of(rs2)
    if is_zero_reg(rs1) and imm == 0:
        return True                      # 0 op 0 == 0 для всех пяти мнемоник
    if op in ("and", "andi") and imm == 0:
        return True                      # x & 0 == 0
    if imm is None and rs1 == rs2 and op in ("xor", "sub"):
        return True                      # x ^ x == 0, x - x == 0
    return False



def disasm_zero(jail="/tmp/jail", binary="gprog.x"):
    """Кадры РЕАЛЬНОГО prog.x, гарантированно дающие 0 в a0, со разметкой служебных.

    Служебный кадр подготовки кода возврата отличается следующим обращением к a7
    ('li a7,93' перед 'ecall'), поэтому намеренное обнуление результата остаётся
    ровно одно.
    """
    rc, out = sh(f"{OBJDUMP} -d --no-show-raw-insn {jail}/{binary}")
    if rc:
        print("!! objdump:\n" + out)
        return []
    lines = out.splitlines()
    insns = []
    for l in lines:
        m = re.match(r"^\s*([0-9a-f]+):\s+(.*)$", l)
        if m:
            # objdump разделяет мнемонику и операнды табами: сводим всё в одну
            # пробельную строку, иначе split('\t')[-1] теряет мнемонику
            insns.append((m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()))
    hits = []
    for i, (addr, text) in enumerate(insns):
        if guarantees_zero(text):
            nxt = insns[i + 1][1] if i + 1 < len(insns) else ""
            hits.append((addr, text, "a7" in nxt, nxt))
    return hits


def sh(cmd):
    r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode()


def main():
    seed = int(sys.argv[1])
    print(f"=== seed = {seed} (start_len={START_LEN}, end_len={END_LEN}) ===")

    # самотест семантического распознавателя обнуления
    pos = ["li a0,0", "or a0,zero,0", "addi a0,zero,0", "and a0,a0,0",
           "andi a0,a0,0", "xor a0,a0,a0", "sub a0,a0,a0", "mv a0,zero",
           "xor a0,x0,0"]
    neg = ["neg a0,a0", "li a0,207", "or a0,a1,0", "add a0,zero,a1",
           "xor a0,a1,a2", "sub a0,a1,a2", "and a0,a1,a2", "mv a0,a1",
           "li a7,93", "ecall"]
    bad = [p for p in pos if not guarantees_zero(p)] + [n for n in neg if guarantees_zero(n)]
    print(f"=== самотест guarantees_zero: {len(pos)} положительных, "
          f"{len(neg)} отрицательных, провалов: {len(bad)} {bad} ===")
    if bad:
        return 17


    gen_src = generate_random_source_simple(START_LEN, END_LEN, MODE_GENERATE, seed)
    print("\n=== отлаживаемый источник (MODE_GENERATE) ===")
    print(gen_src)

    zeros = zeroing_occurrences(gen_src)
    print(f"\n=== кадры, косвенно обнуляющие a0 (индекс, инструкция, "
          f"служебный?, следующий кадр) ===")
    for z in zeros:
        print(f"  {z}")
    real = [z for z in zeros if not z[2]]
    if len(real) != 1:
        print(f"  ОЖИДАЛОСЬ РОВНО ОДИН НАМЕРЕННОЕ ОБНУЛЕНИЕ, получено {len(real)}")
        return 12
    print(f"  намеренное обнуление: строка {real[0][0]} -> {real[0][1]} "
          f"(остальные {len(zeros) - 1} -- подготовка кода возврата)")

    a0_sim, zidx, trace, final = simulate(gen_src)
    print(f"\n=== трасса выполнения до обнуления ({len(trace)} кадров) ===")
    for norm, state in trace:
        print(f"  {norm:<24} | до: a0={state['a0']:>6} a1={state['a1']:>6} "
              f"a2={state['a2']:>6} a3={state['a3']:>6}")
    print(f"  >>> намеренный обнуляющий кадр (строка {zidx}): {real[0][1]}")
    print(f"  >>> a0 ДО обнуления = {a0_sim}   (в конце программы: a0={final['a0']})")
    if zidx != real[0][0]:
        print("  РАСХОЖДЕНИЕ ИНДЕКСА ОСТАНОВКИ")
        return 15

    ans_val, val_src = run_validate_program(seed)
    print("\n=== авторитетный способ: вывод MODE_VALIDATE-программы ===")
    print(f"  print_result дал: {ans_val!r}")

    gen_built, _ = run_generate_binary(seed)
    hits = disasm_zero()
    real_hits = [h for h in hits if not h[2]]
    print(f"\n=== objdump реального prog.x: кадры, дающие 0 в a0 ===")
    for addr, text, is_exit, nxt in hits:
        print(f"  {addr}: {text:<28} {'СЛУЖЕБНЫЙ (следом a7)' if is_exit else 'намеренный'}"
              f"  след: {nxt}")
    print(f"  намеренных: {len(real_hits)}, служебных: {len(hits) - len(real_hits)}")
    if len(real_hits) != 1:
        print(f"  РАСХОЖДЕНИЕ с разбором источника ({len(real_hits)} намеренных vs 1)")
        return 16
    print(f"  objdump подтверждает: ровно одно намеренное обнуление "
          f"(адрес {real_hits[0][0]}), служебных кадров: {len(hits) - len(real_hits)}")

    ok = (ans_val is not None and str(a0_sim) == ans_val.strip())
    print(f"\n=== сверка двух независимых источников ответа: "
          f"симуляция={a0_sim} программа={ans_val} -> {'СОВПАДАЮТ' if ok else 'РАСХОЖДЕНИЕ'} ===")
    if not ok:
        return 13

    # совпадает ли ответ с int32-записью (print_result принимает int)
    if i32(a0_sim) != a0_sim:
        print(f"  ВНИМАНИЕ: print_result(int) обрезает до int32: {i32(a0_sim)}")
        return 14

    print(f"\nОТВЕТ: {a0_sim}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

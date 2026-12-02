#!/usr/bin/env python3
"""Независимая сверка для lab2_debug: эмулирует prog.x прямо по листингу objdump.

Генератор задания использует только регистры a0..a3 (плюс x0) и операции
addi/ori/xori/andi/add/sub/or, поэтому достаточно маленького 64-битного
эмулятора — он детерминирован и не зависит от gdb/qemu.

Целевая (внедрённая) инструкция обнуления ищется структурно:
  назначение == a0 И инструкция даёт 0 при ЛЮБОМ состоянии регистров
  (соответствует ZEROING_COMMANDS: addi a0,x0,0 / xori a0,x0,0 / andi a0,a0,0 / ori a0,x0,0),
  НО исключается та же инструкция из блока END — она готовит exit(0) и
  всегда следует непосредственно перед a7=93.

Учтены псевдо-операции objdump: addi a0,x0,0 -> `li a0,0`,
sub r,x0,r -> `neg`, addi r,x0,r -> `mv`.
"""
import re
import subprocess
import sys

MASK = (1 << 64) - 1
ZERO_REGS = {"x0", "zero"}
ALU = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b,
       "and": lambda a, b: a & b, "or": lambda a, b: a | b,
       "xor": lambda a, b: a ^ b}


def s64(v):
    v &= MASK
    return v - (1 << 64) if v >= (1 << 63) else v


def is_zero_tok(t):
    return t in ZERO_REGS or (re.fullmatch(r"-?\d+", t) and int(t, 0) == 0)


def parse(text):
    """-> список (addr, mnemonic, [operands]) из листинга objdump -d."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s+([0-9a-f]+):\s+(.*)$", line)
        if not m:
            continue
        rest = re.sub(r"<[^>]*>", "", m.group(2).split("#")[0]).strip()
        parts = rest.split(None, 1)
        if not parts:
            continue
        ops = [o.strip() for o in parts[1].split(",")] if len(parts) > 1 else []
        out.append((int(m.group(1), 16), parts[0], ops))
    return out


def val(tok, regs):
    if re.fullmatch(r"-?\d+", tok):
        return int(tok, 0) & MASK
    if tok in ZERO_REGS:
        return 0
    return regs.get(tok, 0)


def step(mnem, ops, regs):
    """Применить инструкцию; вернуть False, если операция моделированию не подлежит."""
    base = mnem[:-1] if mnem.endswith("i") and mnem != "li" else mnem
    if mnem == "li":
        regs[ops[0]] = int(ops[1], 0) & MASK
    elif mnem == "mv":
        regs[ops[0]] = val(ops[1], regs)
    elif mnem == "neg":
        regs[ops[0]] = (-val(ops[1], regs)) & MASK
    elif base in ALU and len(ops) >= 3:
        regs[ops[0]] = ALU[base](val(ops[1], regs), val(ops[2], regs)) & MASK
    else:
        return False
    return True


def guaranteed_zero(mnem, ops):
    """Истина, если инструкция пишет 0 в a0 независимо от содержимого регистров."""
    if not ops or ops[0] != "a0":
        return False
    if mnem == "li":                       # addi a0, x0, 0
        return len(ops) >= 2 and is_zero_tok(ops[1])
    if len(ops) < 3:
        return False
    z = [is_zero_tok(t) for t in ops[1:]]
    base = mnem[:-1] if mnem.endswith("i") else mnem
    if base in ("add", "or", "xor"):
        return all(z)                      # 0 op 0 == 0
    if base == "and":
        return any(z)                      # x & 0 == 0
    return False


def main():
    listing_path = sys.argv[1]
    prog = sys.argv[2] if len(sys.argv) > 2 else None
    if prog:
        txt = subprocess.run(
            ["riscv64-unknown-linux-gnu-objdump", "-d", "--no-show-raw-insn", prog],
            capture_output=True, text=True, check=True).stdout
        open(listing_path, "w").write(txt)
    ins = parse(open(listing_path, encoding="utf-8", errors="replace").read())

    targets = []
    for i, (addr, mnem, ops) in enumerate(ins):
        if not guaranteed_zero(mnem, ops):
            continue
        nxt = ins[i + 1] if i + 1 < len(ins) else None
        exit_prep = bool(nxt and nxt[2] and nxt[2][0] == "a7")
        targets.append((addr, mnem, ops, exit_prep))

    print("=== инструкции формы «обнуление a0» ===")
    for addr, mnem, ops, ep in targets:
        print(f"  0x{addr:x}: {mnem} {','.join(ops):<16} -> "
              + ("подготовка exit(0) — НЕ целевая" if ep else "*** ЦЕЛЕВАЯ ***"))

    real = [t for t in targets if not t[3]]
    if len(real) != 1:
        print(f"!! ожидалась ровно 1 внедрённая, найдено {len(real)}")
        return 2
    zaddr = real[0][0]
    preps = [t for t in targets if t[3]]
    exit_addr = preps[0][0] if preps else None
    print(f"EMU_TARGET=0x{zaddr:x}")
    if exit_addr is not None:
        print(f"EMU_EXIT_ADDR=0x{exit_addr:x}")

    regs, answer, a0_at_exit = {}, None, None
    print("\n=== трассировка ===")
    for addr, mnem, ops in ins:
        if mnem == "ecall":
            print(f"  --- 0x{addr:x}: ecall (exit)")
            break
        before = s64(regs.get("a0", 0))
        role = ""
        if addr == zaddr:
            answer = before
            role = f"  <-- ВНЕДРЁННОЕ ОБНУЛЕНИЕ; a0 ДО = {before} (0x{before & MASK:016x})"
        elif exit_addr is not None and addr == exit_addr:
            a0_at_exit = before
            role = f"  <-- подготовка exit(0); a0 ДО = {before} (контроль, отличается)"
        if not step(mnem, ops, regs):
            print(f"  !! немоделируемая инструкция: 0x{addr:x}: {mnem} {','.join(ops)}")
            return 3
        after = s64(regs.get("a0", 0))
        mark = ">>>" if addr == zaddr else (" cf." if role else "   ")
        print(f" {mark} 0x{addr:x}: {mnem:<4} {','.join(ops):<16} a0 {before:>7} -> {after:>7}{role}")
        if addr == zaddr and after != 0:
            print("  !! целевая инструкция не обнулила a0")
            return 4

    print(f"\nEMU_ANSWER={answer}")
    print(f"EMU_A0_AT_EXIT_PREP={a0_at_exit}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

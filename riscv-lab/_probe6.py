import re
import subprocess


def sh(c):
    r = subprocess.run(c, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode()


# ---- 1) что генерирует GCC для packed-полей той же структуры ----
rc, out = sh("riscv64-unknown-linux-gnu-objdump -d --no-show-raw-insn "
             "/app/Lab6Interrupt_main.o")
ops = {}
for line in out.splitlines():
    m = re.match(r"^\s*[0-9a-f]+:\s+(\S+)", line)
    if m:
        ops[m.group(1)] = ops.get(m.group(1), 0) + 1
mem = {k: v for k, v in sorted(ops.items())
       if re.fullmatch(r"(ld|sd|lw|sw|lh|sh|lb|lbu|sb)", k)}
print("== Lab6Interrupt_main.o: обращения к памяти ==")
print("  ", mem, "| всего инструкций:", sum(ops.values()))

for fn in ("init_table", "run_tests"):
    s = out.find(f"<{fn}>:")
    if s < 0:
        continue
    seg = out[s:]
    body = seg.splitlines()
    stop = [i for i, l in enumerate(body[1:], 1) if re.match(r"^[0-9a-f]{6,} <", l.strip())]
    body = body[:stop[0]] if stop else body
    hits = [l.strip() for l in body if re.search(r"\b(ld|sd|lw|sw|lh|sh|lbu|sb)\b", l)]
    print(f"\n== {fn}: {len(hits)} обращений к памяти ==")
    print("\n".join("  " + h for h in hits[:12]))

# ---- 2) эмпирическая проверка невыровненных обращений в ЭТОМ jail ----
ASM = """
	.text
	.globl main
main:
	la	t0, buf			# buf[i] = i, чтобы видеть, что реально записано
	li	t1, 0
	li	t2, 64
fill:
	add	t3, t0, t1
	sb	t1, 0(t3)
	addi	t1, t1, 1
	blt	t1, t2, fill

	lw	a0, 6(t0)			# int32 на НЕвыровненном адресе (offset 6)
	la	t5, magic
	ld	a1, 0(t5)
	sd	a1, 10(t0)			# int64 на НЕвыровненном (offset 10)
	ld	a2, 10(t0)			# чтение того же слота
	li	a3, 1234
	sh	a3, 18(t0)			# int16 (offset 18)
	lh	a4, 18(t0)

	la	t4, res			# результаты -- в ВЫРОВНЕНную область
	sd	a0, 0(t4)
	sd	a2, 8(t4)
	sd	a4, 16(t4)

	li	a7, 64
	li	a0, 1
	la	a1, res
	li	a2, 24
	ecall
	li	a7, 64
	li	a0, 1
	la	a1, buf
	li	a2, 24
	ecall
	li	a0, 0
	li	a7, 93
	ecall

	.bss
	.align 4
res:
	.space 24
buf:
	.space 64

	.data
	.align 8
magic:
	.dword 0x1122334455667788
"""
open("/tmp/ua.s", "w").write(ASM)
rc, o = sh("riscv64-unknown-linux-gnu-g++ -c -static /tmp/ua.s -o /tmp/ua.o")
print("\n== сборка probe ==", rc, o.strip()[:400])
rc, o = sh("riscv64-unknown-linux-gnu-g++ /tmp/ua.o -static -o /tmp/jail/ua.x")
print("== линковка probe ==", rc, o.strip()[:400])
rc, o = sh("chroot /tmp/jail /qemu-riscv64 ua.x | od -An -tx1")
print(f"\n== probe rc={rc} ==")
print(o.strip())
print("""
эталон ЕСЛИ невыровненные обращения работают:
  res[0..7]   lw@6        = 06 07 08 09 00 00 00 00
  res[8..15]  ld@10       = 88 77 66 55 44 33 22 11
  res[16..23] lh@18       = d2 04 00 00 00 00 00 00
  buf[0..23]  после sd/sh = 00 01 02 03 04 05 06 07 08 09 88 77 66 55 44 33 22 11 d2 04 14 15 16 17
иначе процесс умирает по SIGBUS (rc != 0, вывод пуст).""")

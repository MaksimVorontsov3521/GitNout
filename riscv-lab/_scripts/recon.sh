#!/bin/bash
# Stage A: environment recon + prog.x disassembly, driven through the real
# lab2_debug interactive session (stdin of the in-container bash).
cd /app

echo "===== TOOLS ====="
for t in riscv64-unknown-linux-gnu-gcc riscv64-unknown-linux-gnu-gdb \
         riscv64-unknown-linux-gnu-objdump riscv64-unknown-linux-gnu-readelf \
         qemu-riscv64 nm python3; do
  printf '%-34s %s\n' "$t" "$(command -v "$t" 2>/dev/null || echo '<not found>')"
done

echo "===== LS /app ====="
ls -la /app

echo "===== PROG.X HEADER ====="
riscv64-unknown-linux-gnu-readelf -h prog.x | head -20
echo "-- entry point --"
riscv64-unknown-linux-gnu-readelf -h prog.x | grep -i entry

echo "===== SYMBOLS ====="
nm prog.x 2>/dev/null | head -20

echo "===== FULL DISASSEMBLY ====="
riscv64-unknown-linux-gnu-objdump -d --no-show-raw-insn prog.x

echo "===== ZEROING CANDIDATES (dest a0, source x0/zero or imm 0) ====="
riscv64-unknown-linux-gnu-objdump -d --no-show-raw-insn prog.x \
  | grep -nE 'a0,\s*(x0|zero)\b|a0,\s*[a-z0-9]+,\s*0\s*$'

echo "===== DONE ====="
exit 0

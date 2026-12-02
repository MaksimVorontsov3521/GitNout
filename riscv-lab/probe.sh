#!/bin/bash
# Вспомогательная проверка окружения образа практикума
for t in riscv64-linux-gnu-gcc riscv64-unknown-linux-gnu-gcc riscv64-unknown-elf-gcc qemu-riscv64 file objdump readelf; do
  p=$(command -v "$t" 2>/dev/null)
  if [ -z "$p" ]; then p="<not found>"; fi
  printf '%-34s %s\n' "$t" "$p"
done
echo "--- versions ---"
riscv64-linux-gnu-gcc --version 2>/dev/null | head -1
qemu-riscv64 --version 2>/dev/null | head -1
file --version 2>/dev/null | head -1
echo "--- os ---"
cat /etc/os-release 2>/dev/null | head -2
echo "--- ls /work ---"
ls -la /work

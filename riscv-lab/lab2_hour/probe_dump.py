import subprocess, re
from riscv_course.random_asm_generator.utils import MODE_GENERATE, generate_random_source_simple
seed = 2026120210
src = generate_random_source_simple(10, 4, MODE_GENERATE, seed)
open("/tmp/gmain.s","w").write(src)
r = subprocess.run("riscv64-unknown-linux-gnu-gcc -nostdlib -static -g /tmp/gmain.s -o /tmp/gprog.x", shell=True, capture_output=True, text=True)
print("build rc", r.returncode, r.stderr[:300])
r = subprocess.run("riscv64-unknown-linux-gnu-objdump -d --no-show-raw-insn /tmp/gprog.x", shell=True, capture_output=True, text=True)
print("objdump rc", r.returncode)
print(r.stdout[:2500])

#!/bin/bash
# Stage B (v3): two independent gdb methods, both inside the real lab2_debug shell.
#   Method 1: instruction-by-instruction trace from the attach point (0x100b0).
#   Method 2: classic breakpoint on the suspect address, installed BEFORE continue.
cd /app

run_gdb() {  # $1 = gdbstub port, $2 = command file
  qemu-riscv64 -g "$1" prog.x &
  local pid=$!
  sleep 1
  riscv64-unknown-linux-gnu-gdb -q -nx -batch prog.x -x "$2"
  local rc=$?
  kill $pid 2>/dev/null; wait $pid 2>/dev/null
  echo "----- gdb exit code: $rc -----"
}

# ---------- Method 1: single-step trace ----------
# main.s lines 5..25 (21 instructions) execute before PC lands on line 26,
# which is the injected "ori a0, x0, 0" at 0x10102.
{
  echo 'set pagination off'
  echo 'target remote localhost:1234'
  echo 'display/i $pc'
  echo 'display/d $a0'
  for i in $(seq 1 21); do echo 'si'; done
  echo 'echo \n### METHOD1: PC is now on the zeroing instruction; a0 BEFORE it: ###\n'
  echo 'printf "a0 BEFORE zeroing = %d  (0x%016x)\n", $a0, $a0'
  echo 'si'
  echo 'printf "a0 AFTER  zeroing = %d\n", $a0'
  echo 'detach'
  echo 'quit'
} > /tmp/m1.gdb
echo "================= METHOD 1: STEP-BY-STEP TRACE ================="
run_gdb 1234 /tmp/m1.gdb

# ---------- Method 2: breakpoint on the suspect instruction ----------
{
  echo 'set pagination off'
  echo 'target remote localhost:1235'
  echo 'break *0x10102'
  echo 'continue'
  echo 'echo \n### METHOD2: stopped BEFORE 0x10102 ###\n'
  echo 'x/1i $pc'
  echo 'printf "a0 BEFORE zeroing = %d  (0x%016x)\n", $a0, $a0'
  echo 'info registers a0 a1 a2 a3'
  echo 'si'
  echo 'x/1i $pc-4'
  echo 'printf "a0 AFTER  zeroing = %d\n", $a0'
  echo 'echo \n### METHOD2 control: the exit-prep li a0,0 at 0x10116 ###\n'
  echo 'break *0x10116'
  echo 'continue'
  echo 'x/3i $pc'
  echo 'printf "a0 at exit-prep   = %d\n", $a0'
  echo 'detach'
  echo 'quit'
} > /tmp/m2.gdb
echo "================= METHOD 2: BREAKPOINT ========================="
run_gdb 1235 /tmp/m2.gdb
exit 0

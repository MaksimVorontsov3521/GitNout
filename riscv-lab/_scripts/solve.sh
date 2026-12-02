#!/bin/bash
# Универсальный решер lab2_debug (любой seed и любая длина стартовой секции).
# Выполняется ВНУТРИ отладочного шела, который открывает настоящая команда
# инициализации из методички:
#   1) main.s + дизассемблирование prog.x
#   2) структурный поиск внедрённой инструкции обнуления a0 + независимая
#      эмуляция на Python (оживаемое значение)
#   3) gdb через gdbstub qemu: факт a0 ДО и ПОСЛЕ этой инструкции
#      + контрольная точка на служебном li a0,0 из блока END
set -u
cd /app

echo "############ 0. СГЕНЕРИРОВАННЫЙ ИСХОДНИК (main.s в /app после init) ############"
cat -n main.s

echo "############ 1. ДИЗАССЕМБЛИРОВАНИЕ prog.x ############"
riscv64-unknown-linux-gnu-readelf -h prog.x | grep -i 'entry point'
nm prog.x | grep -E '_start|main' || true
riscv64-unknown-linux-gnu-objdump -d --no-show-raw-insn prog.x | tee /tmp/dis.txt

echo "############ 2. НЕЗАВИСИМАЯ ЭМУЛЯЦИЯ (Python) ############"
python3 -m py_compile /host/emu.py || { echo "!! emu.py не компилируется"; exit 1; }
python3 /host/emu.py /tmp/dis.txt 2>&1 | tee /tmp/emu.out
TARGET=$(sed -n 's/^EMU_TARGET=//p' /tmp/emu.out)
EXITADDR=$(sed -n 's/^EMU_EXIT_ADDR=//p' /tmp/emu.out)
EMU_ANS=$(sed -n 's/^EMU_ANSWER=//p' /tmp/emu.out)
echo "--> target=${TARGET} exit_prep=${EXITADDR} emulator_answer=${EMU_ANS}"
[ -n "${TARGET}" ] || { echo "!! целевая инструкция не определена"; exit 1; }

echo "############ 3. GDB (qemu-riscv64 gdbstub + riscv64 cross-gdb) ############"
qemu-riscv64 -g 1234 prog.x &
QP=$!
sleep 1

{
  echo 'set pagination off'
  echo 'set confirm off'
  echo 'target remote localhost:1234'
  echo "break *${TARGET}"                 # breakpoint ставится ДО первого continue
  echo 'continue'
  echo 'echo \n=== останов ПЕРЕД внедрённым обнулением ===\n'
  echo 'x/1i $pc'
  echo 'printf "GDB_A0_BEFORE=%d\n", $a0'
  echo 'info registers a0 a1 a2 a3'
  echo 'si'
  echo 'x/i $pc-4'
  echo 'printf "GDB_A0_AFTER=%d\n", $a0'
  if [ -n "${EXITADDR}" ]; then
    echo 'echo \n=== контроль: служебное li a0,0 из блока END ===\n'
    echo "break *${EXITADDR}"
    echo 'continue'
    echo 'x/3i $pc'
    echo 'printf "GDB_A0_AT_EXIT_PREP=%d\n", $a0'
  fi
  echo 'detach'
  echo 'quit'
} > /tmp/gdb_cmds

riscv64-unknown-linux-gnu-gdb -q -nx prog.x -batch -x /tmp/gdb_cmds 2>&1 | tee /tmp/gdb.out
GB=$(sed -n 's/^GDB_A0_BEFORE=//p' /tmp/gdb.out | head -1)
GA=$(sed -n 's/^GDB_A0_AFTER=//p' /tmp/gdb.out | head -1)
GE=$(sed -n 's/^GDB_A0_AT_EXIT_PREP=//p' /tmp/gdb.out | head -1)
kill ${QP} 2>/dev/null; wait ${QP} 2>/dev/null

echo "############ 4. ИТОГ ############"
echo "emulator a0 before     = ${EMU_ANS}"
echo "gdb      a0 before     = ${GB}"
echo "gdb      a0 after      = ${GA}   (должно быть 0)"
echo "gdb      a0 at END-prep= ${GE}   (должно отличаться от ответа)"
if [ "${EMU_ANS}" = "${GB}" ] && [ "${GA}" = "0" ] && [ "${GE}" != "${GB}" ]; then
  echo "СОВПАДЕНИЕ: все три источника согласованы"
  echo "ANSWER=${EMU_ANS}"
else
  echo "RAZLICHIE: emulator=${EMU_ANS} gdb_before=${GB} gdb_after=${GA} gdb_endprep=${GE}"
  echo "ANSWER=CONFLICT"
fi
exit 0

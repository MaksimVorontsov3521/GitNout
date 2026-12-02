# Lab 2 (debug), усложнённое условие — 01.12.2026

**SEED = 20261201** (текущая дата MSK в формате годмесяцдень)
**`--starting-section-length 15`** (усложняющий флаг) · `--ending-section-length` = 4 (по умолчанию)

## Ответ: `3967` · Проверка: `Passed: True / OK`

Token (срок жизни 300 с, выпущен 13:53:36 MSK, истекает 13:58:36 MSK):

```
eNrLSbRKsjKKT0lNKrUCgfR4IyBpYGRlZmhlZABkGloZmluaGRoZmRia6lkYWhgbmwAAd04MxA==
```

> Перевыпустить: `docker run --rm -it riscvcourse/workshop_risc-v lab2_debug --mode check --seed 20261201 --starting-section-length 15 --answer 3967`

---

## 1. Условия задачи

Инициализация (команда из методички, подставлен SEED текущего дня):

```bash
docker run --rm -it riscvcourse/workshop_risc-v lab2_debug \
    --print-task-when-interactive -i --mode init --seed 20261201 \
    --starting-section-length 15 --jail-exec '' --jail-path ''
```

Проверка:

```bash
docker run --rm -it riscvcourse/workshop_risc-v lab2_debug --mode check --seed 20261201 --starting-section-length 15 --answer 3967
```

Воспроизводимость: команды отладочного шела подавались из файла
([_scripts/wrapper_solve.sh](_scripts/wrapper_solve.sh) → `python3 main.py lab2_debug ... < /host/solve.sh`),
поэтому вся сессия залогирована; сам решер не зависит ни от seed, ни от длины секции
([_scripts/solve.sh](_scripts/solve.sh), [_scripts/emu.py](_scripts/emu.py)).

## 2. Механика задания (по исходникам проверяющей системы)

* `prog.x` = `_start` (не `main`!), собран `-nostdlib -static -g`, точка входа `0x100b0`.
* Генератор ([_rc/random_asm_generator/utils.py](_rc/random_asm_generator/utils.py#L79-L94)):
  инициализация `a0..a3` значениями 2..1000 → **15** случайных инструкций →
  **одна внедрённая инструкция из `ZEROING_COMMANDS`** → **4** случайных инструкции →
  `END` (`addi a0,x0,0; addi a7,x0,93; ecall`).
* Эталонный ответ ([_rc/lab2_debug/lab2_debug.py](_rc/lab2_debug/lab2_debug.py#L97-L121)): при проверке
  тот же seed, но на месте внедрённого обнуления подставляется `call print_result`,
  а `print_result` делает `fprintf(stderr, "%d", a0)`. RNG до этой точки идентичен,
  поэтому эталон = **значение `a0` непосредственно перед внедрённым обнулением**.
* Ловушка усложнённого варианта: блок `END` содержит **ту же** `addi a0, x0, 0`,
  которую objdump показывает как `li a0,0`. Она готовит код возврата `exit(0)`
  и всегда стоит непосредственно перед `li a7,93`. Целевая — единственная,
  после которой идёт дальше арифметика.

## 3. Результат дизассемблирования

```
00000000000100b0 <_start>:
   100b0: li  a0,147   \  инициализация
   100b4: li  a1,926    }
   100b8: li  a2,992    }
   100bc: li  a3,257   /
   100c0 ... 10108 : 19 инструкций стартовой секции (длина 15 + рандомизация)
=> 1010c: li  a0,0        <-- ВНЕДРЁННОЕ ОБНУЛЕНИЕ (в main.s: addi a0, x0, 0)
   1010e: or  a0,zero,a2  \
   10112: or  a3,a1,a2     } финальная секция (4 инструкции)
   10116: and a2,a3,676    }
   1011a: add a1,a0,244    }
   1011e: and a2,a1,68    /
   10122: add a0,a3,a2
   10126: or  a3,a2,346
   1012a: li  a0,0        <-- служебное: приготовление exit(0), НЕ ответ
   1012c: li  a7,93
   10130: ecall
```

Структурный поиск даёт ровно два кандидата формы «обнуление a0», из них один — целевой:

```
  0x1010c: li a0,0   -> *** ЦЕЛЕВАЯ ***
  0x1012a: li a0,0   -> подготовка exit(0) — НЕ целевая
```

## 4. Три независимых подтверждения

| Источник | a0 перед `0x1010c` | a0 после | a0 перед служебной `0x1012a` |
|---|---|---|---|
| Python-эмуляция по листингу objdump ([_scripts/emu.py](_scripts/emu.py)) | **3967** | 0 | −3401 |
| gdb: `break *0x1010c` → `continue` → `si` | **3967** (`0xf7f`) | 0 | −3401 |
| Ручной счёт по main.s | **3967** | 0 | −3401 |

gdb-сессия (кросс-gdb запускает RISC-V-ELF только через gdbstub qemu):

```bash
qemu-riscv64 -g 1234 prog.x &
riscv64-unknown-linux-gnu-gdb -q -nx prog.x \
    -ex 'target remote localhost:1234' -ex 'break *0x1010c' -ex 'continue' ...
```

```
Breakpoint 1, _start () at main.s:29
29      addi a0, x0, 0
=> 0x1010c <_start+92>:  li a0,0
GDB_A0_BEFORE=3967
a0  0xf7f  3967      a1  0xfffffffffffff2b6  -3402
a2  0x235  565       a3  0xf7f  3967
(gdb) si
GDB_A0_AFTER=0
```

Ручной счёт (стартовая секция, 64-битная арифметика):
`a0=147, a1=926, a2=992, a3=257` → `add a0,a3,a2`: 926+992=1918 → `xor a0,a1,411`: 926^411=517
→ `add a1,a0,171`=688 → `ori a2,a1,321`: 688|321=1009 → `addi a3,a2,629`=1621 → `sub a1,x0,a3`=−1621
→ `sub a0,a2,a1`: 1009+1621=2630 → `addi a2,a0,502`=3132 → `ori a3,a2,863`: 3132|863=3967
→ `ori a0,a3,313`: 3967|313=3967 → `andi a2,a0,565`: 3967&565=565 → `or a0,a3,a2`: 3967|565=3967
→ `or a0,x0,a3`: 0|3967=3967 → **`addi a0,x0,0`** (обнуление).

## 5. Замечания

* `x/i $pc-4` в скрипте выполнялся уже после `si`, поэтому показал середину следующей
  инструкции (`0x1010a: add a2,sp,68`) — артефакт порядка команд, на значение `a0` не влияет.
* План в методичке для базового варианта здесь не работает в трёх местах: `disas main`
  (нет `main`, нужна `_start`), `gdb ./prog.x` + `start` (нужен `qemu-riscv64 -g` + `target remote`),
  и поиск паттернов `xor a0,tX,tX` / `sub a0,tX,tX` (генератор их не создаёт; в этот раз
  выпало `addi a0, x0, 0`, которое objdump показывает как `li a0,0` — «в лоб», несмотря
  на формулировку задания).
* Ответ может отличаться от дня к дню: seed = дата MSK, плюс меняются
  `--starting-section-length` и другие усложняющие флаги.

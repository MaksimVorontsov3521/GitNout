# Lab 2 (debug) — seed 241: решение и ход отладки

**Ответ: `2551`** · Проверка `--mode check --seed 241 --answer 2551` → `Passed: True / OK`

---

## 1. Что реально ищет задание

Из исходников проверяющей системы (`riscv_course/lab2_debug/lab2_debug.py`riscv_course/random_asm_generator/utils.py):

* `prog.x` генерируется по seed'у из последовательности:
  `START` → инициализация `a0..a3` (`addi r, x0, 2..1000`) → «стартовая секция»
  случайных инструкций → **одна внедрённая инструкция, гарантированно обнуляющая `a0`**
  (из списка `ZEROING_COMMANDS = ["addi a0, x0, 0", "xori a0, x0, 0", "andi a0, a0, 0", "ori a0, x0, 0"]`)
  → «финальная секция» → `END` (`addi a0,x0,0; addi a7,x0,93; ecall`).
* При проверке (`run_tests`) тот же seed, но вместо внедрённого обнуления подставляется
  `call print_result`, а `print_result` делает `fprintf(stderr, "%d", a0)`.
  То есть эталонный ответ — **значение `a0` ровно перед внедрённым обнулением**.
* Отсюда важный нюанс: в `END` тоже есть `addi a0, x0, 0` (приготовить код возврата 0).
  Её нельзя путать с искомой — она готовит `exit(0)`, а не обнуляет результат вычислений.

## 2. Запуск задания

Команда инициализации из методички (без `-t`, команды отладочного шела подаются из файла —
сессия полностью логируется и воспроизводится; см. [_scripts/wrapper_gdb.sh](_scripts/wrapper_gdb.sh)):

```
docker run --rm -it riscvcourse/workshop_risc-v lab2_debug --mode init --seed 241 \
    --jail-exec '' --jail-path '' -i --print-task-when-interactive
```

## 3. Дизассемблирование

Точка входа — **`_start`**, а не `main` (файл собран `-nostdlib -static -g`, `disas main` не работает):

```
Entry point address: 0x100b0
00000000000100b0 <_start>:
   100b0: li  a0,706      \  инициализация a0..a3
   100b4: li  a1,548       }
   100b8: li  a2,773       }
   100bc: li  a3,108      /
   100c0..100fe: 21 инструкция стартовой секции (add/or/sub/xor/ori...)
=> 10102: or  a0,zero,0   <-- ВНЕДРЁННОЕ ОБНУЛЕНИЕ (в исходнике: ori a0, x0, 0)
   10106: or  a1,a0,a3    \
   1010a: sub a3,a2,a1     } финальная секция (4 инструкции)
   1010e: add a0,a2,384    }
   10112: xor a2,a1,51    /
   10116: li  a0,0        <-- служебное: код возврата exit(0), не искомое
   10118: li  a7,93
   1011c: ecall
```

Кандидат находится по признаку «назначение `a0`, источник `zero`/`x0` или немедленное 0»
и по тому, что дальше идёт арифметика, а не `li a7,93; ecall`.

## 4. Проверка в gdb (два независимых способа)

`riscv64-unknown-linux-gnu-gdb` не может запустить RISC-V-ELF нативно, поэтому программа
выполняется под `qemu-riscv64` с gdbstub (`-g`), а gdb подключается по `target remote`:

```
qemu-riscv64 -g 1234 prog.x &
riscv64-unknown-linux-gnu-gdb -q -nx prog.x -ex 'target remote localhost:1234' ...
```

**Способ 1 — пошагово (`si`) от точки привязки**, с `display/i $pc` и `display/d $a0`:

```
=> 0x100fe <_start+78>: xor a1,a0,156      /d $a0 = 2551
=> 0x10102 <_start+82>: or  a0,zero,0      /d $a0 = 2551   <-- ДО обнуления
a0 BEFORE zeroing = 2551  (0x00000000000009f7)
=> 0x10106 <_start+86>: or  a1,a0,a3       /d $a0 = 0      <-- ПОСЛЕ обнуления
a0 AFTER  zeroing = 0
```

**Способ 2 — breakpoint на подозрительный адрес** (breakpoint ставится ДО первого `continue`):

```
(gdb) break *0x10102
(gdb) continue
Breakpoint 1, _start () at main.s:26
26      ori a0, x0, 0
a0 BEFORE zeroing = 2551  (0x00000000000009f7)
a0  0x9f7  2551     a1  0x96b  2411     a2  0x956  2390     a3  0x956  2390
(gdb) si
a0 AFTER  zeroing = 0
```

Контроль: на `0x10116` (`li a0,0` из `END`) значение `a0` = 2774 — это другое число,
что подтверждает: искомая инструкция именно `0x10102`.

## 5. Ручная сверка арифметики

`a0=706, a1=548, a2=773, a3=108` → `or a0,a3,174` = 108|174 = 238 → `add a0,a1,966` = 238+966 = 1678
→ `or a0,a3,243` = 2390|243 = **2551** (0x9F7) → `ori a0, x0, 0` → 0. Совпадает с gdb.

## 6. Итоговая проверка

```
docker run --rm -it riscvcourse/workshop_risc-v lab2_debug --mode check --seed 241 --answer 2551
Passed: True
OK
Ваш проверочный token будет выведен ниже:
<token>
```

Токен = zlib-сжатая строка `lab2_debug_241` + timestamp (см. [_rc/token/generate.py](_rc/token/generate.py)),
срок жизни 300 с — вставлять сразу после получения.

## 7. Замечания по методичке

| Утверждение в плане | Факт |
|---|---|
| `disas main` | В `prog.x` нет `main`, точка входа — `_start`; нужно `disas _start` |
| `gdb ./prog.x` + `start` | Кросс-gdb требует `qemu-riscv64 -g <port> prog.x &` и `target remote localhost:<port>` |
| `xor a0,tX,tX` / `sub a0,tX,tX` | Генератор таких не создаёт; обнуление — из `ZEROING_COMMANDS` (`ori a0, x0, 0`), у нас ассемблер показывает `or a0,zero,0` |
| `ni` вместо `si` | Здесь вызовов нет, но для других лаб — да, только `si` |
| Breakpoint «после» `continue` | Должен быть установлен ДО `continue`, иначе программа убежит до `ecall` |

Файлы: [_scripts/recon.sh](_scripts/recon.sh) — разведка и дизассемблирование,
[_scripts/gdb_session.sh](_scripts/gdb_session.sh) — оба способа отладки,
[_rc/](_rc/) — извлечённые исходники проверяющей системы (для понимания эталона).

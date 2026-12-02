#!/usr/bin/env python3
"""Генератор и верификация solution для lab5_daemon (обработка нажатий кнопок).

Протокол led.cpp (восстановлен из кода проверяющей системы):

  * solution() вызывается из thread_fn() В ОТДЕЛЬНОМ ПОТОКЕ и не должна возвратиться:
    возврат -> fatal_error("программа неожиданно завершила работу (с помощью ret)").
  * Штатное завершение: после обработки всех состояний основной поток ставит
    is_child_still_running=false и делает join, а наш поток выходит через exit(0)
    ВНУТРИ delay(). То есть цикл должен быть бесконечным и регулярно звать delay().
  * delay() обязана вызываться хотя бы раз, иначе fatal_error
    ("ваша программа не вызывала функцию delay()") -- проверяется по sleep_cnt.
  * get_button_status(i) фатально ошибётся при i вне [0, N_BUTTONS),
    set_led_status(i, v) -- при i вне [0, N_LEDS).
  * leds/buttons -- volatile unsigned long long, начальное состояние leds = 0
    ("изначально все светодиоды выключены"), единственный писатель leds -- мы.
  * Тест: ТЕСТ выставляет buttons, спит THINK_TIME_US = TIME_SCALE*1000 мкс
    (по умолчанию TIME_SCALE=3 -> 3 мс), затем сравнивает leds с ожидаемым.
  * Сверка результата: output = stderr.strip() + stdout.strip() сравнивается с
    expected == '', то есть ПРОГРАММА НЕ ДОЛЖНА НИЧЕГО печатать (в тестовом режиме
    логи идут в stringstream, а не в stderr) и обязана завершиться с кодом 0.
  * allowed_symbols = {delay, set_led_status, get_button_status}: никаких внешних
    символов кроме этих трёх (проверка по nm -a, см. _compile_internal).

Подход: выражение дня (leds[i] = ...) исполняется тем же exec, которым пользуется
_generate_tests, для ВСЕХ 2**n_buttons состояний кнопок -> получается готовая таблица
"маска кнопок -> маска светодиодов", которая вшивается в .data. Сборка за 3 мс тогда
не зависит от сложности выражения: за итерацию делаем ровно n_reads get_button_status
+ (только при изменении) set_led_status + одну delay().
"""
import argparse
import random
import re
import subprocess
import sys
import time

from riscv_course.lab5_daemon.lab5_daemon import Lab5Daemon, DEFAULT_N_STATES_PER_TEST

CXX = "riscv64-unknown-linux-gnu-g++"
OBJDUMP = "riscv64-unknown-linux-gnu-objdump"


class L:
    def __init__(self):
        self.n = 0

    def new(self, tag):
        self.n += 1
        return f".L{self.n}{tag}"


# ------------------------------------------------------------- оракул ----
def oracle_table(code_str, n_buttons, n_leds):
    """Таблица маска_кнопок -> маска_светодиодов, вычисленная exec'ом чекера."""
    compiled = compile(code_str, "<string>", "exec")
    table = []
    for bits in range(1 << n_buttons):
        buttons = [(bits >> i) & 1 for i in range(n_buttons)]
        leds = [0] * n_leds
        exec(compiled)  # noqa: S102 -- тот же механизм, что в _generate_tests
        mask = 0
        for i in range(n_leds):
            mask |= ((1 if leds[i] else 0) << i)
        table.append(mask)
    return table


# ---------------------------------------------------------- генератор ----
def emit(n_buttons, n_leds, table, delay_first=True):
    """Цикл активного ожидания.

    delay_first=True ставит delay() в НАЧАЛО тела цикла (примечание 3 к lab5).
    Порядок сверяется замером (calibrate) для обеих расстановок, а не
    рассуждением: худший случай формально одинаков, но запас измеряем явно.
    """
    l = L()
    read_l, read_end = l.new("rd"), l.new("rde")
    set_l, set_nx, set_end = l.new("st"), l.new("stn"), l.new("ste")
    diff_end = l.new("dif")
    top = l.new("top")

    lines = [
        # ВАЖНО: пререквизит lab5 смотрит '.globl solution' ровно в lines[0],
        # а load_student_solution делает .strip() только по краям всего файла,
        # поэтому первая строка обязана быть именно директивой видимости.
        ".globl solution",
        "\t# lab5_daemon: цикл активного ожидания.",
        "\t# s0 = маска кнопок, s1 = ТЕНЬ состояния светодиодов, s2/s3 = счётчики,",
        "\t# s4 = base таблицы. Регистры s* хелперы сохраняют по ABI (это проверяется",
        "\t# по их прологам), поэтому они выживают между вызовами",
        "\t# get_button_status/set_led_status/delay.",
        "\t# Решение НИКОГДА не выполняет ret: выход только через exit(0) внутри",
        "\t# delay(), когда система проверки закончит тестирование",
        "\t# (is_child_still_running=false).",
        f"\t# delay() стоит {'В НАЧАЛЕ тела цикла (примечание 3)' if delay_first else 'В КОНЦЕ тела цикла'}.",
        "\t.text",
        "solution:",
        f"\tla\ts4, led_table",
        f"\tli\ts1, 0\t\t# все светодиоды выключены (начальное состояние)",
        "",
        f"{top}:",
    ]
    if delay_first:
        lines += [
            "\t# --- 0. активное ожидание: delay() отдаёт квант времени и,",
            "\t#      одновременно, является единственной точкой выхода ---",
            "\tjal\tra, delay",
            "",
        ]
    lines += [
        "\t# --- 1. читаем состояние ВСЕХ разрешённых кнопок в маску s0 ---",
        "\tli\ts0, 0",
        "\tli\ts2, 0",
        f"{read_l}:",
        f"\tli\tt0, {n_buttons}",
        f"\tbge\ts2, t0, {read_end}",
        "\tmv\ta0, s2",
        "\tjal\tra, get_button_status",
        "\tandi\ta0, a0, 1\t\t# приводим к 0/1 на случай нестандартного возврата",
        "\tsll\ta0, a0, s2",
        "\tor\ts0, s0, a0",
        "\taddi\ts2, s2, 1",
        f"\tj\t{read_l}",
        f"{read_end}:",
        "",
        "\t# --- 2. цель = таблица[маска кнопок] ---",
        "\tslli\tt0, s0, 2",
        "\tadd\tt0, s4, t0",
        "\tlw\ts3, 0(t0)",
        "",
        "\t# --- 3. зажигаем/гасим ТОЛЬКО отличающиеся светодиоды ---",
        "\t# leds пишет только наш поток, поэтому тень надёжна и лишние вызовы",
        "\t# set_led_status (дорогой: мьютекс + форматирование лога) пропускаем.",
        f"\tbeq\ts3, s1, {diff_end}",
        "\tli\ts2, 0",
        f"{set_l}:",
        f"\tli\tt0, {n_leds}",
        f"\tbge\ts2, t0, {set_end}",
        "\tsrl\ta1, s3, s2",
        "\tandi\ta1, a1, 1",
        "\tsrl\tt1, s1, s2",
        "\tandi\tt1, t1, 1",
        f"\tbeq\ta1, t1, {set_nx}",
        "\tmv\ta0, s2",
        "\tjal\tra, set_led_status",
        f"{set_nx}:",
        "\taddi\ts2, s2, 1",
        f"\tj\t{set_l}",
        f"{set_end}:",
        f"{diff_end}:",
        "\tmv\ts1, s3\t\t# тень = целевое состояние",
        "",
    ]
    if not delay_first:
        lines += [
            "\t# --- 4. активное ожидание в КОНЦЕ тела цикла (для сравнения) ---",
            "\tjal\tra, delay",
            "",
        ]
    lines += [
        f"\tj\t{top}",
        "",
        "\t.data",
        "\t.align 4",
        "led_table:",
    ]

    for i in range(0, len(table), 8):
        chunk = table[i:i + 8]
        lines.append("\t.word " + ",".join(str(v) for v in chunk))
    return "\n".join(lines) + "\n"


# ------------------------------------------------------- статика ----
def static_prereq(src):
    """Ровно check_sol_prereq из Lab5Daemon + дополнительные инварианты протокола."""
    lines = src.strip().splitlines()
    ok = True

    def chk(c, msg):
        nonlocal ok
        print(("  OK   " if c else "  FAIL ") + msg)
        ok = ok and bool(c)

    chk(len(lines) > 0, "файл не пуст")
    chk(".globl solution" in lines[0], "'.globl solution' в первой строке")
    chk("solution:" in src, "метка 'solution:'")
    # протокол led.cpp: возврат из solution() = fatal_error, поэтому ret быть не должно
    mnems = []
    for raw in src[src.find("solution:"):].splitlines():
        code = raw.split("#")[0]
        for part in code.split(";"):
            tok = part.strip().split()
            if tok:
                mnems.append(tok[0].rstrip(":"))
    chk("ret" not in mnems, "нет инструкции 'ret' (иначе fatal_error)")
    chk("delay" in src, "вызывается delay()")
    chk("get_button_status" in src, "вызывается get_button_status")
    chk("set_led_status" in src, "вызывается set_led_status")
    return ok


def forbidden_symbols(obj):
    p = subprocess.run(f"nm -a {obj}", shell=True, stdout=subprocess.PIPE)
    symbols = [x.split() for x in p.stdout.decode().splitlines() if len(x.split()) >= 3]
    allowed = {"delay", "set_led_status", "get_button_status"}
    return [s[-1] for s in symbols if s[-2] == "U" and s[-1] not in allowed], \
           [s[-1] for s in symbols if s[-2] == "U"]


def build(src_path, jail="/tmp/jail"):
    """Повторяем _compile_internal: g++ -c -static, nm-фильтр, линковка с led.o."""
    cmds = [
        f"{CXX} -c -static {src_path} -o {jail}/studwork.o",
        f"{CXX} {jail}/Led5.o {jail}/studwork.o -static -o {jail}/prog.x",
    ]
    r = subprocess.run(cmds[0], shell=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if r.returncode:
        print("!! сборка sol.s:\n" + r.stdout.decode())
        return False
    forb, undef = forbidden_symbols(f"{jail}/studwork.o")
    print(f"  неизвестные символы в studwork.o: {undef}")
    print(f"  запрещённые (вне allowed_symbols): {forb}")
    if len(forb) > 1:   # ровно такая логика в _compile_internal
        return False
    # линковка: используем статический объект чекера, который лежит в /app
    r = subprocess.run(
        f"cp -f /app/Lab5Daemon_led.o {jail}/Led5.o && " + cmds[1],
        shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode:
        print("!! линковка:\n" + r.stdout.decode())
        return False
    return True


def callee_saved_preserved(jail="/tmp/jail"):
    """Проверяем по прологам хелперов, что они сохраняют s-регистры (ABI)."""
    r = subprocess.run(f"{OBJDUMP} -d {jail}/Led5.o", shell=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    txt = r.stdout.decode()
    out = {}
    for fn in ("get_button_status", "set_led_status", "delay"):
        m = re.search(r"<" + fn + r">:.*?(?=\n\n|\Z)", txt, re.S)
        if not m:
            out[fn] = "не найден"
            continue
        body = m.group(0)
        spills = re.findall(r"\t(sd|sw)\t(s\d+|fp|gp|tp),", body)
        saved = sorted(set(x[1] for x in spills))
        # любое использование s2..s11 ВНУТРИ тела без сохранения в прологе = нарушение
        used = set(re.findall(r"[,\s](s\d+|fp)\b", body))
        unsaved = sorted(u for u in used if u not in saved and not
                         re.match(r"^(sd|sw)$", u))
        out[fn] = (f"пролог сохраняет {saved or '[]'}; "
                   f"использует без сохранения {unsaved or '[]'}")
    return out


def calibrate(n_leds, n_buttons, time_scale, wrong_expected, jail="/tmp/jail"):
    """Сколько раз программа успевает ОБРАБОТАТЬ кнопки за окно ответа THINK_TIME.

    Метод: кормим тест ОДИН состояние с заведомо неверным ожидаемым ответом.
    io_loop_testing спит THINK_TIME_US, видит несоответствие и вызывает
    fatal_error, который дампит весь лог. Каждое сообщение пронумеровано
    ('[N] '), поэтому считаем delay() строго между маркерами
    'ТЕСТ: состояние кнопок изменилось' и 'ТЕСТ: ваша программа установила
    неправильное состояние диодов'.

    Важно: дамп пишется, ПОКА наш поток ещё крутится в цикле, поэтому в дампе
    оказываются и сообщения ПОСЛЕ проверки (в прошлой версии они завышали счёт:
    при time_scale=3 рисовалось 7 'итераций' на 3-миллисекундное окно, чего
    физически не может быть -- delay() спит по 1 мс). Учёт до маркера проверки
    даёт честные 3.

    Критерий >= 2 необходим и достаточен: худший случай -- последнее чтение
    произошло непосредственно ДО смены кнопок, тогда следующие чтение+обновление
    укладываются в один период, и до проверки остаётся ещё один период запаса.
    При двух шансах исключена и гонка частичного обновления: если переход
    требует нескольких set_led_status, то к моменту проверки они уже выполнены.
    """
    inp = f"1 0 {wrong_expected}"   # кнопки=0, заведомо неверная маска диодов
    cmd = (f"chroot {jail} /qemu-riscv64 prog.x test {n_leds} {n_buttons} "
           f"{time_scale}")
    p = subprocess.run(cmd, shell=True, input=inp.encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log = p.stderr.decode()

    msgs = [(int(m.group(1)), m.group(2))
            for m in re.finditer(r"^\[(\d+)\]\s*(.*)$", log, re.M)]
    upd = [n for n, t in msgs if t.startswith("ТЕСТ: состояние кнопок изменилось")]
    bad = [n for n, t in msgs
           if t.startswith("ТЕСТ: ваша программа установила неправильное")]
    if not upd or not bad:
        return None
    lo = upd[-1]
    later = [n for n in bad if n > lo]
    if not later:
        return None
    hi = later[0]
    window = [t for n, t in msgs if lo < n < hi]
    return dict(
        chances=len([t for t in window if "ПРОГ: delay()" in t]),
        reads=len([t for t in window if "get_button_status(0)" in t]),
        sets=len([t for t in window if "set_led_status(" in t]),
        window_msgs=len(window),
    )


# ------------------------------------------------------- прогоны ----
def run_bin(inp, n_leds, n_buttons, time_scale, jail="/tmp/jail", timeout=10):
    cmd = f"chroot {jail} /qemu-riscv64 prog.x test {n_leds} {n_buttons} {time_scale}"
    try:
        p = subprocess.run(cmd, shell=True, input=inp.encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, None, "TIMEOUT"
    return p.returncode, (p.stdout.decode() + p.stderr.decode()), None


def check_state_sequence(states, n_leds, n_buttons, time_scale, expect_map, tag):
    """states: список масок кнопок. Ожидаем, что программа за THINK_TIME выставит leds.

    Используем тот же протокол, что io_loop_testing: 'n <b> <e> ...'.
    """
    parts = [str(len(states))]
    for b in states:
        parts += [str(b), str(expect_map[b])]
    inp = " ".join(parts)
    rc, out, err = run_bin(inp, n_leds, n_buttons, time_scale)
    ok = (err is None) and rc == 0 and out.strip() == ""
    print(f"  {tag}: состояний={len(states)} rc={rc} вывод={out.strip()[:60]!r} "
          f"{'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--leds", type=int, default=8)
    ap.add_argument("--buttons", type=int, default=8)
    ap.add_argument("-x", "--time-scale", type=float, default=3)
    ap.add_argument("-n", "--n-tests", type=int, default=50)
    ap.add_argument("--out", default="/host/solution.s")
    ap.add_argument("--stress", type=int, default=40,
                    help="число дополнительных длинных прогонов")
    ap.add_argument("--delay-last", action="store_true", dest="delay_first",
                    default=True, help="против примечания 3 (для сравнения)")
    args = ap.parse_args()

    # 1. условие дня -- тем же объектом, что использует check
    task = Lab5Daemon(interactive=False, time_scale=args.time_scale,
                      n_leds=args.leds, n_buttons=args.buttons,
                      seed=args.seed, tests_num=args.n_tests,
                      fail_on_first_test=False, jail_exec="chroot",
                      jail_path="/tmp/jail")
    text = task.generate_task()
    print("=== условие (Task.code) ===")
    print(task.task.code)
    print("\n=== человекочитаемый текст ===")
    print(task.task.text)

    n_buttons, n_leds = args.buttons, args.leds
    table = oracle_table(task.task.code, n_buttons, n_leds)
    print(f"\n=== таблица истинности ({n_buttons} кнопок -> {n_leds} диодов) ===")
    print(f"  {'кнопки(bin)':>12} {'X':>6} -> {'диоды(bin)':>10} {'Y':>6}")
    for bits in range(1 << n_buttons):
        bs = "".join(str((bits >> i) & 1) for i in reversed(range(n_buttons)))
        ls = "".join(str((table[bits] >> i) & 1) for i in reversed(range(n_leds)))
        xs = " ".join(f"X{i}={(bits >> i) & 1}" for i in range(n_buttons))
        ys = " ".join(f"Y{i}={(table[bits] >> i) & 1}" for i in range(n_leds))
        print(f"  {bs:>12} {xs:>6} -> {ls:>10} {ys:>6}")

    # 2. решение
    src = emit(n_buttons, n_leds, table, delay_first=args.delay_first)
    # BOM убивает сборку (ассемблер ругается на unrecognized opcode в первой
    # строке), а Windows PowerShell 5.1 добавляет BOM каждым Set-Content
    # -Encoding UTF8. Файл пишется только отсюда и только без BOM.
    assert not src.startswith("\ufeff"), "BOM в начале решения"
    assert src.splitlines()[0] == ".globl solution", src.splitlines()[0]
    open(args.out, "w", encoding="utf-8", newline="\n").write(src)
    open("/tmp/solution.s", "w", encoding="utf-8", newline="\n").write(src)
    with open(args.out, "rb") as fh:
        head = fh.read(4)
    has_bom = head[:3] == b"\xef\xbb\xbf"
    print(f"=== байтовый контроль записанного файла: {head.hex()} "
          f"({'BOM!' if has_bom else 'OK: без BOM'}) ===")
    if has_bom:
        return 22
    print(f"\n=== solution.s -> {args.out} ===")
    print(src)

    print("=== статические требования ===")
    if not static_prereq(src):
        return 11
    if not build("/tmp/solution.s"):
        return 12
    print("=== сохранение s-регистров хелперами (проверка по прологам) ===")
    for k, v in callee_saved_preserved().items():
        print(f"  {k}: {v}")

    # 3. официальные тесты -- тем же _generate_tests
    task.load_student_solution(args.out)
    task._generate_tests()
    print(f"\n=== официальные тесты ({len(task.tests)} шт) ===")
    npass = nfail = 0
    for t in task.tests:
        res = task._run_solution_internal(t, prog_args=f"test {n_leds} {n_buttons} {args.time_scale}")
        if res is None:
            npass += 1
        else:
            nfail += 1
            if nfail <= 2:
                print("  FAIL: " + str(res)[:400])
    print(f"  официальные: pass={npass} fail={nfail}")

    # 4. полные наборы состояний: каждая маска кнопок обязана встречаться
    expect = {b: table[b] for b in range(1 << n_buttons)}
    print("\n=== покрытие всех состояний кнопок ===")
    fails = 0
    fails += check_state_sequence(list(range(1 << n_buttons)), n_leds, n_buttons,
                                  args.time_scale, expect, "все маски по очереди")
    fails += check_state_sequence(list(range(1 << n_buttons)) * 3, n_leds, n_buttons,
                                  args.time_scale, expect, "3 прогона всех масок")
    rev = list(reversed(range(1 << n_buttons)))
    fails += check_state_sequence(rev, n_leds, n_buttons, args.time_scale, expect,
                                  "в обратном порядке")

    print(f"\n=== стресс: случайные последовательности ({args.stress} прогонов) ===")
    sfail = 0
    t0 = time.time()
    for k in range(args.stress):
        random.seed(9000 + k)
        n = random.randint(1, 40)
        states = [random.randrange(0, 1 << n_buttons) for _ in range(n)]
        sfail += check_state_sequence(states, n_leds, n_buttons, args.time_scale,
                                      expect, f"стресс #{k + 1}")
    print(f"  стресс занял {time.time() - t0:.1f} с")

    # худший случай по числу вызовов: чередование 0 <-> все-маски, каждая смена
    # требует n_leds вызовов set_led_status, то есть цикл самый медленный
    print("\n=== стресс: максимум set_led_status (чередование 0 <-> полная маска) ===")
    afail = 0
    alt = [0 if k % 2 else (1 << n_buttons) - 1 for k in range(2, 2 + 60)]
    afail += check_state_sequence(alt, n_leds, n_buttons, args.time_scale, expect,
                                  "чередование масок")
    # и все пары состояний, требующие переворота всех диодов
    pairs = []
    for a in range(1 << n_buttons):
        for b in range(1 << n_buttons):
            if bin(expect[a] ^ expect[b]).count("1") == n_leds:
                pairs += [a, b]
    if pairs:
        afail += check_state_sequence(pairs, n_leds, n_buttons, args.time_scale,
                                      expect, f"все максимально отличающиеся пары "
                                              f"({len(pairs) // 2} шт)")

    # 6. калибровка временного запаса (информационный замер: официальный бюджет
    #    задаётся TIME_SCALE=3 -> 3 мс на ответ, более жёсткие значения выходят
    #    за рамки условия и служат только оценкой запаса прочности)
    print("\n=== калибровка: сколько обработок кнопок укладывается в окно ответа ===")
    ts_fail = 0
    for ts in (args.time_scale, 2, 1):
        c = calibrate(n_leds, n_buttons, ts, expect[0] ^ 1)
        if c is None:
            print(f"  time_scale={ts}: лог не разобрался")
            continue
        hard = (ts == args.time_scale)
        good = c["chances"] >= 2
        if hard and not good:
            ts_fail += 1
        note = "" if hard else "  (вне официального бюджета -- только оценка запаса)"
        print(f"  time_scale={ts}: обработок={c['chances']} reads={c['reads']} "
              f"sets={c['sets']} сообщений в окне={c['window_msgs']} -> "
              f"{'OK' if good else 'ЗАПАС < 2 ИТЕРАЦИЙ'}{note}")

    # 7. примечание 3 ("задержку лучше реализовывать в начале цикла, а не в
    #    конце"): сравниваем ОБЕ расстановки замером, а не рассуждением. Заодно
    #    это проверка, что моя верификация вообще СПОСОБНА отличить варианты:
    #    если бы замеры совпали, примечание было бы косметикой.
    print("\n=== сравнение расстановок delay() (примечание 3) ===")
    for df in (True, False):
        variant = emit(n_buttons, n_leds, table, delay_first=df)
        with open("/tmp/variant.s", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(variant)
        if not build("/tmp/variant.s"):
            print(f"  delay_{'first' if df else 'last'}: сборка отказала")
            continue
        c = calibrate(n_leds, n_buttons, args.time_scale, expect[0] ^ 1)
        st = check_state_sequence(list(range(1 << n_buttons)) * 4, n_leds,
                                 n_buttons, args.time_scale, expect,
                                 f"  delay_{'first' if df else 'last'} покрытие")
        print(f"  delay_{'first' if df else 'last'}: обработок в окне="
              f"{c['chances'] if c else '?'} reads={c['reads'] if c else '?'} "
              f"sets={c['sets'] if c else '?'} отказов_покрытия={st}")
    # восстановливаем ИЗБРАННОЕ решение в jail, чтобы всё последующее (и итог)
    # относилось именно к нему
    if not build("/tmp/solution.s"):
        return 12

    total = nfail + fails + sfail + afail + ts_fail
    print(f"\nИТОГ: fail={total} (расстановка delay: "
          f"{'в начале тела цикла' if args.delay_first else 'в конце'})")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

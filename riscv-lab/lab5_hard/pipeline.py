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


# ------------------------------------------- независимый вычислитель ----
_TOK = re.compile(r"\s*(not\b|buttons\b|\[|\]|&|\||\^|\(|\)|\d+)")


def _tokenize(s):
    pos, out = 0, []
    while pos < len(s):
        if not s[pos:].strip():
            break
        m = _TOK.match(s, pos)
        if not m:
            raise ValueError(f"не разобрано: {s[pos:pos + 24]!r}")
        out.append(m.group(1))
        pos = m.end()
    return out


class _Parser:
    """Свой разбор приоритетов (& > ^ > |), без exec: значения строго 0/1.

    'not' трактуется как префиксный оператор над атомом; это безопасно, потому что
    генератор всегда оборачивает его в скобки -- проверяем это утверждением, иначе
    мое соглашение о приоритете могло бы разойтись с Python-овским (где not слабее
    &, ^, |).
    """

    def __init__(self, toks, buttons):
        self.t, self.i, self.b = toks, 0, buttons

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def eat(self, want=None):
        tok = self.peek()
        if want and tok != want:
            raise ValueError(f"ожидал {want!r}, получил {tok!r}")
        if tok is None:
            raise ValueError("неожиданный конец выражения")
        self.i += 1
        return tok

    def primary(self):
        tok = self.peek()
        if tok == "not":
            self.eat()
            nxt = self.peek()
            assert nxt in ("(", "buttons"), f"not применён не к атому: {nxt!r}"
            return 1 - self.primary()
        if tok == "(":
            self.eat("(")
            v = self.expr()
            self.eat(")")
            return v
        if tok == "buttons":
            self.eat("buttons")
            self.eat("[")
            k = int(self.eat())
            self.eat("]")
            return self.b[k]
        if tok is not None and tok.isdigit():
            return int(self.eat())
        raise ValueError(f"неожиданный токен {tok!r}")

    def band(self):
        v = self.primary()
        while self.peek() == "&":
            self.eat()
            v = v & self.primary()
        return v

    def bxor(self):
        v = self.band()
        while self.peek() == "^":
            self.eat()
            v = v ^ self.band()
        return v

    def bor(self):
        v = self.bxor()
        while self.peek() == "|":
            self.eat()
            v = v | self.bxor()
        return v

    def expr(self):
        return self.bor()


def independent_table(code_str, n_buttons, n_leds):
    """Таблица, вычисленная МОИМ парсером, а не exec'ом чекера."""
    lines = [ln.strip() for ln in code_str.splitlines() if ln.strip()]
    parsed = []
    for ln in lines:
        m = re.match(r"^leds\[(\d+)\]\s*=\s*(.+)$", ln)
        assert m, f"строка не распознана: {ln!r}"
        idx, expr = int(m.group(1)), m.group(2)
        parsed.append((idx, _tokenize(expr)))
    assert {i for i, _ in parsed} == set(range(n_leds)), "не все диоды определены"

    table = []
    for bits in range(1 << n_buttons):
        buttons = [(bits >> i) & 1 for i in range(n_buttons)]
        leds = [0] * n_leds
        for idx, toks in parsed:
            p = _Parser(toks, buttons)
            v = p.expr()
            assert p.peek() is None, f"неразобраный хвост в {toks}"
            leds[idx] = v
        mask = 0
        for i in range(n_leds):
            mask |= ((1 if leds[i] else 0) << i)
        table.append(mask)
    return table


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
def emit(n_buttons, n_leds, table):
    l = L()
    read_l, read_end = l.new("rd"), l.new("rde")
    set_l, set_nx, set_end = l.new("st"), l.new("stn"), l.new("ste")
    diff_end = l.new("dif")
    top = l.new("top")

    lines = [
        # ВАЖНО: пререквизит lab5 смотрит '.globl solution' ровно в lines[0],
        # а load_student_solution делает .strip() только по краями всего файла,
        # поэтому первая строка обязана быть именно директивой видимости.
        ".globl solution",
        "\t# lab5_daemon: цикл активного ожидания (8 кнопок / 8 светодиодов).",
        "\t# Долгие регистры: s0 = маска кнопок, s1 = ТЕНЬ состояния светодиодов,",
        "\t# s2 = счётчик цикла, s3 = целевая маска, s4 = base таблицы,",
        "\t# s5/s6 = границы n_buttons/n_leds. Выбраны callee-saved (s*), потому что",
        "\t# они переживают вызовы get_button_status/set_led_status/delay -- это",
        "\t# проверено отдельно по прологам хелперов (objdump), а t*/a* затираются.",
        "\t# Решение НИКОГДА не выполняет ret: выход только через exit(0) внутри",
        "\t# delay(), когда система проверки закончит тестирование.",
        "\t.text",
        "solution:",
        f"\tla\ts4, led_table",
        f"\tli\ts1, 0\t\t# все светодиоды выключены (начальное состояние)",
        f"\tli\ts5, {n_buttons}",
        f"\tli\ts6, {n_leds}",
        "",
        f"{top}:",
        "\t# --- 0. задержка в НАЧАЛЕ цикла (прямое требование условия) ---",
        "\t# delay() здесь же является единственной точкой выхода: когда система",
        "\t# проверки завершает тестирование, она снимает флаг, и следующий вызов",
        "\t# delay() завершает процесс через exit(0).",
        "\tjal\tra, delay",
        "",
        "\t# --- 1. читаем состояние ВСЕХ разрешённых кнопок в маску s0 ---",
        "\tli\ts0, 0",
        "\tli\ts2, 0",
        f"{read_l}:",
        f"\tbge\ts2, s5, {read_end}",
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
        "\t# leds пишет только наш поток, поэтому тень надёжна, а каждый лишний",
        "\t# set_led_status стоит мьютекса и форматирования лога -- при 8 диодах",
        "\t# это главный расход на итерацию, поэтому пропускаем совпадающие биты.",
        f"\tbeq\ts3, s1, {diff_end}",
        "\tli\ts2, 0",
        f"{set_l}:",
        f"\tbge\ts2, s6, {set_end}",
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


def _helper_s_usage(jail="/tmp/jail"):
    r = subprocess.run(f"{OBJDUMP} -d {jail}/Led5.o", shell=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    txt = r.stdout.decode()
    out = {}
    for fn in ("get_button_status", "set_led_status", "delay"):
        m = re.search(r"<" + fn + r">:\n(.*?)(?=\n\n|\Z)", txt, re.S)
        if not m:
            out[fn] = None
            continue
        body = m.group(1)
        # сохраняемые в прологе (sd/sw sN) и восстанавливаемые в эпилоге (ld/lw sN)
        saved = set(re.findall(r"^\s*\t(?:sd|sw)\t(s\d+|fp|ra|gp|tp),", body, re.M))
        restored = set(re.findall(r"^\s*\t(?:ld|lw)\t(s\d+|fp|ra|gp|tp),", body, re.M))
        touched = set(re.findall(r"\b(s\d+|fp)\b", body))
        out[fn] = dict(saved=saved, restored=restored, touched=touched,
                       # трогает, но не сохраняет/не восстанавливает -> опасные
                       risky=sorted(t for t in touched
                                    if t not in saved or t not in restored))
    return out


def callee_saved_preserved(jail="/tmp/jail", mine=("s2", "s3", "s4", "s5", "s6")):
    """Вердикт по подсказке условия 'будьте аккуратны с регистрами'.

    Наши долгоживущие значения лежат в s*, поэтому нужно, чтобы каждый хелпер либо
    вообще их не трогал, либо сохранял в прологе и восстанавливал в эпилоге.
    """
    info = _helper_s_usage(jail)
    ok = True
    for fn, d in info.items():
        if d is None:
            print(f"  {fn}: не найден в дампе")
            ok = False
            continue
        bad = [r for r in mine if r in d["risky"]]
        untouched = [r for r in mine if r not in d["touched"]]
        savedok = [r for r in mine if r in d["touched"] and r not in d["risky"]]
        print(f"  {fn}: трогает {sorted(d['touched']) or '[]'}; "
              f"наши {untouched} не трогает вовсе, наши {savedok} "
              f"сохранены/восстановлены; нарушений по нашим регистрам: {bad or 'нет'}")
        ok = ok and not bad
    print(f"  итоговая проверка регистров: {'OK' if ok else 'FAIL'}")
    return ok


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

    # независимый вычислитель: свой разбор приоритетов, без exec
    indep = independent_table(task.task.code, n_buttons, n_leds)
    if indep != table:
        bad = [i for i, (a, b) in enumerate(zip(table, indep)) if a != b]
        print(f"  РАСХОЖДЕНИЕ оракула чекера и независимого вычислителя "
              f"в {len(bad)} масках: {bad[:8]}")
        return 14
    print(f"\n=== таблица истинности ({n_buttons} кнопок -> {n_leds} диодов), "
      f"{1 << n_buttons} строк; подтверждена независимым вычислителем ===")
    for lo in range(0, 1 << n_buttons, 8):
        rows = []
        for bits in range(lo, min(lo + 8, 1 << n_buttons)):
            bs = "".join(str((bits >> i) & 1) for i in reversed(range(n_buttons)))
            ls = "".join(str((table[bits] >> i) & 1) for i in reversed(range(n_leds)))
            rows.append(f"{bs}->{ls}")
        print("  " + "  ".join(rows))
    # сводка по каждому диоду: при каких кнопках горит
    print("\n  сводка (сколько из 256 состояний зажигает каждый диод):")
    for i in range(n_leds):
        on = sum(1 for m in table if (m >> i) & 1)
        print(f"    Y{i}: {on} состояний из {1 << n_buttons}")

    # 2. решение
    src = emit(n_buttons, n_leds, table)
    open(args.out, "w", encoding="utf-8", newline="\n").write(src)
    open("/tmp/solution.s", "w", encoding="utf-8", newline="\n").write(src)
    print(f"\n=== solution.s -> {args.out} ===")
    print(src)

    print("=== статические требования ===")
    if not static_prereq(src):
        return 11
    if not build("/tmp/solution.s"):
        return 12
    print("=== сохранение s-регистров хелперами (подсказка: 'аккуратнее с регистрами') ===")
    if not callee_saved_preserved():
        return 13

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

    total = nfail + fails + sfail + afail + ts_fail
    print(f"\nИТОГ: fail={total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

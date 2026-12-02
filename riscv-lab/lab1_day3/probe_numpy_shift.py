#!/usr/bin/env python3
"""Точная семантика оракула чекера для сдвигов.

Генератор тестов lab1 делает `result = eval(compiled_expr)`, где a2,a3,a4 --
np.int64. Значит ожидаемый ответ = результат numpy-оператора << / >> над
np.int64, НИКАК иначе. Если numpy на каких-то величинах бросает исключение, то
чекер на таком тесте упадёт сам -- и это надо знать до того, как я напишу
`sll`/`sra`: железо может отвечать совсем не то, что numpy.

Здесь -- только numpy, без эмулятора: печатаем значение, тип и исключения по
классам величины сдвига.
"""
import numpy as np

I64MIN, I64MAX = -(2 ** 63), 2 ** 63 - 1
np.seterr(all="ignore")

VALS = [0, 1, -1, 2, -2, 3, I64MAX, I64MIN, 5, -7, 2 ** 31, 2 ** 62,
        1234567890123456789, -8765432109876543210]
CNTS = [0, 1, 2, 7, 31, 32, 33, 62, 63, 64, 65, 66, 100, 127, 128, 129, 1000,
        2 ** 31, 2 ** 32, I64MAX, -1, -2, -3, -32, -33, -64, -65, -100,
        -(2 ** 31), I64MIN]


def one(v, c, nop):
    a, b = np.int64(v), np.int64(c)
    try:
        r = (a << b) if nop == "<<" else (a >> b)
        return ("ok", repr(r), type(r).__name__, getattr(r, "dtype", None))
    except Exception as exc:                    # noqa: BLE001
        return ("raise", f"{type(exc).__name__}: {exc}", "", "")


def classify(c):
    if 0 <= c < 64:
        return "0..63"
    if c == 64:
        return "==64"
    if c > 64:
        return ">64"
    return "<0"


for nop in ("<<", ">>"):
    print(f"\n================ np.int64 {nop} np.int64 ================")
    stats = {}
    for v, c in [(v, c) for v in VALS for c in CNTS]:
        st, val, typ, dt = one(v, c, nop)
        cls = classify(c)
        s = stats.setdefault(cls, {"ok": 0, "raise": 0, "types": set(),
                                   "dts": set(), "ex": None, "vals": set()})
        s[st] = s.get(st, 0) + 1
        s["types"].add(typ)
        if dt is not None:
            s["dts"].add(str(dt))
        if st == "ok":
            s["vals"].add(val)
        if st == "raise" and s["ex"] is None:
            s["ex"] = (v, c, val)
    for cls in ("0..63", "==64", ">64", "<0"):
        s = stats.get(cls)
        if not s:
            continue
        line = (f"  сдвиг {cls:6s}: ok={s.get('ok', 0):3d} raise={s.get('raise', 0):3d} "
                f"типы={sorted(s['types'])} dtype={sorted(s['dts'])}")
        if s["ex"]:
            v, c, msg = s["ex"]
            line += f"\n      первое исключение: {v} {nop} {c} -> {msg}"
        print(line)

print("\n================ конкретные примеры ================")
for v, c in [(1, 63), (1, 64), (1, 65), (-1, 64), (5, 64), (1, -1), (1, -2),
             (2, 64), (2, 65), (I64MAX, 1), (I64MAX, 64), (I64MIN, 64),
             (1, 100), (1, 128), (-1, 100)]:
    for nop in ("<<", ">>"):
        st, val, typ, dt = one(v, c, nop)
        print(f"  np.int64({v}) {nop} np.int64({c}) -> {st:5s} {val!r} "
              f"({typ}{', dtype=' + str(dt) if dt else ''})")

print("\n============ а что делает чистый Python (не numpy) ============")
for v, c in [(1, 64), (1, 65), (-1, 64), (5, 100), (1, -1)]:
    for nop in ("<<", ">>"):
        try:
            r = (v << c) if nop == "<<" else (v >> c)
            print(f"  python {v} {nop} {c} -> {r}")
        except Exception as exc:                # noqa: BLE001
            print(f"  python {v} {nop} {c} -> {type(exc).__name__}: {exc}")

print("\n====== eval той же строки, что делает чекер (env из np.int64) ======")
exprs = ["a2 << a3", "a3 << (a2 | (-a4) << (a2 + ((-a3) & a2)))"]
for e in exprs:
    for v, c, w in [(1, 64, 3), (5, 100, 2), (3, -1, 1), (7, 65, 4)]:
        env = {"a2": np.int64(v), "a3": np.int64(c), "a4": np.int64(w)}
        try:
            r = eval(compile(e, "<string>", "eval"), {"__builtins__": None}, dict(env))
            print(f"  {e!r} с {(v, c, w)} -> {r!r} ({type(r).__name__})")
        except Exception as exc:                # noqa: BLE001
            print(f"  {e!r} с {(v, c, w)} -> {type(exc).__name__}: {exc}")

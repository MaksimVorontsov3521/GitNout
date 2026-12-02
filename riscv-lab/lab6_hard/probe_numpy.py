import numpy as np

print("numpy", np.__version__)
M = np.iinfo(np.int64).min
X = np.iinfo(np.int64).max
with np.errstate(all="ignore"):
    print("1) -np.int64(INT64_MIN)      ->", int(-np.int64(M)), "(ожидание: -9223372036854775808, заворачивается)")
    print("2) np.array(2**63).astype    ->", int(np.array(2 ** 63).astype(np.int64)), "(точное python-int -> wrap)")
    print("3) np.array(X+1 as python)   ->", int(np.array(int(X) + 1).astype(np.int64)))
    a, b, c = np.int64(-1), np.int64(M), np.int64(5)
    expr = "(a | ((-b) ^ c))"
    v = np.array(eval(expr)).astype(np.int64)
    print(f"4) eval {expr!r} при a=-1,b=INT64_MIN,c=5 ->", int(v))
    # независимая 64-битная семантика
    M64 = (1 << 64) - 1

    def s64(x):
        x &= M64
        return x - (1 << 64) if x >> 63 else x
    manual = s64(int(a) | (s64(-int(b)) ^ int(c)))
    print("5) моя s64-семантика на тех же данных ->", manual, "->", "СОВПАЛО" if manual == int(v) else "РАСХОЖДЕНИЕ")
    print("6) s64 от python-int побитовых с отрицательными:",
          s64((-1) | (((-(2 ** 63)) ^ 5))))
    print("   numpy на том же: ", int(np.array((-1) | (((-(2 ** 63)) ^ 5))
                                                ).astype(np.int64)))
    print("7) np.int64(-1) | np.int64(X) ->", int(np.int64(-1) | np.int64(X)),
          "| s64 python        ->", s64(-1 | X))

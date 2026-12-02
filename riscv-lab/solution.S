.globl solution
solution:
    sub  t0, a2, a4      # t0 = a2 - a4
    or   t0, a2, t0      # t0 = a2 | (a2 - a4)
    mul  t0, t0, a3      # t0 = (a2 | (a2 - a4)) * a3
    and  t0, t0, a4      # t0 = (...) & a4
    or   a0, a4, t0      # a0 = a4 | (...)   <- результат
    ret
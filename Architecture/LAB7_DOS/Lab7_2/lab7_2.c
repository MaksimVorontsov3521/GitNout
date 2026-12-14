/* Лабораторная работа 7, задание 2 (A7.txt, строка 30).
   Получить в FPU нечисло (NaN) и показать его.
   0.0 / 0.0 - недействительная операция; ответ FPU по умолчанию -
   "real indefinite", тихий NaN. 80-битный образ переменной long double
   есть слепок регистра ST(0), в котором это значение и родилось.
   Сборка: tcc -B -ms -v -nd:\build lab7_2.c  ->  lab7_2.EXE */

#include <stdio.h>

#ifndef NOWAIT
#include <conio.h>
#endif

/* печать n байтов образа в машинном порядке (младший первым) */
static void pbytes(const char *lbl, const void *p, int n)
{
    const unsigned char *b = (const unsigned char *) p;
    int i;
    printf("%s", lbl);
    for (i = 0; i < n; i++) printf("%02X ", b[i]);
    printf("\n");
}

/* разбор 80-битного (ВВ) образа по полям: знак, порядок, явный бит J,
   quiet-бит Q, остальные разряды мантиссы - и класс числа */
static void dec_ext(const char *lbl, const void *p)
{
    const unsigned char *b = (const unsigned char *) p;
    unsigned exp = ((unsigned) (b[9] & 0x7F) << 8) | b[8];
    int jbit = (b[7] >> 7) & 1;
    int qbit = (b[7] >> 6) & 1;
    int low = 0;
    int i;
    for (i = 0; i <= 6; i++) if (b[i]) low = 1;
    printf("%ssign=%d exp=%04Xh J=%d Q=%d mantissa=", lbl, b[9] >> 7, exp, jbit, qbit);
    for (i = 6; i >= 0; i--) printf("%02X", b[i]);
    printf("  -> ");
    if (exp == 0x7FFF) {
        if (jbit && !qbit && !low) printf("INFINITY\n");
        else if (qbit) printf("QNaN\n");
        else printf("SNaN\n");
    }
    else if (exp == 0) printf(low ? "DENORMAL\n" : "ZERO\n");
    else printf("NORMAL\n");
}

int main(void)
{
    volatile double z = 0.0;
    volatile double q = z / z;                /* FDIV 0.0/0.0 - особый случай I */
    volatile long double e = (long double) q; /* слепок регистра ST(0), 80 бит */

    printf("--- 2) NaN IN THE FPU: 0.0 / 0.0 ---\n");
    pbytes("  DV (double, 8 byte)  : ", (const void *) &q, 8);
    pbytes("  VV (ST(0), 10 byte)  : ", (const void *) &e, 10);
    dec_ext("  VV decode          : ", (const void *) &e);
    printf("  printf %%f of it     : %f\n", q);
#ifndef NOWAIT
    printf("\n>>> Press Enter to continue... ");
    while (getch() != 13) {}
#endif
    return 0;
}

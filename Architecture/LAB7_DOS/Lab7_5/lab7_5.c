/* Лабораторная работа 7, задание 5 (A7.txt, строки 37-38).
   Механизм перевода числа 16.02 в форматы ПЗ КВ/ДВ/ВВ: двоичные разряды
   (целая часть делением на 2, дробная умножением на 2), нормализация,
   смещение порядка, поле мантиссы с округлением, сборка слова и сверка с
   тем, что положило в память число. Весь расчёт ведётся побитовыми
   строками - 64-разрядная арифметика для 80-битного ВВ не нужна.
   Сборка: tcc -B -ms -v -nd:\build lab7_5.c -> lab7_5.EXE */

#include <stdio.h>
#include <string.h>

#ifndef NOWAIT
#include <conio.h>
#endif

#define NFRAC 90                      /* дробных битов считаем с запасом */

static char sb[8 + NFRAC];            /* биты мантиссы: sb[0] - старшая 1 */
static int nwhole;                    /* битов в целой части (у 16 - пять) */
static int head, per;                 /* головка и период дробной части */

static void wait_enter(void)
{
#ifndef NOWAIT
    printf("\n>>> Press Enter to continue... ");
    while (getch() != 13) {}
    printf("\n");
#endif
}

/* 16.02 = 801/50 = 16 + 1/50. Целая часть - делением на 2, дробная -
   умножением на 2: остаток r/50 удваивается, целая часть продукта и есть
   очередной бит; первый повтор остатка обнажает период. */
static void gen_bits(void)
{
    unsigned n = 16u;
    char w[16];
    int seen[50];
    int i, k, r = 1, prod, bit, found = 0;

    for (i = 0; i < 50; i++) seen[i] = 0;
    i = 0;
    while (n > 0u) { w[i++] = (char) ('0' + (int) (n % 2u)); n /= 2u; }
    nwhole = i;                       /* 5: 16 = 10000b */
    sb[0] = '1';
    for (k = 1; k < nwhole; k++) sb[k] = w[nwhole - 1 - k];
    for (i = 0; i < NFRAC; i++) {
        prod = r * 2;
        bit = (prod >= 50);
        sb[nwhole + i] = (char) ('0' + bit);
        r = prod - bit * 50;
        if (!found && r != 0) {
            if (seen[r]) { head = seen[r]; per = (i + 1) - seen[r]; found = 1; }
            else seen[r] = i + 1;
        }
    }
}

static void pbits(const char *s, int n)
{
    int i;
    for (i = 0; i < n; i++) putchar(s[i]);
}

static void phexbits(const char *s, int n)
{
    static const char hx[] = "0123456789ABCDEF";
    int i, v, pos = 0, rem = n % 4;
    if (rem) {
        v = 0;
        for (i = 0; i < rem; i++) v = v * 2 + (s[i] - '0');
        putchar(hx[v]);
        pos = rem;
    }
    while (pos < n) {
        v = 0;
        for (i = 0; i < 4; i++) v = v * 2 + (s[pos + i] - '0');
        putchar(hx[v]);
        pos += 4;
    }
}

static void put_bits(char *dst, unsigned v, int n)
{
    int i;
    for (i = 0; i < n; i++) dst[i] = (char) ('0' + (int) ((v >> (n - 1 - i)) & 1u));
}

/* поле мантиссы: n бит из sb начиная с s0, округление G/R/S к ближайшему
   чётному. *pinc - был прирост; возврат 1 - перенос за поле (тогда E+1). */
static int round_field(int s0, int n, char *out, int *pg, int *pr, int *ps, int *pinc)
{
    int i, inc;
    for (i = 0; i < n; i++) out[i] = sb[s0 + i];
    out[n] = '\0';
    *pg = sb[s0 + n] - '0';
    *pr = sb[s0 + n + 1] - '0';
    *ps = 0;
    for (i = s0 + n + 2; i < nwhole + NFRAC; i++)
        if (sb[i] == '1') { *ps = 1; break; }
    inc = (*pg == 1 && (*pr == 1 || *ps == 1 || out[n - 1] == '1'));
    *pinc = inc;
    if (!inc) return 0;
    for (i = n - 1; i >= 0; i--) {
        if (out[i] == '0') { out[i] = '1'; return 0; }
        out[i] = '0';
    }
    return 1;
}

/* сборка байтов в порядке памяти (младший байт первым) */
static void bits_to_bytes(const char *bits, int n, unsigned char *b)
{
    int i, nb = n / 8;
    for (i = 0; i < nb; i++) b[i] = 0;
    for (i = 0; i < n; i++)
        if (bits[i] == '1') b[nb - 1 - (i >> 3)] |= (unsigned char) (0x80u >> (i & 7));
}

static void pbytes(const unsigned char *b, int n)
{
    int i;
    for (i = 0; i < n; i++) printf("%02X ", b[i]);
}

static int same(const unsigned char *a, const unsigned char *b, int n)
{
    int i;
    for (i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    return 1;
}

int main(void)
{
    char mkv[24], mdv[53], mvv[65];
    char wkv[33], wdv[65], wvv[81], eb[16];
    unsigned char bkv[4], bdv[8], bvv[10];
    unsigned char mk[10];
    float cf;
    double cd;
    long double cl;
    int e_kv, e_dv, e_vv, expo, g, r_, s, inc, ovf;

    gen_bits();
    expo = nwhole - 1;                /* точка влево на 4: 16.02 = 1.x * 2^4 */
    e_kv = expo + 127;
    e_dv = expo + 1023;
    e_vv = expo + 16383;

    printf("--- 5) MECHANISM: 16.02 INTO FLOATING POINT ---\n");
    printf("  16.02 = 1602/100 = 801/50 = 16 + 1/50\n\n");

    printf("  1a) whole part 16, division by 2:\n");
    {
        unsigned n = 16u;
        while (n > 0u) {
            printf("      %2u / 2 = %2u, remainder %u\n", n, n / 2u, n % 2u);
            n /= 2u;
        }
        printf("      remainders bottom-up: 16 = 10000b\n");
    }
    wait_enter();

    printf("  1b) fraction 1/50, multiplication by 2:\n");
    {
        int rr = 1, i, prod, bit;
        for (i = 1; i <= head + per; i++) {
            prod = rr * 2;
            bit = (prod >= 50);
            printf("      %2d: %2d/50 x 2 = %3d/50 -> bit %d, remainder %2d/50\n",
                   i, rr, prod, bit, prod - bit * 50);
            rr = prod - bit * 50;
        }
        printf("      remainder %d/50 repeats (it was after step %d):\n", rr, head);
        printf("      head %d bit, period %d bits\n", head, per);
    }
    printf("  0.02 = 0.");
    pbits(&sb[nwhole], head);
    putchar('(');
    pbits(&sb[nwhole + head], per);
    printf(")...b  ->  infinite periodic fraction\n");
    printf("  16.02 = ");
    pbits(sb, nwhole);
    putchar('.');
    pbits(&sb[nwhole], 40);
    printf("...b\n");
    wait_enter();

    printf("\n  2) normalization: point %d places left\n", expo);
    printf("     16.02 = 1.");
    pbits(&sb[1], 40);
    printf("... x 2^%d\n", expo);
    printf("     S = 0, true exponent e = %d, E = e + bias:\n", expo);
    put_bits(eb, (unsigned) e_kv, 8);  eb[8]  = '\0';
    printf("       KV: %d + 127   = %5d = %s = %Xh\n", expo, e_kv, eb, e_kv);
    put_bits(eb, (unsigned) e_dv, 11); eb[11] = '\0';
    printf("       DV: %d + 1023  = %5d = %s = %Xh\n", expo, e_dv, eb, e_dv);
    put_bits(eb, (unsigned) e_vv, 15); eb[15] = '\0';
    printf("       VV: %d + 16383 = %5d = %s = %Xh\n", expo, e_vv, eb, e_vv);
    wait_enter();

    printf("\n  3) mantissa fields, rounding to nearest even (RC = 00)\n");
    ovf = round_field(1, 23, mkv, &g, &r_, &s, &inc);
    if (ovf) { e_kv++; }
    printf("     KV: 23 bits after the implicit 1\n");
    printf("       raw     : "); pbits(&sb[1], 23);
    printf("  G=%d R=%d S=%d -> %s\n", g, r_, s, inc ? "+1" : "keep");
    printf("       rounded : "); pbits(mkv, 23);
    printf(" = "); phexbits(mkv, 23); printf("h\n");
    ovf = round_field(1, 52, mdv, &g, &r_, &s, &inc);
    if (ovf) { e_dv++; }
    printf("     DV: 52 bits after the implicit 1\n");
    printf("       raw     : "); pbits(&sb[1], 52);
    printf("  G=%d R=%d S=%d -> %s\n", g, r_, s, inc ? "+1" : "keep");
    printf("       rounded : "); pbits(mdv, 52);
    printf(" = "); phexbits(mdv, 52); printf("h\n");
    ovf = round_field(0, 64, mvv, &g, &r_, &s, &inc);
    if (ovf) { e_vv++; }
    printf("     VV: 64 bits, the leading 1 is explicit (J)\n");
    printf("       raw     : "); pbits(sb, 64);
    printf("  G=%d R=%d S=%d -> %s\n", g, r_, s, inc ? "+1" : "keep");
    printf("       rounded : "); pbits(mvv, 64);
    printf(" = "); phexbits(mvv, 64); printf("h\n");

    printf("\n  4) assembled words: S | E | M\n");
    wkv[0] = '0'; put_bits(wkv + 1, (unsigned) e_kv, 8);
    memcpy(wkv + 9, mkv, 23); wkv[32] = '\0';
    printf("     KV: "); pbits(wkv, 1); putchar(' '); pbits(wkv + 1, 8);
    putchar(' '); pbits(wkv + 9, 23);
    printf("\n         word = "); phexbits(wkv, 32); printf("h\n         bytes = ");
    bits_to_bytes(wkv, 32, bkv); pbytes(bkv, 4); printf("\n");
    wdv[0] = '0'; put_bits(wdv + 1, (unsigned) e_dv, 11);
    memcpy(wdv + 12, mdv, 52); wdv[64] = '\0';
    printf("     DV: "); pbits(wdv, 1); putchar(' '); pbits(wdv + 1, 11);
    putchar(' '); pbits(wdv + 12, 52);
    printf("\n         word = "); phexbits(wdv, 64); printf("h\n         bytes = ");
    bits_to_bytes(wdv, 64, bdv); pbytes(bdv, 8); printf("\n");
    wvv[0] = '0'; put_bits(wvv + 1, (unsigned) e_vv, 15);
    memcpy(wvv + 16, mvv, 64); wvv[80] = '\0';
    printf("     VV: "); pbits(wvv, 1); putchar(' '); pbits(wvv + 1, 15);
    putchar(' '); pbits(wvv + 16, 64);
    printf("\n         word = "); phexbits(wvv, 80); printf("h\n         bytes = ");
    bits_to_bytes(wvv, 80, bvv); pbytes(bvv, 10); printf("\n");
    wait_enter();

    printf("\n  5) check against the compiler's own images\n");
    cf = 16.02f;
    memcpy(mk, &cf, 4);
    printf("     float       : "); pbytes(bkv, 4);
    printf("| memory "); pbytes(mk, 4);
    printf("-> %s\n", same(bkv, mk, 4) ? "OK" : "DIFFER");
    cd = 16.02;
    memcpy(mk, &cd, 8);
    printf("     double      : "); pbytes(bdv, 8);
    printf("| memory "); pbytes(mk, 8);
    printf("-> %s\n", same(bdv, mk, 8) ? "OK" : "DIFFER");
    cl = 16.02;
    memcpy(mk, &cl, 10);
    printf("     long double : "); pbytes(bvv, 10);
    printf("| memory "); pbytes(mk, 10);
    printf("-> %s\n", same(bvv, mk, 10) ? "OK" : "DIFFER");
    printf("     printf: float %%.8f = %.8f\n", cf);
    printf("             double %%.8lf = %.8lf\n", cd);
#ifndef NOWAIT
    printf("\n>>> Press any key to finish... ");
    getch();
#endif
    return 0;
}

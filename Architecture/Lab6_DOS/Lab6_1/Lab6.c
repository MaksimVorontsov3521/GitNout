#include <stdio.h>
#include <dos.h>
#include <conio.h>


unsigned memA    = 0x1234;
unsigned memB    = 0x0007;
unsigned memSum  = 0;
unsigned memProd = 0;


unsigned regIn1  = 0x00A5;
unsigned regIn2  = 0x001C;
unsigned regSum  = 0;
unsigned gotAX   = 0, gotBX = 0;


int      hits        = 0;
unsigned flagsBefore = 0;
unsigned flagsAfter  = 0;
unsigned ivtOldOfs = 0, ivtOldSeg = 0;
unsigned ivtNewOfs = 0, ivtNewSeg = 0;
unsigned ivtResOfs = 0, ivtResSeg = 0;

void interrupt (*old_f0)();


static unsigned rdw(unsigned seg, unsigned ofs)
{
    unsigned r;
    asm push ds
    asm mov  ax, seg
    asm mov  ds, ax
    asm mov  bx, ofs
    asm mov  ax, word ptr [bx]
    asm mov  r, ax
    asm pop  ds
    return r;
}

static void wrw(unsigned seg, unsigned ofs, unsigned v)
{
    asm push ds
    asm mov  ax, seg
    asm mov  ds, ax
    asm mov  bx, ofs
    asm mov  ax, v
    asm mov  word ptr [bx], ax
    asm pop  ds
}


void interrupt isr_f0(unsigned bp, unsigned di, unsigned si,
                      unsigned ds, unsigned es, unsigned dx,
                      unsigned cx, unsigned bx, unsigned ax)
{
    hits++;

    gotAX = ax;
    gotBX = bx;

    memSum  = memA + memB;
    memProd = memA * memB;

    regSum  = ax + bx;
}

static void wait_enter(void)
{
#ifdef NOWAIT
    return;
#else
    int c;
    printf("\n--- Press Enter to Continue ---");
    do { c = getch(); } while (c != 13);
    printf("\n");
#endif
}

void main(void)
{
    clrscr();

    old_f0    = getvect(0xF0);
    ivtOldOfs = rdw(0, 0xF0 * 4);
    ivtOldSeg = rdw(0, 0xF0 * 4 + 2);

    disable();
    setvect(0xF0, isr_f0);
    enable();
    ivtNewOfs = rdw(0, 0xF0 * 4);
    ivtNewSeg = rdw(0, 0xF0 * 4 + 2);

    printf("IVT[0F0] before install : %04X:%04X\n", ivtOldSeg, ivtOldOfs);
    printf("IVT[0F0] after  install : %04X:%04X\n", ivtNewSeg, ivtNewOfs);

    asm pushf
    asm pop  ax
    asm mov  flagsBefore, ax

    geninterrupt(0xF0);

    asm pushf
    asm pop  ax
    asm mov  flagsAfter, ax

    asm push ax
    asm push bx
    asm mov  ax, regIn1
    asm mov  bx, regIn2
    asm int  0F0h
    asm pop  bx
    asm pop  ax

    disable();
    setvect(0xF0, old_f0);
    enable();
    ivtResOfs = rdw(0, 0xF0 * 4);
    ivtResSeg = rdw(0, 0xF0 * 4 + 2);

    puts("");
    puts("--- 1) PP ---");
    printf("entries into the handler : %d\n", hits);
    printf("A=%04X B=%04X -> SUM=%04X PROD=%04X\n",
           memA, memB, memSum, memProd);
    printf("AX=%04X BX=%04X -> SUM=%04X\n",
           regIn1, regIn2, regSum);
    printf("read by handler  : AX=%04X BX=%04X\n", gotAX, gotBX);

    wait_enter();
    puts("");
    puts("--- 2) FLAGS ---");
    printf("FLAGS before INT  = %04X\n", flagsBefore);
    printf("FLAGS after return= %04X\n", flagsAfter);

    wait_enter();
    puts("");
    puts("--- 3) RESTORE ---");
    printf("IVT[0F0] restored : %04X:%04X\n", ivtResSeg, ivtResOfs);

    puts("");
    puts("Press any key...");
#ifndef NOWAIT
    getch();
#endif
}

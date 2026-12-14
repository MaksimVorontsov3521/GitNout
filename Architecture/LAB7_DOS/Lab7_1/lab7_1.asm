; Лабораторная работа 7, задание 1 (A7.txt, строки 26-29).
; Ввести в диалоге три числа, загрузить их в регистры FPU, просуммировать,
; вывести результат. Дополнительно - чем заканчивается ограниченная
; разрядная сетка мантиссы (опыт при PC=24 и PC=64).
; Сборка: tasm /zi /dNOWAIT ..\lab7_1.asm  +  tlink /v /t lab7_1  ->  lab7_1.COM

.286
.MODEL TINY

.CODE
ORG 100h                        ; COM: PSP занимает 00h..0FFh

ShowS MACRO msg                 ; печать строки, завершённой '$'
        lea  dx, msg
        mov  ah, 09h
        int  21h
        ENDM

START:
        finit
        ShowS MsgHead

IFDEF NOWAIT                    ; /dNOWAIT: автопрогон, строка из файла
        lea  dx, FName
        mov  ax, 3D00h          ; открыть d:\in.txt для чтения
        int  21h
        jc   L_useDefault
        mov  bx, ax
        lea  dx, Line + 2
        mov  ah, 3Fh
        mov  cx, 80
        int  21h
        mov  byte ptr Line + 1, al      ; фактическая длина строки
        mov  ah, 3Eh
        int  21h                        ; закрыть файл
        mov  byte ptr Line, 80
        jmp  L_close_line
L_useDefault:                           ; файла нет - встроенная демо-строка
        lea  si, DefLine
        lea  di, Line + 2
        mov  cx, DefLen
        rep  movsb
        mov  byte ptr Line, 80
        mov  byte ptr Line + 1, DefLen
ELSE
        ShowS MsgPrompt
        mov  byte ptr Line, 80
        mov  byte ptr Line + 1, 0
        lea  dx, Line
        mov  ah, 0Ah
        int  21h
ENDIF

L_close_line:
        lea  si, Line + 2
        mov  al, Line + 1
        mov  ah, 0
        add  si, ax
        mov  byte ptr [si], 0   ; терминатор строки
        mov  EndPtr, si
        lea  si, Line + 2

        ; --- разбор трёх чисел: каждое уходит в память (80 бит) и печатается
        call ParseNum
        fstp tbyte ptr NumA
        ShowS MsgA
        fld  tbyte ptr NumA
        call Pfloat
        call ParseNum
        fstp tbyte ptr NumB
        ShowS MsgB
        fld  tbyte ptr NumB
        call Pfloat
        call ParseNum
        fstp tbyte ptr NumC
        ShowS MsgC
        fld  tbyte ptr NumC
        call Pfloat

        ; --- три числа лежат в трёх регистрах FPU одновременно (стек),
        ;     сумма получается двумя FADDP со всплытием
        finit
        fld  tbyte ptr NumA
        fld  tbyte ptr NumB
        fld  tbyte ptr NumC
        fstsw SWv
        ShowS MsgSw
        mov  ax, SWv
        call Phex16
        ShowS MsgTop
        mov  ax, SWv
        mov  cl, 11
        shr  ax, cl
        and  al, 7
        mov  dl, al
        call Pnib
        ShowS MsgCr
        faddp                   ; ST(1) = ST(1) + ST(0), pop
        faddp                   ; ST(1) = ST(1) + ST(0), pop -> сумма в ST(0)
        ShowS MsgSum
        call Pfloat
        ShowS MsgCr

        ; --- ограниченность разрядной сетки мантиссы
        ShowS MsgHead2
        mov  word ptr CWt, 007Fh        ; PC=00 (24 бита), маски все включены
        call MantPC
        mov  word ptr CWt, 037Fh        ; PC=11 (64 бита)
        call MantPC

IFNDEF NOWAIT
        ShowS MsgPause
        mov  ah, 00h
        int  16h
ENDIF
        mov  ax, 4C00h
        int  21h

; ---------------------------------------------------------------------------
; MantPC: задать PC из CWt и показать потерю младших разрядов мантиссы.
; ---------------------------------------------------------------------------
MantPC PROC
        fldcw CWt
        ShowS MsgCwLbl
        mov  ax, CWt
        call Phex16
        ShowS MsgCr
        fild dword ptr Ten8             ; 1.0e8 как целое, точно
        fld1
        faddp
        fild dword ptr Ten8
        fsubp                           ; (1.0e8 + 1.0) - 1.0e8
        ShowS MsgM1
        call Pfloat
        ShowS MsgCr
        fild dword ptr Ten8
        fild word ptr OneI
        fild word ptr CentI
        fdivp                           ; 1/100 = 0.01
        faddp
        fild dword ptr Ten8
        fsubp                           ; (1.0e8 + 0.01) - 1.0e8
        ShowS MsgM2
        call Pfloat
        ShowS MsgCr
        ret
MantPC ENDP

; ---------------------------------------------------------------------------
; ParseNum: разобрать очередное число из строки [SI)..EndPtr).
; Результат в ST(0); SI остаётся за разобранным числом.
; ---------------------------------------------------------------------------
ParseNum PROC
        mov  word ptr SignFlag, 0
        mov  word ptr IntP, 0
        mov  word ptr Frac, 0
        mov  word ptr Scale, 1
L_pn_skip:
        cmp  si, EndPtr
        jb   L_pn_go
        jmp  near ptr L_pn_build        ; строка кончилась - собирать что есть
L_pn_go:
        mov  al, [si]
        cmp  al, 20h
        je   L_pn_adv
        cmp  al, 09h
        je   L_pn_adv
        cmp  al, 0Dh
        je   L_pn_adv
        cmp  al, 0Ah
        je   L_pn_adv
        jmp  L_pn_sign
L_pn_adv:
        inc  si
        jmp  L_pn_skip
L_pn_sign:
        cmp  al, 2Dh                    ; "-"
        jne  L_pn_plus
        mov  word ptr SignFlag, 1
        inc  si
        jmp  L_pn_int
L_pn_plus:
        cmp  al, 2Bh                    ; "+"
        jne  L_pn_int
        inc  si
L_pn_int:
        cmp  si, EndPtr
        jb   L_pn_go_i
        jmp  near ptr L_pn_dot
L_pn_go_i:
        mov  al, [si]
        cmp  al, 30h
        jb   L_pn_dot
        cmp  al, 39h
        ja   L_pn_dot
        and  al, 0Fh
        mov  bx, ax
        mov  bh, 0
        mov  ax, word ptr IntP
        mov  cx, 10
        mul  cx
        add  ax, bx
        mov  word ptr IntP, ax
        inc  si
        jmp  L_pn_int
L_pn_dot:
        cmp  al, 2Eh                    ; "."
        jne  L_pn_build
        inc  si
L_pn_frac:
        cmp  si, EndPtr
        jb   L_pn_go_f
        jmp  near ptr L_pn_build
L_pn_go_f:
        mov  al, [si]
        cmp  al, 30h
        jb   L_pn_build
        cmp  al, 39h
        ja   L_pn_build
        and  al, 0Fh
        mov  bx, ax
        mov  bh, 0
        mov  ax, word ptr Frac
        cmp  ax, 6553
        ja   L_pn_fskip                 ; не переполнять 16 бит
        mov  cx, 10
        mul  cx
        add  ax, bx
        mov  word ptr Frac, ax
        mov  ax, word ptr Scale
        cmp  ax, 6553
        ja   L_pn_fskip
        mov  cx, 10
        mul  cx
        mov  word ptr Scale, ax
L_pn_fskip:
        inc  si
        jmp  L_pn_frac
L_pn_build:
        fild word ptr Frac              ; дробная часть
        fild word ptr Scale             ; 10^n
        fdivp                           ; Frac / Scale
        fild word ptr IntP
        faddp                           ; целая + дробная
        cmp  word ptr SignFlag, 0
        je   L_pn_ret
        fchs
L_pn_ret:
        ret
ParseNum ENDP

; ---------------------------------------------------------------------------
; Pfloat: печать ST(0) как Z.DDDDDDDD (8 дробных цифр).
; Умножение на 10^8 целиком в FPU, печать - целочисленная.
; Ограничение: |x| должно быть меньше 2^31 / 10^8 = 21.47
; ---------------------------------------------------------------------------
Pfloat PROC
        push si                         ; SI - курсор строки, ParseNum продолжит после
        fild dword ptr Ten8
        fmulp                           ; ST(1)*ST(0) -> ST(0), pop
        fistp dword ptr MIC             ; округлённое целое
        mov  ax, word ptr MIC
        mov  dx, word ptr MIC + 2
        test dx, 8000h
        jz   L_pf_pos
        mov  dl, 2Dh                    ; '-'
        mov  ah, 02h
        int  21h
        mov  ax, word ptr MIC
        mov  dx, word ptr MIC + 2
        not  ax
        not  dx
        add  ax, 1
        adc  dx, 0
L_pf_pos:
        mov  word ptr MIC, ax           ; абсолютная величина - в память
        mov  word ptr MIC + 2, dx
        lea  di, DigBuf + 11
        mov  si, 10
        mov  bx, 0                      ; число цифр
L_pf_div:
        mov  ax, word ptr MIC           ; актуальное делимое (со 2-го круга)
        mov  dx, word ptr MIC + 2
        mov  cx, ax                     ; низшее слово делимого
        mov  ax, dx
        xor  dx, dx
        div  si                         ; AX = старшая часть частного
        xchg ax, cx                     ; CX = старшая часть, AX = низшее слово
        div  si                         ; AX = младшая часть, DX = цифра
        mov  word ptr MIC, ax
        mov  word ptr MIC + 2, cx
        add  dl, 30h
        dec  di
        mov  [di], dl
        inc  bx
        cmp  word ptr MIC + 2, 0
        jne  L_pf_div
        cmp  word ptr MIC, 0
        jne  L_pf_div
L_pf_pad:
        cmp  bx, 9
        jae  L_pf_pr
        dec  di
        mov  byte ptr [di], 30h
        inc  bx
        jmp  L_pf_pad
L_pf_pr:
        mov  si, bx
        sub  si, 8                      ; цифр в целой части
        jns  L_pf_int
        xor  si, si
L_pf_int:
        or   si, si
        jz   L_pf_dot
        mov  dl, [di]
        mov  ah, 02h
        int  21h
        inc  di
        dec  si
        jmp  L_pf_int
L_pf_dot:
        mov  dl, 2Eh                    ; '.'
        mov  ah, 02h
        int  21h
        mov  cx, 8
L_pf_fr:
        mov  dl, [di]
        mov  ah, 02h
        int  21h
        inc  di
        loop L_pf_fr
        pop  si
        ret
Pfloat ENDP

Phex16 PROC                             ; AX -> 4 шестнадцатеричные цифры
        push ax bx cx dx
        mov  cx, 4
L_ph_loop:
        rol  ax, 4
        push ax
        mov  dl, al
        and  dl, 0Fh
        call Pnib
        pop  ax
        dec  cx
        jnz  L_ph_loop
        pop  dx cx bx ax
        ret
Phex16 ENDP

Pnib PROC                               ; DL -> печать младшего ниббла
        and  dl, 0Fh
        add  dl, 30h
        cmp  dl, 39h
        jbe  L_nib_ok
        add  dl, 7
L_nib_ok:
        mov  ah, 02h
        int  21h
        ret
Pnib ENDP

; ---------------------------------------------------------------------------
; данные (TINY: после кода)
; ---------------------------------------------------------------------------
NumA      DB  10 DUP(?)         ; три числа в 80-битном виде (ВВ)
NumB      DB  10 DUP(?)
NumC      DB  10 DUP(?)
SignFlag  DW  ?
IntP      DW  ?                 ; целая часть разбора
Frac      DW  ?                 ; числитель дробной части
Scale     DW  ?                 ; знаменатель 10^n
SWv       DW  ?                 ; слово состояния
CWt       DW  ?                 ; слово управления для FLDCW
MIC       DD  ?                 ; Pfloat: значение * 10^8
DigBuf    DB  12 DUP(?)
Ten8      DD  100000000         ; 10^8 (целое; плавающих констант в TASM нет)
OneI      DW  1
CentI     DW  100
Line      DB  84 DUP(?)         ; буфер int 21h/0Ah
EndPtr    DW  ?
DefLen    EQU 16
DefLine   DB  16h, 2Eh, 30h, 32h, 20h, 33h, 2Eh, 35h, 20h, 2Dh, 30h, 2Eh, 31h, 32h, 35h, 0Dh
FName     DB  64h, 3Ah, 5Ch, 69h, 6Eh, 2Eh, 74h, 78h, 74h, 0    ; 'd:\in.txt'

MsgHead   DB  '--- 1) THREE NUMBERS INTO FPU, SUM ---',13,10,'$'
MsgPrompt DB  '  enter three numbers separated by spaces: ','$'
MsgA      DB  '  A = ','$'
MsgB      DB  13,10,'  B = ','$'
MsgC      DB  13,10,'  C = ','$'
MsgSw     DB  13,10,'  SW after three FLD = ','$'
MsgTop    DB  'h   TOP = ','$'
MsgSum    DB  '  A + B + C = ','$'
MsgHead2  DB  13,10,'--- 2) MANTISSA WIDTH LIMIT ---',13,10,'$'
MsgCwLbl  DB  '  CW = ','$'
MsgM1     DB  '    (1.0e8 + 1.00) - 1.0e8 = ','$'
MsgM2     DB  '    (1.0e8 + 0.01) - 1.0e8 = ','$'
MsgCr     DB  13,10,'$'
MsgPause  DB  13,10,'>>> Press any key to finish... ','$'

END START

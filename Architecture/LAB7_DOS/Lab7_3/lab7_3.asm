; Лабораторная работа 7, задание 3 (A7.txt, строки 31-32).
; Прочитать и проанализировать регистры FPU: слово управления (CW)
; и слово состояния (SW). Значения снимаются командами FSTCW/FSTSW
; и разбираются по полям; те же числа видны в TD в окне FPU-registers.
; Сборка: tasm /zi /dNOWAIT ..\lab7_3.asm + tlink /v /t lab7_3 -> lab7_3.COM

.286
.MODEL TINY

.CODE
ORG 100h

ShowS MACRO msg
        lea  dx, msg
        mov  ah, 09h
        int  21h
        ENDM

START:
        finit
        ShowS MsgHead
        ShowS MsgLegend

        ; --- слово управления после FINIT: маска, PC, RC, IC ---
        fstcw CWv
        ShowS MsgCw
        mov  ax, CWv
        call Phex16
        ShowS MsgMasks
        mov  al, byte ptr CWv
        and  al, 3Fh                    ; биты 5..0 - маски исключений
        call Phex8
        ShowS MsgPc
        mov  ax, CWv
        mov  cl, 8
        shr  ax, cl
        and  al, 3                      ; биты 9..8 - разрядность мантиссы
        mov  dl, al
        call Pnib
        ShowS MsgRc
        mov  ax, CWv
        mov  cl, 10
        shr  ax, cl
        and  al, 3                      ; биты 11..10 - способ округления
        mov  dl, al
        call Pnib
        ShowS MsgIc
        mov  ax, CWv
        mov  cl, 12
        shr  ax, cl
        and  al, 1                      ; бит 12 - управление бесконечностями
        mov  dl, al
        call Pnib
        ShowS MsgCr

        ; --- слово состояния: нулевое, затем в работе ---
        fstsw SWv
        ShowS MsgSw0
        call PrintSW

        ShowS MsgSw1                    ; вершина указателя стека
        fld1
        fild word ptr Two
        fild word ptr Three
        fstsw SWv
        call PrintSW

        faddp                           ; две поправки: 6.0 остаётся в ST(0)
        faddp
        fstsw SWv
        ShowS MsgSw2
        call PrintSW

        finit
        fld1
        fild word ptr Three
        fdivp                           ; 1.0/3.0 - неточный результат
        fstsw SWv
        ShowS MsgSw3
        call PrintSW

        fclex                           ; сброс флагов исключений
        fstsw SWv
        ShowS MsgSw4
        call PrintSW

IFNDEF NOWAIT
        ShowS MsgPause
        mov  ah, 00h
        int  16h
ENDIF
        mov  ax, 4C00h
        int  21h

; ---------------------------------------------------------------------------
; PrintSW: SWv -> 'XXXXh  TOP=N  флаги bits 0..7'
; ---------------------------------------------------------------------------
PrintSW PROC
        mov  ax, SWv
        call Phex16
        ShowS MsgTop
        mov  ax, SWv
        mov  cl, 11
        shr  ax, cl
        and  al, 7                      ; биты 13..11 - указатель вершины
        mov  dl, al
        call Pnib
        ShowS MsgTwoSp
        mov  bx, SWv
        xor  cx, cx
L_fl:   mov  dl, '0'
        shr  bx, 1
        jnc  L_fl1
        mov  dl, '1'
L_fl1:  mov  ah, 02h
        int  21h
        inc  cx
        cmp  cx, 8
        jae  L_fl2
        mov  dl, ' '
        mov  ah, 02h
        int  21h
        jmp  L_fl
L_fl2:  ShowS MsgCr
        ret
PrintSW ENDP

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

Phex8 PROC                              ; AL -> 2 шестнадцатеричные цифры
        push ax bx cx dx
        mov  bl, al
        shr  al, 4
        mov  dl, al
        call Pnib
        mov  dl, bl
        call Pnib
        pop  dx cx bx ax
        ret
Phex8 ENDP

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

CWv     DW  ?
SWv     DW  ?
Two     DW  2
Three   DW  3

MsgHead   DB '--- 3) CONTROL WORD AND STATUS WORD ---',13,10,'$'
MsgLegend DB '  flags order: I D Z O U P SF ES (bits 0..7)',13,10,'$'
MsgCw     DB '  CW after FINIT = ','$'
MsgMasks  DB 'h  masks=','$'
MsgPc     DB 'h  PC=','$'
MsgRc     DB '  RC=','$'
MsgIc     DB '  IC=','$'
MsgSw0    DB '  SW after FINIT = ','$'
MsgSw1    DB '  SW after FLD x3= ','$'
MsgSw2    DB '  SW after FADDP = ','$'
MsgSw3    DB '  SW after 1/3   = ','$'
MsgSw4    DB '  SW after FCLEX = ','$'
MsgTop    DB 'h  TOP=','$'
MsgTwoSp  DB '  ','$'
MsgCr     DB 13,10,'$'
MsgPause  DB 13,10,'>>> Press any key to finish... ','$'

END START

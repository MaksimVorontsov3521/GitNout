; Лабораторная работа 7, задание 4 (A7.txt, строки 33-36).
; Программа выполняет команду FPU, вызывающую особый случай, и реагирует
; на него: обработчик прерывания 75h сообщает о наступившем особом случае
; по результату анализа регистра состояния.
; Схема: сохранить вектор 75h -> снять маску Z -> 1.0/0.0 -> main разбирает
; SW -> программный int 75h -> обработчик разбирает SW -> восстановить вектор.
; Сборка: tasm /zi /dNOWAIT ..\lab7_4.asm + tlink /v /t lab7_4 -> lab7_4.COM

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

        ; --- установка обработчика на вектор 75h (IRQ13 при NE=0) ---
        mov  al, 75h
        mov  ah, 35h                    ; ES:BX - старый вектор
        int  21h
        mov  word ptr Old75, bx
        mov  word ptr Old75 + 2, es
        mov  dx, offset ISR75
        mov  al, 75h
        mov  ah, 25h                    ; DS:DX - новый вектор (в COM DS = CS)
        int  21h
        ShowS MsgInst
        mov  ax, cs
        call Phex16
        ShowS MsgColon
        mov  ax, offset ISR75
        call Phex16
        ShowS MsgCr

        ; --- снятие маски Z (деления на нуль) в слове управления ---
        fstcw CWsave                    ; 037Fh: все маски включены
        mov  ax, CWsave
        and  ax, 0FFFBh                 ; бит 2 := 0
        mov  CWunm, ax
        fldcw CWunm
        ShowS MsgCw
        mov  ax, CWsave
        call Phex16
        ShowS MsgArrow
        mov  ax, CWunm
        call Phex16
        ShowS MsgHCr

        ; --- команда FPU, вызывающая особый случай, и реакция main ---
        fild word ptr OneI
        fild word ptr ZeroI
        fdivp                           ; 1.0 / 0.0
        fwait                           ; ждать окончания команды
        fstsw SWv
        ShowS MsgSw
        call PrintSW
        mov  ax, SWv
        call DecodeClass
        ShowS MsgClass
        call ShowCls

        ; --- доставка: счётчик входов, затем вызов обработчика вручную ---
        ShowS MsgCnt0
        mov  al, byte ptr Hcnt
        mov  dl, al
        call Pnib
        ShowS MsgNote
        int  75h                        ; программный вызов того же вектора
        ShowS MsgCnt1
        mov  al, byte ptr Hcnt
        mov  dl, al
        call Pnib
        ShowS MsgSwIn
        mov  ax, SW75v
        mov  SWv, ax
        call PrintSW
        mov  ax, SW75v
        call DecodeClass
        ShowS MsgClass
        call ShowCls

        ; --- восстановление вектора и состояния FPU ---
        push ds
        lds  dx, Old75                  ; DS:DX = сохранённый вектор
        mov  al, 75h
        mov  ah, 25h
        int  21h
        pop  ds
        finit                           ; маски включены, флаги сброшены
IFNDEF NOWAIT
        ShowS MsgPause
        mov  ah, 00h
        int  16h
ENDIF
        mov  ax, 4C00h
        int  21h

; ---------------------------------------------------------------------------
; ISR75: обработчик особого случая FPU. Печатать в инт-обработчике нельзя -
; он пишет результат в память, отчёт печатает main.
; ---------------------------------------------------------------------------
ISR75 PROC
        push ax bx
        inc  word ptr Hcnt
        fldcw CWsave                    ; СНАЧАЛА вернуть маски: FSTSW - форма
        fstsw SW75v                     ; ожидания, при незамаскированном флаге
        mov  ax, SW75v                  ; она сама доставила бы особый случай
        call DecodeClass
        mov  CL75v, bx
        fclex                           ; погасить флаги исключений
        mov  al, 20h
        out  20h, al                    ; EOI мастеру PIC (для реального IRQ13)
        pop  bx ax
        iret
ISR75 ENDP

; ---------------------------------------------------------------------------
; DecodeClass: AX = слово состояния -> BX = ранг класса по убыванию
; приоритета (0 SF, 1 I, 2 Z, 3 D, 4 O, 5 U, 6 P, 7 - незамаскированного нет).
; SF выше I: методичка сводит ошибку стека в класс I (A7.txt 70-71), но
; процессор разбирает SF первым, иначе взведённый SF скрылся бы за I.
; ---------------------------------------------------------------------------
DecodeClass PROC
        push ax cx si
        mov  DCw, ax
        lea  si, PrioBits
        xor  bx, bx
L_dc:   mov  cl, byte ptr [bx + si]
        mov  ax, DCw
        shr  ax, cl
        test al, 1
        jnz  L_dc_end                   ; первый взведённый по приоритету
        inc  bx
        cmp  bx, 7
        jb   L_dc
L_dc_end:
        pop  si cx ax
        ret
DecodeClass ENDP

ShowCls PROC                          ; BX = ранг -> имя класса строкой
        push bx dx
        cmp  bl, 7
        je   L_sc_none
        shl  bx, 1
        mov  dx, word ptr ClsNames[bx]
        mov  ah, 09h
        int  21h
        pop  dx bx
        ret
L_sc_none:
        ShowS MsgNone
        pop  dx bx
        ret
ShowCls ENDP

; ---------------------------------------------------------------------------
; PrintSW: SWv -> 'XXXXh  TOP=N  флаги bits 0..7' + перевод строки
; ---------------------------------------------------------------------------
PrintSW PROC
        mov  ax, SWv
        call Phex16
        ShowS MsgTop
        mov  ax, SWv
        mov  cl, 11
        shr  ax, cl
        and  al, 7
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

Phex16 PROC                           ; AX -> 4 шестнадцатеричные цифры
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

Pnib PROC                             ; DL -> печать младшего ниббла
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
Old75   DD  ?                         ; сохранённый вектор 75h
CWsave  DW  ?                         ; CW с масками (после FINIT)
CWunm   DW  ?                         ; CW со снятой маской Z
SWv     DW  ?                         ; слово состояния в main
SW75v   DW  ?                         ; слово состояния у обработчика
CL75v   DW  ?                         ; класс, разобранный обработчиком
DCw     DW  ?                         ; служебное слово DecodeClass
Hcnt    DW  ?                         ; число входов в обработчик
OneI    DW  1
ZeroI   DW  0
PrioBits DB 6, 0, 2, 1, 3, 4, 5       ; биты SW: SF I Z D O U P (A7.txt 84-95)
ClsNames DW offset MsgCSF, offset MsgCI, offset MsgCZ, offset MsgCD
         DW offset MsgCO, offset MsgCU, offset MsgCP, offset MsgNone

MsgHead  DB '--- 4) UNMASKED SPECIAL CASE AND ITS HANDLER ---',13,10,'$'
MsgLegend DB '  flags order: I D Z O U P SF ES (bits 0..7)',13,10,'$'
MsgInst  DB '  handler installed at ','$'
MsgColon DB ':','$'
MsgCw    DB '  CW = ','$'
MsgArrow DB 'h -> mask Z off -> CW = ','$'
MsgHCr   DB 'h',13,10,'$'
MsgSw    DB '  after 1.0/0.0 : SW = ','$'
MsgClass DB '  class by priority: ','$'
MsgCnt0  DB 13,10,'  handler entries after the divide: ','$'
MsgNote  DB '  (DOSBox does not deliver the exception - int 75h by hand)',13,10,'$'
MsgCnt1  DB '  entries after software int 75h: ','$'
MsgSwIn  DB 13,10,'  SW inside handler = ','$'
MsgTop   DB 'h  TOP=','$'
MsgTwoSp DB '  ','$'
MsgCr    DB 13,10,'$'
MsgCI    DB 'I - invalid operation','$'
MsgCSF   DB 'SF - stack fault','$'
MsgCZ    DB 'Z - division by zero','$'
MsgCO    DB 'O - overflow','$'
MsgCU    DB 'U - underflow','$'
MsgCP    DB 'P - precision','$'
MsgCD    DB 'D - denormal operand','$'
MsgNone  DB 'no unmasked case','$'
MsgPause DB 13,10,'>>> Press any key to finish... ','$'

END START

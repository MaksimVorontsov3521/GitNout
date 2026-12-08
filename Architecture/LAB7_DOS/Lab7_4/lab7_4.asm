
.286
.MODEL TINY

.CODE
ORG 100h                            ; .COM: PSP занимает 0000h..00FFh

START:
       finit                         ; привести FPU в известное состояние


       lea  dx, MsgH1
       call Pstr

       mov  al, 75h                  ; вектор мат. сопроцессора (IRQ13)
       mov  ah, 35h
       int  21h
       mov  word ptr Old75Seg, es
       mov  word ptr Old75Ofs, bx
       lea  dx, MsgV75
       call Pstr
       mov  ax, word ptr Old75Seg
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, word ptr Old75Ofs
       call Phex16
       lea  dx, MsgCr
       call Pstr

       mov  al, 16h                  ; вектор исключения x87 при NE=1
       mov  ah, 35h
       int  21h
       mov  word ptr Old16Seg, es
       mov  word ptr Old16Ofs, bx
       lea  dx, MsgV16
       call Pstr
       mov  ax, word ptr Old16Seg
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, word ptr Old16Ofs
       call Phex16
       lea  dx, MsgCr
       call Pstr


       call PauseEnter
       lea  dx, MsgH2
       call Pstr
       db   0Fh, 20h, 0C0h           ; MOV EAX, CR0
       db   66h, 0A3h                ; MOV [var], EAX (операнд 32 бита)
       dw   offset CR0v
       lea  dx, MsgCR0
       call Pstr
       mov  ax, word ptr CR0v + 2    ; СТАРШАЯ 16-битная часть
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, word ptr CR0v        ; МЛАДШАЯ 16-битная часть
       call Phex16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgNeLbl
       call Pstr
       mov  ax, word ptr CR0v + 2
       and  ax, 1                    ; бит 16 CR0 (NE) = бит 0 старшего слова
       mov  word ptr NEv, ax
       call Pdec16
       lea  dx, MsgCr
       call Pstr


       call PauseEnter
       lea  dx, MsgH3
       call Pstr
       xor  ax, ax
       mov  word ptr H75, ax         ; счётчики входов обнулены
       mov  word ptr H16, ax
       mov  word ptr SW75v, ax
       mov  word ptr CL75v, ax
       mov  word ptr MS75v, ax
       mov  word ptr SW16v, ax
       mov  word ptr CL16v, ax
       mov  word ptr MS16v, ax

       lea  dx, ISR75
       mov  al, 75h
       mov  ah, 25h
       int  21h
       lea  dx, MsgInst75
       call Pstr
       mov  ax, cs
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, offset ISR75
       call Phex16
       lea  dx, MsgCr
       call Pstr

       lea  dx, ISR16
       mov  al, 16h
       mov  ah, 25h
       int  21h
       lea  dx, MsgInst16
       call Pstr
       mov  ax, cs
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, offset ISR16
       call Phex16
       lea  dx, MsgCr
       call Pstr

       mov  al, 75h                  ; перечитать, что стоит в таблице
       mov  ah, 35h
       int  21h
       lea  dx, MsgRead75
       call Pstr
       mov  ax, es
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, bx
       call Phex16
       lea  dx, MsgCr
       call Pstr

       mov  al, 16h
       mov  ah, 35h
       int  21h
       lea  dx, MsgRead16
       call Pstr
       mov  ax, es
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, bx
       call Phex16
       lea  dx, MsgCr
       call Pstr


       call PauseEnter
       lea  dx, MsgH4
       call Pstr
       finit
       fstcw CWsave                  ; 037Fh: все шесть классов замаскированы
       fldcw CWsave
       lea  dx, MsgCWbef
       call Pstr
       mov  ax, word ptr CWsave
       call Phex16
       lea  dx, MsgCr
       call Pstr
       fstsw SW0                     ; слово состояние сразу после FINIT
       lea  dx, MsgSW0
       call Pstr
       mov  ax, word ptr SW0
       call Phex16
       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr CWsave
       call PcwMask

       mov  ax, word ptr CWsave
       and  ax, 0FFFBh               ; бит 2 (ZE) -> 0, остальные маски целы
       mov  word ptr CWunm, ax
       fldcw CWunm
       lea  dx, MsgCWaft
       call Pstr
       mov  ax, word ptr CWunm
       call Phex16
       lea  dx, MsgSp
       call Pstr

       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr CWunm
       call PcwMask
       lea  dx, MsgCr
       call Pstr


       fild word ptr OneI            ; ST(0) = 1.0
       fild word ptr ZeroI           ; ST(0) = 0.0, следовательно ST(1) = 1.0
       fdivp                         ; ST(1) := ST(1)/ST(0) = 1.0/0.0, всплытие
       fwait                         ; синхронизация: без неё слово состояния
                                     ; может быть прочитано до завершения
                                     ; операции (A7.txt 194-199, 218-224)
       fstsw SW1                     ; слово состояния ПОСЛЕ операции

       call PauseEnter
       lea  dx, MsgH6
       call Pstr
       lea  dx, MsgSWval
       call Pstr
       mov  ax, word ptr SW1
       call Phex16
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgFlagsLbl
       call Pstr
       mov  ax, word ptr SW1
       call PswBits
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgSp2
       call Pstr
       mov  ax, word ptr SW1
       call PswExtra
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgPrioChain
       call Pstr
       lea  dx, MsgPrioChain2
       call Pstr
       mov  ax, word ptr SW1
       call DecodeClass              ; BX = код класса 0..7
       mov  word ptr CLmain1, bx
       lea  dx, MsgVerdict
       call Pstr
       mov  ax, word ptr CLmain1
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       call PClsName
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgRespLbl
       call Pstr
       call PRespTxt
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgESobs
       call Pstr
       mov  ax, word ptr SW1
       shr  ax, 7
       and  ax, 1
       mov  word ptr ESv, ax
       call Pdec16
       lea  dx, MsgCr
       call Pstr


       call PauseEnter
       lea  dx, MsgH7
       call Pstr
       mov  ax, word ptr H75
       mov  word ptr HBef75, ax
       mov  ax, word ptr H16
       mov  word ptr HBef16, ax
       lea  dx, MsgHbef
       call Pstr
       mov  ax, word ptr HBef75
       call Pdec16
       lea  dx, MsgH16lbl
       call Pstr
       mov  ax, word ptr HBef16
       call Pdec16
       lea  dx, MsgCr
       call Pstr

       int  75h                      ; наш вызов, а не доставка эмулятора
       lea  dx, MsgCr
       call Pstr

       call PauseEnter
       lea  dx, MsgH8
       call Pstr
       lea  dx, MsgHaft
       call Pstr
       mov  ax, word ptr H75
       call Pdec16
       lea  dx, MsgH16lbl
       call Pstr
       mov  ax, word ptr H16
       call Pdec16
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHdel
       call Pstr
       mov  ax, word ptr H75
       sub  ax, word ptr HBef75
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgHdel16
       call Pstr
       mov  ax, word ptr H16
       sub  ax, word ptr HBef16
       call Pdec16
       lea  dx, MsgCr
       call Pstr

       lea  dx, MsgHSW
       call Pstr
       mov  ax, word ptr SW75v
       call Phex16
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHflags
       call Pstr
       mov  ax, word ptr SW75v
       call PswBits
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHcls
       call Pstr
       mov  ax, word ptr CL75v
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       call PClsName
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHresp
       call Pstr
       call PRespTxt
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHmsgidx
       call Pstr
       mov  ax, word ptr MS75v
       call Pdec16
       lea  dx, MsgSp
       call Pstr

       lea  dx, MsgCr
       call Pstr
       fstsw SWafter
       fstcw CWafter
       lea  dx, MsgHcw
       call Pstr
       mov  ax, word ptr CWafter
       call Phex16
       lea  dx, MsgSp
       call Pstr
       mov  ax, word ptr CWafter
       and  ax, 3Fh
       cmp  ax, 3Fh
       jne  L_hcw_ne
       lea  dx, MsgAllMsk
       jmp  L_hcw_ok
L_hcw_ne:
       lea  dx, MsgNotMsk
L_hcw_ok:
       call Pstr
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHsw2
       call Pstr
       mov  ax, word ptr SWafter
       call Phex16
       lea  dx, MsgSp
       call Pstr
       mov  ax, word ptr SWafter
       and  ax, 003Fh
       jnz  L_hcl_ne
       lea  dx, MsgCleared
       jmp  L_hcl_ok
L_hcl_ne:
       lea  dx, MsgNotCleared
L_hcl_ok:
       call Pstr
       lea  dx, MsgCr
       call Pstr


       fild word ptr OneI
       fild word ptr ZeroI
       fdivp
       fwait
       fsave FB                      ; заголовок 14 байт + 8 регистров по 10 байт
       fldcw CWsave                  ; повтор FLDCW после FSAVE
       lea  dx, MsgSt0e
       call Pstr
       mov  ax, word ptr FB + 22     ; экспонента со знаком (бит 15 - знак)
       call Phex16
       lea  dx, MsgSt0m
       call Pstr
       mov  ax, word ptr FB + 20
       call Phex16
       mov  ax, word ptr FB + 18
       call Phex16
       mov  ax, word ptr FB + 16
       call Phex16
       mov  ax, word ptr FB + 14
       call Phex16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgSt0k
       call Pstr
       call PstKind
       lea  dx, MsgCr
       call Pstr

       fclex                         ; флаги сбросить: пока взведён хоть один,
                                     ; следующая команда FPU считается особой
       lea  dx, MsgCr
       call Pstr

       call PauseEnter
       lea  dx, MsgH9
       call Pstr
       finit
       fstcw CW2bef
       fldcw CW2bef
       lea  dx, MsgCWbef
       call Pstr
       mov  ax, word ptr CW2bef
       call Phex16
       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr CW2bef
       and  ax, 0FFFEh               ; бит 0 (IE) -> 0
       mov  word ptr CW2unm, ax
       fldcw CW2unm
       lea  dx, MsgCWaft
       call Pstr
       mov  ax, word ptr CW2unm
       call Phex16
       lea  dx, MsgSp
       call Pstr

       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr CW2unm
       call PcwMask

       fldz                          ; ST(0) = 0.0
       fldz                          ; ST(0) = 0.0, ST(1) = 0.0
       fdivp                         ; ST(1) := ST(1)/ST(0) = 0.0/0.0, всплытие
       fwait
       fstsw SW2
       lea  dx, MsgSWval
       call Pstr
       mov  ax, word ptr SW2
       call Phex16
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgFlagsLbl
       call Pstr
       mov  ax, word ptr SW2
       call PswBits
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgSp2
       call Pstr
       mov  ax, word ptr SW2
       call PswExtra
       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr SW2
       call DecodeClass
       mov  word ptr CLmain2, bx
       lea  dx, MsgVerdict
       call Pstr
       mov  ax, word ptr CLmain2
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       call PClsName
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgRespLbl
       call Pstr
       call PRespTxt
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgESobs
       call Pstr
       mov  ax, word ptr SW2
       shr  ax, 7
       and  ax, 1
       call Pdec16
       lea  dx, MsgCr
       call Pstr
       mov  ax, word ptr H75
       mov  word ptr HBef75b, ax
       lea  dx, MsgHbef2
       call Pstr
       mov  ax, word ptr HBef75b
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgCr
       call Pstr
       int  75h                      ; тот же обработчик, тот же программный вход
       lea  dx, MsgHaft
       call Pstr
       mov  ax, word ptr H75
       call Pdec16
       lea  dx, MsgH16lbl
       call Pstr
       mov  ax, word ptr H16
       call Pdec16
       lea  dx, MsgCr
       call Pstr
       lea  dx, MsgHSW
       call Pstr
       mov  ax, word ptr SW75v
       call Phex16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgHcls
       call Pstr
       mov  ax, word ptr CL75v
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       call PClsName
       lea  dx, MsgCr
       call Pstr
       fldcw CWsave
       fldz
       fldz
       fdivp
       fwait
       fsave FB
       fldcw CWsave                  ; FSAVE снова сбросил слово управления
       lea  dx, MsgSt0e
       call Pstr
       mov  ax, word ptr FB + 22
       call Phex16
       lea  dx, MsgSt0m
       call Pstr
       mov  ax, word ptr FB + 20
       call Phex16
       mov  ax, word ptr FB + 18
       call Phex16
       mov  ax, word ptr FB + 16
       call Phex16
       mov  ax, word ptr FB + 14
       call Phex16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgSt0k
       call Pstr
       call PstKind
       lea  dx, MsgCr
       call Pstr

       fclex
       lea  dx, MsgCr
       call Pstr

       lea  dx, MsgRank1
       call Pstr
       lea  dx, MsgRank2
       call Pstr
       lea  dx, MsgRank3
       call Pstr
       lea  dx, MsgRank4
       call Pstr
       lea  dx, MsgRank5
       call Pstr
       lea  dx, MsgRank6
       call Pstr
       lea  dx, MsgRank7
       call Pstr
       lea  dx, MsgRank8
       call Pstr

       lea  dx, MsgCr
       call Pstr

       call PauseEnter
       lea  dx, MsgH10
       call Pstr
       push ds
       mov  dx, word ptr Old16Ofs
       mov  ax, word ptr Old16Seg
       mov  ds, ax
       mov  al, 16h
       mov  ah, 25h
       int  21h
       pop  ds
       push ds
       mov  dx, word ptr Old75Ofs
       mov  ax, word ptr Old75Seg
       mov  ds, ax
       mov  al, 75h
       mov  ah, 25h
       int  21h
       pop  ds
       fldcw CWsave                  ; слово управления тоже обратно к 037Fh
       fclex

       mov  al, 75h
       mov  ah, 35h
       int  21h
       lea  dx, MsgRest75
       call Pstr
       mov  ax, es
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, bx
       call Phex16
       lea  dx, MsgSp
       call Pstr
       mov  ax, bx
       cmp  ax, word ptr Old75Ofs
       jne  L_r75_bad
       mov  ax, es
       cmp  ax, word ptr Old75Seg
       jne  L_r75_bad
       lea  dx, MsgOk
       jmp  L_r75_go
L_r75_bad:
       lea  dx, MsgBad
L_r75_go:
       call Pstr
       lea  dx, MsgCr
       call Pstr

       mov  al, 16h
       mov  ah, 35h
       int  21h
       lea  dx, MsgRest16
       call Pstr
       mov  ax, es
       call Phex16
       lea  dx, MsgColon
       call Pstr
       mov  ax, bx
       call Phex16
       lea  dx, MsgSp
       call Pstr
       mov  ax, bx
       cmp  ax, word ptr Old16Ofs
       jne  L_r16_bad
       mov  ax, es
       cmp  ax, word ptr Old16Seg
       jne  L_r16_bad
       lea  dx, MsgOk
       jmp  L_r16_go
L_r16_bad:
       lea  dx, MsgBad
L_r16_go:
       call Pstr
       lea  dx, MsgCr
       call Pstr


       ;==========================================================
       ; СЕКЦИЯ 11. ПОЧЕМУ ТАК
       ;==========================================================


IFNDEF NOWAIT                        ; автопрогон передаёт /dNOWAIT
       lea  dx, MsgPause
       call Pstr
       mov  ah, 00h
       int  16h
ENDIF
       mov  ax, 4C00h
       int  21h

ISR75  PROC
       push ax bx cx dx si di
       inc  word ptr H75              ; счётчик входов по вектору 75h
       fldcw CWsave                   ; вернуть маски ДО чтения состояния
       fstsw SW75v                    ; слово состояния, застатое внутри
       mov  ax, word ptr SW75v
       call DecodeClass               ; BX = класс по таблице приоритета
       mov  word ptr CL75v, bx        ; код класса 0..7
       mov  word ptr MS75v, bx        ; индекс печатного сообщения
       fclex                          ; сбросить флаги и коды условий
       mov  al, 20h
       out  20h, al                   ; EOI мастеру 8259 (нужен при IRQ13)
       pop  di si dx cx bx ax
       iret
ISR75  ENDP

ISR16  PROC
       push ax bx cx dx si di
       inc  word ptr H16              ; счётчик входов по вектору 16h
       fldcw CWsave
       fstsw SW16v
       mov  ax, word ptr SW16v
       call DecodeClass
       mov  word ptr CL16v, bx
       mov  word ptr MS16v, bx
       fclex
       pop  di si dx cx bx ax
       iret                           ; исключения CPU идут без EOI
ISR16  ENDP

DecodeClass PROC
       push ax cx dx si di
       mov  di, ax                    ; копия слова состояния
       lea  si, PrioBits              ; DB 0, 6, 2, 3, 4, 5, 1
       xor  bx, bx
L_dc_loop:
       mov  ch, 0
       mov  cl, byte ptr [si+bx]      ; номер бита этого класса
       mov  ax, di
       shr  ax, cl
       and  ax, 1
       jnz  L_dc_end                  ; первый взведённый флаг = высший приоритет
       inc  bx
       cmp  bx, 7
       jb   L_dc_loop
       mov  bx, 7                     ; ни один из шести флагов не взведён
L_dc_end:
       pop  di si dx cx ax
       ret
DecodeClass ENDP

;==============================================================
;  Служебные процедуры: печать (их вызывает только main)
;==============================================================
PClsName PROC                        ; BX = код класса -> печать его имени
       push ax bx cx dx
       shl  bx, 1
       mov  dx, word ptr [bx+ClsNames]
       call Pstr
       pop  dx cx bx ax
       ret
PClsName ENDP

PRespTxt PROC                        ; BX = код класса -> печать ответа FPU
       push ax bx cx dx
       shl  bx, 1
       mov  dx, word ptr [bx+ClsResp]
       call Pstr
       pop  dx cx bx ax
       ret
PRespTxt ENDP

PswBits PROC
       push ax bx cx dx si
       mov  word ptr SWx, ax
       xor  si, si
L_pb_loop:
       cmp  si, 0
       jne  L_pb_sp
       lea  dx, MsgSp2
       call Pstr
       jmp  L_pb_nosp
L_pb_sp:
       lea  dx, MsgSp
       call Pstr
L_pb_nosp:
       mov  bx, si
       shl  bx, 1                     ; в имени флага два символа
       add  bx, offset FlNames
       mov  dl, byte ptr [bx]
       mov  ah, 02h
       int  21h
       mov  dl, byte ptr [bx+1]
       mov  ah, 02h
       int  21h
       lea  dx, MsgEq
       call Pstr
       mov  ax, word ptr SWx
       mov  cx, si
       shr  ax, cl
       and  ax, 1
       call Pdec16
       inc  si
       cmp  si, 8
       jb   L_pb_loop
       pop  si dx cx bx ax
       ret
PswBits ENDP

PswExtra PROC
       push ax bx cx dx
       mov  word ptr SWx, ax
       lea  dx, MsgTopLbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 11
       and  ax, 7
       call Pdec16
       lea  dx, MsgSp2
       call Pstr
       lea  dx, MsgC0lbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 8
       and  ax, 1
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgC1lbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 9
       and  ax, 1
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgC2lbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 10
       and  ax, 1
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       lea  dx, MsgC3lbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 14
       and  ax, 1
       call Pdec16
       lea  dx, MsgSp2
       call Pstr
       lea  dx, MsgBusyLbl
       call Pstr
       mov  ax, word ptr SWx
       shr  ax, 15
       and  ax, 1
       call Pdec16
       pop  dx cx bx ax
       ret
PswExtra ENDP

PcwMask PROC
       push ax bx cx dx si
       mov  word ptr CWx, ax
       lea  dx, MsgMaskLbl
       call Pstr
       mov  si, 5
L_cm_loop:
       lea  dx, MsgSp2
       call Pstr
       mov  bx, offset MskNames
       mov  dl, byte ptr [bx+si]
       mov  ah, 02h
       int  21h
       lea  dx, MsgEq
       call Pstr
       mov  ax, word ptr CWx
       mov  cx, si
       shr  ax, cl
       and  ax, 1
       mov  word ptr BITv, ax
       call Pdec16
       lea  dx, MsgSp
       call Pstr
       cmp  word ptr BITv, 1
       jne  L_cm_unm
       lea  dx, MsgMskd
       jmp  L_cm_next
L_cm_unm:
       lea  dx, MsgUnmsk
L_cm_next:
       call Pstr
       lea  dx, MsgCr
       call Pstr
       dec  si
       jns  L_cm_loop
       pop  si dx cx bx ax
       ret
PcwMask ENDP

PstKind PROC
       push ax bx cx dx
       mov  ax, word ptr FB + 22
       and  ax, 7FFFh
       cmp  ax, 7FFFh
       jne  L_sk_fin                  ; экспонента не вся из единиц
       mov  ax, word ptr FB + 20
       cmp  ax, 8000h
       jne  L_sk_nanchk
       mov  ax, word ptr FB + 18
       or   ax, word ptr FB + 16
       or   ax, word ptr FB + 14
       jnz  L_sk_nanchk
       lea  dx, MsgIsInf              ; мантисса ровно 1.0 -> бесконечность
       jmp  L_sk_pr
L_sk_nanchk:
       mov  ax, word ptr FB + 20
       test ax, 8000h
       jz   L_sk_snan
       lea  dx, MsgIsQNaN             ; старший разряд мантиссы 1 -> QNaN
       jmp  L_sk_pr
L_sk_snan:
       lea  dx, MsgIsSNaN             ; иначе SNaN
       jmp  L_sk_pr
L_sk_fin:
       lea  dx, MsgIsFin
L_sk_pr:
       call Pstr
       pop  dx cx bx ax
       ret
PstKind ENDP

Pstr PROC                            ; DX = адрес строки с "$" (с учётом строк экрана)
       push ax
       push bx
       push cx
       push si
       push di
       push ds
       push cs
       pop  ds
       mov  ah, 09h
       int  21h
       pop  ds
       pop  di
       pop  si
       pop  cx
       pop  bx
       pop  ax
       ret
Pstr ENDP

Phex16 PROC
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

Pnib PROC                            ; DL = байт -> печать его младшего ниббла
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

Pdec16 PROC                          ; AX = беззнаковое 16-битное число
       push bx cx dx si
       lea  bx, Buf + 6
       mov  byte ptr [bx], 24h        ; терминатор int 21h/09h
       mov  si, 10
L_d1:
       xor  dx, dx
       div  si
       add  dl, 30h
       dec  bx
       mov  [bx], dl
       test ax, ax
       jnz  L_d1
       lea  dx, [bx]
       mov  ah, 09h
       int  21h
       pop  si dx cx bx
       ret
Pdec16 ENDP

PauseEnter PROC
IFNDEF NOWAIT
       push ax
       push dx
       mov  dx, offset MsgPauseEnter
       mov  ah, 09h
       int  21h
@@wait_enter:
       xor  ax, ax
       int  16h
       cmp  al, 0Dh
       jne  @@wait_enter
       mov  dl, 0Dh            ; perevod stroki posle Enter: zagolovok
       mov  ah, 02h            ; razdela nachinaetsja s novoj stroki
       int  21h
       mov  dl, 0Ah
       mov  ah, 02h
       int  21h
       pop  dx
       pop  ax
ENDIF
       ret
PauseEnter ENDP


.DATA
; --- вектора, сохранённые в секции 1 ---
Old75Ofs  DW  ?
Old75Seg  DW  ?
Old16Ofs  DW  ?
Old16Seg  DW  ?
; --- CR0: заполняется машинным кодом, печатается двумя половинами ---
CR0v      DD  ?
NEv       DW  ?
CWsave    DW  ?                      ; 037Fh: все шесть классов замаскированы
CWunm     DW  ?                      ; 037Bh: снята маска Z
CW2bef    DW  ?
CW2unm    DW  ?                      ; 037Eh: снята маска I
CWafter   DW  ?                      ; CW после обработчика
SW0       DW  ?                      ; SW сразу после FINIT
SW1       DW  ?                      ; main: слово состояния после 1.0/0.0
SW2       DW  ?                      ; main: слово состояния после 0.0/0.0
SWafter   DW  ?                      ; SW после обработчика
ESv       DW  ?                      ; бит 7 слова SW1
SWx       DW  ?                      ; локальные копии для процедур печати
CWx       DW  ?
BITv      DW  ?
H75       DW  ?                      ; счётчик входов по вектору 75h
H16       DW  ?                      ; счётчик входов по вектору 16h
SW75v     DW  ?                      ; слово состояния, прочитанное внутри
CL75v     DW  ?                      ; код класса 0..7, определённый внутри
MS75v     DW  ?                      ; индекс печатного сообщения
SW16v     DW  ?
CL16v     DW  ?
MS16v     DW  ?
HBef75    DW  ?                      ; значение счётчика до нашего int 75h
HBef16    DW  ?
HBef75b   DW  ?                      ; до второго int 75h
CLmain1   DW  ?                      ; класс, определённый main (первый случай)
CLmain2   DW  ?                      ; класс, определённый main (второй случай)
; --- целые константы: плавающие литералы TASM 4.1 кодирует неверно ---
OneI      DW  1
ZeroI     DW  0
PrioBits  DB  0, 6, 2, 3, 4, 5, 1
FlNames   DB  'I ','D ','Z ','O ','U ','P ','SF','ES'
MskNames  DB  'I','D','Z','O','U','P'
FB        DB  120 DUP(?)             ; FSAVE: заголовок 14 байт + 8 x 10 байт
Buf       DB  7 DUP(?)               ; рабочая область Pdec16

; --- имена классов, индекс = код класса (таблица ClsNames) ---
ClsNames  DW offset MsgC0I, offset MsgC1SF, offset MsgC2Z, offset MsgC3O
           DW offset MsgC4U, offset MsgC5P, offset MsgC6D, offset MsgC7None
ClsResp   DW offset MsgR0I, offset MsgR1SF, offset MsgR2Z, offset MsgR3O
           DW offset MsgR4U, offset MsgR5P, offset MsgR6D, offset MsgR7None

 MsgPauseEnter DB 13,10,'--- Press Enter to Continue --- $'
MsgCr       DB  13,10,'$'
MsgSp       DB  ' ','$'
MsgSp2      DB  '  ','$'
MsgEq       DB  '=','$'
MsgColon    DB  ':','$'
MsgOk       DB  'OK','$'
MsgBad      DB  'MISMATCH','$'
MsgPause    DB  '>>> Press any key to finish... ','$'


MsgH1       DB  '--- 1) VECTORS ---',13,10,'$'
MsgV75      DB  '  vector 75h = ','$'
MsgV16      DB  '  vector 16h = ','$'

MsgH2       DB  '--- 2) CR0 ---',13,10,'$'
MsgCR0      DB  '  CR0 hi:lo = ','$'
MsgNeLbl    DB  '  NE = ','$'

MsgH3       DB  '--- 3) HANDLER INSTALLED ---',13,10,'$'
MsgInst75   DB  '  set vector 75h -> DS:DX = ','$'
MsgInst16   DB  '  set vector 16h -> DS:DX = ','$'
MsgRead75   DB  '  read vector 75h back (AH=35h) = ','$'
MsgRead16   DB  '  read vector 16h back (AH=35h) = ','$'

MsgH4       DB  '--- 4) UNMASK Z ---',13,10,'$'
MsgCWbef    DB  '  control word BEFORE  CW = ','$'
MsgCWaft    DB  '  control word AFTER   CW = ','$'
MsgMaskLbl  DB  '  exception masks:',13,10,'$'
MsgMskd     DB  '  masked','$'
MsgUnmsk    DB  '  UNMASKED','$'


MsgH6       DB  '--- 5) STATUS WORD ---',13,10,'$'
MsgSW0      DB  '  status word right after FINIT  SW = ','$'
MsgSWval    DB  '  status word SW = ','$'
MsgFlagsLbl DB  '  flags:',13,10,'$'
MsgTopLbl   DB  '  TOP = ','$'
MsgC0lbl    DB  'C0(8) = ','$'
MsgC1lbl    DB  'C1(9) = ','$'
MsgC2lbl    DB  'C2(10) = ','$'
MsgC3lbl    DB  'C3(14) = ','$'
MsgBusyLbl  DB  'BUSY(15) = ','$'
MsgPrioChain DB '  priority chain:',13,10,'$'
MsgPrioChain2 DB '    I(bit0) > SF(bit6) > Z(bit2) > O(bit3) > U(bit4) > P(bit5) > D(bit1) > none',13,10,'$'
MsgVerdict  DB  '  first class by priority = ','$'
MsgRespLbl  DB  '  default FPU response    = ','$'
MsgESobs    DB  '  ES (bit 7) = ','$'

MsgH7       DB  '--- 6) INT 75H CALL ---',13,10,'$'
MsgHbef     DB  '  handler entries BEFORE our int 75h:  75h = ','$'
MsgH16lbl   DB  '   16h = ','$'
MsgHbef2    DB  '  handler entries BEFORE the second int 75h: 75h = ','$'

MsgH8       DB  '--- 7) HANDLER REPORT ---',13,10,'$'
MsgHaft     DB  '  handler entries AFTER  our int 75h:  75h = ','$'
MsgHdel     DB  '  entries made by our software int 75h: 75h = ','$'
MsgHdel16   DB  '   16h = ','$'
MsgHSW      DB  '  SW inside handler = ','$'
MsgHflags   DB  '  flags:',13,10,'$'
MsgHcls     DB  '  class decoded by the handler = ','$'
MsgHresp    DB  '  default FPU response         = ','$'
MsgHmsgidx  DB  '  message index = ','$'
MsgHcw      DB  '  CW after handler = ','$'
MsgHsw2     DB  '  SW after handler = ','$'
MsgAllMsk   DB  '  all masked','$'
MsgNotMsk   DB  '  mask NOT restored!','$'
MsgCleared  DB  '  all flags cleared','$'
MsgNotCleared DB '  flags still set!','$'
MsgSt0e     DB  '  ST(0) exponent:sign = ','$'
MsgSt0m     DB  '  mantissa hi..lo     = ','$'
MsgSt0k     DB  '  encoding = ','$'
MsgIsInf    DB  'INFINITY','$'
MsgIsQNaN   DB  'QNaN','$'
MsgIsSNaN   DB  'SNaN','$'
MsgIsFin    DB  'a finite value','$'

MsgH9       DB  '--- 8) UNMASK I ---',13,10,'$'
MsgRank1    DB  '    class            SW bit    priority rank    provoked in this run',13,10,'$'
MsgRank2    DB  '    I  invalid         0            1            yes - second experience',13,10,'$'
MsgRank3    DB  '    SF stack fault     6            2            no (a part of invalid)',13,10,'$'
MsgRank4    DB  '    Z  zero divide     2            3            yes - first experience',13,10,'$'
MsgRank5    DB  '    O  overflow        3            4            no',13,10,'$'
MsgRank6    DB  '    U  underflow       4            5            no',13,10,'$'
MsgRank7    DB  '    P  precision       5            6            no',13,10,'$'
MsgRank8    DB  '    D  denormal        1            7            no',13,10,'$'

MsgH10      DB  '--- 9) VECTORS RESTORED ---',13,10,'$'
MsgRest75   DB  '  restored vector 75h = ','$'
MsgRest16   DB  '  restored vector 16h = ','$'


MsgC0I      DB  'I  - invalid operation','$'
MsgC1SF     DB  'SF - stack fault','$'
MsgC2Z      DB  'Z  - division by zero','$'
MsgC3O      DB  'O  - numeric overflow','$'
MsgC4U      DB  'U  - numeric underflow','$'
MsgC5P      DB  'P  - precision','$'
MsgC6D      DB  'D  - denormalized operand','$'
MsgC7None   DB  'none','$'

MsgR0I      DB  'QNaN for a stack fault','$'
MsgR1SF     DB  'QNaN','$'
MsgR2Z      DB  '+infinity or -infinity','$'
MsgR3O      DB  '+Inf, -Inf, Nmax or Nmin','$'
MsgR4U      DB  'a denormalized operand or 0','$'
MsgR5P      DB  'the rounded result','$'
MsgR6D      DB  'the denormalized operand','$'
MsgR7None   DB  'nothing to report','$'

END START

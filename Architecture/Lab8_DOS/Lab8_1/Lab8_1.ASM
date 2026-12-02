;=============================================================================
; Lab8_1.ASM  -  Laboratornaya rabota N8, punkty 1-3
; Postepennyj otladchik na baze T-razryada (TF) i vektora 01h.
;
; Sostav (dva fragmenta, svjazannye tolko cherez TF):
;   1) otladchik Stepper - obrabotchik int 01h: pechataet nomer shaga,
;      IP i AX, zhdet nazhatija klavishi;
;   2) otlazhivaemaya programma Debuggee - 5 komand;
;   3) vyhod iz rezhima otladki - snyatie TF v kadre preryvanija.
;
; Kak rabotaet: iret zagruzaet CS:IP i FLAGS s TF=1, poetomu POSLE kazhdoj
; komandy Debuggee processornyj T-razrjad sam vyzyvaet int 01h i upravlenie
; popadaet v Stepper. V obrabotchike TF uzhe 0 (apparatno), poetomu sam
; obrabotchik poshagovo ne otlazhivaetsja.
;
; Sborka:  tasm /zi /dNOWAIT Lab8_1.ASM
;          tlink /v /t Lab8_1
;=============================================================================
        .286
        .MODEL TINY
.CODE
        ORG 100h

Start:
        mov  ax,3501h              ; DS:DX := staryj obrabotchik int 01h
        int  21h
        mov  OldOfs,bx
        mov  OldSeg,es

        mov  ax,2501h              ; postavit svoj obrabotchik na vector 01h
        mov  dx,offset Stepper
        int  21h

        mov  StepCount,0
        mov  dx,offset MsgHead
        call PrintStr

        xor  ax,ax                 ; AX pered otlazhivaemoj programmoj

        pushf                      ; flagi dlja popf v Exit
        push offset Exit           ; adres vozvratа dlja ret v Debuggee
        pushf                      ; FLAGS dlja Debuggee
        pop  dx
        or   dh,01h                ; TF (bit 8) = 1 - vkljuchit postupennyj rezhim
        push dx
        push cs
        push offset Debuggee
        iret                       ; -> Debuggee s TF=1

;-----------------------------------------------------------------------------
; Vozvrat upravlenija posle poslednej komandy Debuggee
;-----------------------------------------------------------------------------
Exit:
        popf                       ; ishodnye flagi (TF=0)
        mov  ResAX,ax
        mov  ResBX,bx
        mov  ResCX,cx

        mov  ax,2501h              ; vernut staryj vector 01h
        mov  dx,OldOfs
        push OldSeg
        pop  ds
        int  21h
        push cs
        pop  ds

        mov  dx,offset MsgSum
        call PrintStr
        mov  ax,StepCount
        call PrintHex16
        mov  dx,offset MsgAxIs
        call PrintStr
        mov  ax,ResAX
        call PrintHex16
        mov  dx,offset MsgBxIs
        call PrintStr
        mov  ax,ResBX
        call PrintHex16
        mov  dx,offset MsgCxIs
        call PrintStr
        mov  ax,ResCX
        call PrintHex16
        mov  dx,offset MsgCheck
        call PrintStr
        mov  dx,offset MsgDone
        call PrintStr

        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; Stepper - obrabotchik int 01h (sam otladchik)
; Kadr preryvaniya posle 7 push i push ds:
;   [bp+0]=BP [bp+2]=DI [bp+4]=SI [bp+6]=DX [bp+8]=CX [bp+10]=BX [bp+12]=AX
;   [bp+14]=IP [bp+16]=CS [bp+18]=FLAGS
;-----------------------------------------------------------------------------
Stepper:
        push ax
        push bx
        push cx
        push dx
        push si
        push di
        push bp
        mov  bp,sp
        push ds
        mov  ax,cs
        mov  ds,ax

        mov  ax,[bp+14]            ; IP posle vypolnennoj komandy
        cmp  ax,offset Exit
        je   .LastStep             ; eto ret - poslednij shag

        inc  StepCount
        mov  dx,offset MsgStep
        call PrintStr
        mov  ax,StepCount
        call PrintHex16
        mov  dx,offset MsgIp
        call PrintStr
        mov  ax,[bp+14]
        call PrintHex16
        mov  dx,offset MsgAx
        call PrintStr
        mov  ax,[bp+12]            ; AX POSLE vypolnennoj komandy
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr

IFNDEF NOWAIT
        sti                        ; dla oprosa klaviatury
        mov  ah,00h
        int  16h
        cli
ENDIF
        jmp  .Done

.LastStep:
        and  word ptr [bp+18],0FEFFh   ; sbit TF: posle iret shagi prekratjatsja
.Done:
        pop  ds
        pop  bp
        pop  di
        pop  si
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        iret

;-----------------------------------------------------------------------------
; OTLazhivaemaja programma: rovno 5 komand
;-----------------------------------------------------------------------------
Debuggee:
        mov  ax,0001h
        add  ax,0002h
        mov  bx,ax
        add  ax,0003h
        mov  cx,ax
        ret                        ; -> Exit, dalee popf snimaet TF

;-----------------------------------------------------------------------------
; Pomoshchniki
;-----------------------------------------------------------------------------
PrintStr:                          ; DX -> stroka, zakonchennaja $
        push ax
        mov  ah,09h
        int  21h
        pop  ax
        ret

PrintHex16:                        ; AX -> 4 shestnadcaterichnyh cifry
        push ax
        push bx
        push cx
        push dx
        mov  bx,ax
        mov  cx,4
.Sc:
        rol  bx,4
        mov  ax,bx
        and  ax,000Fh
        add  al,30h
        cmp  al,39h
        jbe .Pr
        add  al,7
.Pr:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .Sc
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

;-----------------------------------------------------------------------------
; Dannye (posle koda)
;-----------------------------------------------------------------------------
StepCount DW 0
ResAX     DW 0
ResBX     DW 0
ResCX     DW 0
OldOfs    DW 0
OldSeg    DW 0

MsgHead  DB 13,10,"TF single-step debugger: vector 01h, TF=1",13,10,"$"
MsgStep  DB "Step $"
MsgIp    DB " IP=$"
MsgAx    DB " AX=$"
MsgEol   DB 13,10,"$"
MsgSum   DB 13,10,"--- summary ---",13,10,"Steps = $"
MsgAxIs  DB "  AX=$"
MsgBxIs  DB "  BX=$"
MsgCxIs  DB "  CX=$"
MsgCheck DB 13,10,"Check: 1+2=3, 3+3=6 => AX=0006 BX=0003 CX=0006",13,10,"$"
MsgDone  DB "DONE",13,10,"$"

        END Start

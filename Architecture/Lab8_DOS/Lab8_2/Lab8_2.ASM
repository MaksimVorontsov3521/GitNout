;=============================================================================
; Lab8_2.ASM  -  Laboratornaya rabota N8, punkt 3 (strukturnaja shema)
;
; Shema iz zadanija:
;   1. Ustanovka obrabotchika preryvanija na 1-j vector.
;   2. Otladchik = obrabotchik preryvanija: pechataet AX i zhdet nazhatija
;      klavishi dlja vyhoda iz preryvanija.
;   3. Otlazhivaemaja programma: add ax,1 / add ax,2.
;
; Ustanovka rezhima: v kadr preryvanija kladutsja FLAGS s TF=1, CS i IP,
; zatem vypolnjaetsja iret (kak v risunke iz zadanija: push #fl / push #cs /
; push #ip / iret).
;
; Sborka:  tasm /zi /dNOWAIT Lab8_2.ASM
;          tlink /v /t Lab8_2
;=============================================================================
        .286
        .MODEL TINY
.CODE
        ORG 100h

Start:
        mov  ax,3501h              ; 1. staryj obrabotchik vectora 01h
        int  21h
        mov  OldOfs,bx
        mov  OldSeg,es

        mov  ax,2501h              ; 1. ustanovka svoego obrabotchika
        mov  dx,offset DbgHandler
        int  21h

        mov  StepCount,0
        mov  dx,offset MsgHead
        call PrintStr

        xor  ax,ax                 ; AX = 0 pered otladkoj

        pushf                      ; flagi dlja popf v Finish
        push offset Finish
        pushf                      ; push #fl s TF=1
        pop  dx
        or   dh,01h                ; TF = 1
        push dx
        push cs                    ; push #cs
        push offset Thread         ; push #ip
        iret                       ; 3. perehod v otlazhivaemuju programmu

Finish:
        popf                       ; TF=0
        mov  ResAX,ax

        mov  ax,2501h              ; vernut staryj vector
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
        mov  dx,offset MsgCheck
        call PrintStr
        mov  dx,offset MsgDone
        call PrintStr

        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; DbgHandler - otladchik: pechataet AX i zhdet klavishu
; Kadr: [bp+12]=AX [bp+14]=IP [bp+16]=CS [bp+18]=FLAGS
;-----------------------------------------------------------------------------
DbgHandler:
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

        mov  ax,[bp+14]            ; IP posle komandy
        cmp  ax,offset Finish
        je   .Stop                 ; ret - konec otladki

        inc  StepCount
        mov  dx,offset MsgAx       ; "AX=$"
        call PrintStr
        mov  ax,[bp+12]            ; AX posle komandy
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr

IFNDEF NOWAIT
        sti                        ; zhdat nazhatija klavishi
        mov  ah,00h
        int  16h
        cli
ENDIF
        jmp  .Done

.Stop:
        and  word ptr [bp+18],0FEFFh   ; TF=0 - posle iret shagov bolshe ne budet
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
; Otlazhivaemaja programma iz zadanija: add ax,1 / add ax,2
;-----------------------------------------------------------------------------
Thread:
        add  ax,1
        add  ax,2
        ret                        ; -> Finish, dalee popf snimaet TF

PrintStr:
        push ax
        mov  ah,09h
        int  21h
        pop  ax
        ret

PrintHex16:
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

StepCount DW 0
ResAX     DW 0
OldOfs    DW 0
OldSeg    DW 0

MsgHead  DB 13,10,"Debugger: vector 01h, prints AX after each instruction",13,10,"$"
MsgAx    DB "AX=$"
MsgEol   DB 13,10,"$"
MsgSum   DB 13,10,"--- summary ---",13,10,"Steps = $"
MsgAxIs  DB "  AX=$"
MsgCheck DB 13,10,"Check: add ax,1 -> AX=0001; add ax,2 -> AX=0003",13,10,"$"
MsgDone  DB "DONE",13,10,"$"

        END Start

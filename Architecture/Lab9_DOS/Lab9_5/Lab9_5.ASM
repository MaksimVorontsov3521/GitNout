;=============================================================================
; Lab9_5.ASM  -  Laboratornaya rabota N9, punkt 5
;
; Zapreshchaem preryvanie ot klaviatury (IRQ1) na zadannoe vremja, NE trogaja
; ostalnye preryvanija: maskiruetsja tolko bit 1 v registre masok kontrolera
; preryvanij (port 21h). IRQ0 (sistemnye chasy) ostavlen razreshennym.
;
; Kak dokazat, chto chasy idut: vremja schitaem po chasam DOS (int 21h, AH=2Ch,
; DH = sekundy), a oni obnovljajutsja obrabotchikom preryvanija IRQ0. Esli by
; my zapretili vse preryvanija, sekundy by ne menjalis i cikl ne zavershilsja.
; Dlitelnost: 10 s interaktivno, 1 s pod /dNOWAIT.
;
; Obratite vnimanie: maska PIC - aktivnyj uroven 1 = preryvanie ZAPRESHCHENO.
;
; Sborka: tasm /zi /dNOWAIT Lab9_5.ASM ; tlink /v /t Lab9_5
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        mov  dx,offset MsgHead
        call PrintStr

        in   al,21h                ; maska kontrolera preryvanij
        mov  OldMask,al
        mov  dx,offset MsgMaskBefore
        call PrintStr
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

IFDEF NOWAIT
        mov  byte ptr [Seconds],1
ELSE
        mov  byte ptr [Seconds],10
ENDIF

        or   al,02h                ; zapretit IRQ1 (klaviatura)
        out  21h,al
        mov  dx,offset MsgMaskDuring
        call PrintStr
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

        mov  dx,offset MsgClock
        call PrintStr

        mov  ah,2Ch                ; vremja DOS: DH = sekundy
        int  21h
        mov  LastSec,dh
        mov  byte ptr [SecCount],0

WaitLoop:
        mov  ah,2Ch
        int  21h
        cmp  dh,LastSec
        je   WaitLoop              ; sekunda eshhe ne smenilas
        mov  LastSec,dh
        inc  byte ptr [SecCount]
        mov  al,[SecCount]
        cmp  al,[Seconds]
        jb   WaitLoop

        mov  al,OldMask            ; vernut ishodnuju masku
        out  21h,al
        mov  dx,offset MsgMaskAfter
        call PrintStr
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

        mov  dx,offset MsgElapsed
        call PrintStr
        mov  al,[SecCount]
        call PrintHexByte
        mov  dx,offset MsgSec
        call PrintStr

        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

OldMask   DB 0
Seconds   DB 0
LastSec   DB 0
SecCount  DB 0

MsgHead       DB 13,10,"keyboard IRQ1 disabled for N seconds; IRQ0 keeps running",13,10,"$"
MsgMaskBefore DB "PIC mask before=$"
MsgMaskDuring DB "PIC mask during=$"
MsgMaskAfter  DB "PIC mask after =$"
MsgClock      DB "waiting by DOS clock (int 21h/AH=2Ch, fed by IRQ0)",13,10,"$"
MsgElapsed    DB "seconds elapsed by DOS clock=$"
MsgSec        DB "  (clock advanced => IRQ0 not blocked)",13,10,"$"
MsgEol        DB 13,10,"$"
MsgDone       DB "keyboard IRQ1 enabled again, DONE",13,10,"$"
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

PrintHexByte:
        push ax
        push bx
        push cx
        push dx
        mov  bl,al
        mov  cx,2
.Sc2:
        rol  bl,4
        mov  al,bl
        and  al,0Fh
        add  al,30h
        cmp  al,39h
        jbe .Pr2
        add  al,7
.Pr2:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .Sc2
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

        END Start
;=============================================================================
; Lab9_1.ASM  -  Laboratornaya rabota N9, punkt 3.1
; Analog programmy scancode.com: vyvod skan-kodov nazhatij i otpuskanij.
;
; Skan-kod beretsya IZ PORTU 60h v svoem obrabotchike int 09h.
; Cepochka BIOS ne vyzyvaetsya (nam nuzhny i kod otpuskanija, kotoryj BIOS
; otbrasyvaet), poetiomu v ISR delayutsja: chtenie 60h i EOI v PIC (20h).
; V ISR NICHEGO NE PECHATAETSYA: on tolko kladet bajt v kolcevoj bufer,
; pechat delaet osnovnaya programma. Klavisha Esc (skan 01h) - vyhod.
;
; Sostoyanie bita 7: 0 = nazhatie (make), 1 = otpuskanie (break).
;
; Sborka: tasm /zi /dNOWAIT Lab9_1.ASM ; tlink /v /t Lab9_1
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        mov  ax,3509h              ; staryj obrabotchik int 09h
        int  21h
        mov  OldOfs,bx
        mov  OldSeg,es

        mov  ax,2509h
        mov  dx,offset ScanIsr
        int  21h

        mov  dx,offset MsgHead
        call PrintStr

MainLoop:
        mov  al,[RingHead]
        cmp  al,[RingTail]
        je   CheckExit

        mov  bl,[RingTail]
        xor  bh,bh
        mov  al,[RingBuf+bx]
        inc  byte ptr [RingTail]
        and  byte ptr [RingTail],0Fh

        mov  [LastScan],al
        mov  dx,offset MsgScan
        call PrintStr
        mov  al,[LastScan]
        call PrintHexByte

        mov  al,[LastScan]
        test al,80h
        jz   .Press
        mov  dx,offset MsgUp
        call PrintStr
        jmp  .Eol
.Press:
        mov  dx,offset MsgDown
        call PrintStr
.Eol:
        mov  dx,offset MsgEol
        call PrintStr
        jmp  MainLoop

CheckExit:
        cmp  byte ptr [ExitFlag],0
        jne  Finish
IFDEF NOWAIT
        cmp  byte ptr [Injected],0
        jne  MainLoop
        mov  byte ptr [Injected],1
        mov  dx,offset MsgInject
        call PrintStr
        mov  al,1Eh
        call PutScan                ; A  nazhata
        mov  al,9Eh
        call PutScan                ; A  otpuschena
        mov  al,2Ah
        call PutScan                ; Left Shift nazhat
        mov  al,0AAh
        call PutScan                ; Left Shift otpuschen
        mov  al,1Dh
        call PutScan                ; Left Ctrl nazhat
        mov  al,9Dh
        call PutScan                ; Left Ctrl otpuschen
        mov  al,38h
        call PutScan                ; Left Alt nazhat
        mov  al,0B8h
        call PutScan                ; Left Alt otpuschen
        mov  byte ptr [ExitFlag],1
ENDIF
        jmp  MainLoop

Finish:
        mov  ax,2509h              ; vernut staryj vektor
        mov  dx,OldOfs
        push OldSeg
        pop  ds
        int  21h
        push cs
        pop  ds
        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; ScanIsr - obrabotchik IRQ1: chitaet port 60h, kladet kod v kolcevoj bufer
;-----------------------------------------------------------------------------
ScanIsr:
        push ax
        push bx
        push ds
        in   al,60h                ; skan-kod nazhatiya/otpuskaniya
        push ax
        mov  al,20h                ; EOI: my zamenili obrabotchik BIOS
        out  20h,al
        pop  ax
        mov  bx,cs
        mov  ds,bx
        cmp  al,01h                ; Esc nazhat
        jne  .Store
        mov  byte ptr [ExitFlag],1
        jmp  .Out
.Store:
        mov  bl,[RingHead]
        xor  bh,bh
        mov  [RingBuf+bx],al
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
.Out:
        pop  ds
        pop  bx
        pop  ax
        iret

PutScan:                            ; AL -> kolcevoj bufer (dlja /dNOWAIT)
        push bx
        push ax
        mov  bl,[RingHead]
        xor  bh,bh
        pop  ax
        mov  [RingBuf+bx],al
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
        pop  bx
        ret

PrintStr:                          ; DX -> stroka, zakonchennaja $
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

RingHead  DB 0
RingTail  DB 0
ExitFlag  DB 0
Injected  DB 0
LastScan  DB 0
RingBuf   DB 16 DUP(0)
OldOfs    DW 0
OldSeg    DW 0

MsgHead   DB 13,10,"scancode: key press/release codes from port 60h",13,10,"$"
MsgScan   DB "scan=$"
MsgDown   DB "  PRESS   (bit7=0)$"
MsgUp     DB "  RELEASE (bit7=1)$"
MsgEol    DB 13,10,"$"
MsgInject DB 13,10,"[NOWAIT] synthetic scan codes:",13,10,"$"
MsgDone   DB 13,10,"vector 09h restored, DONE",13,10,"$"
END Start
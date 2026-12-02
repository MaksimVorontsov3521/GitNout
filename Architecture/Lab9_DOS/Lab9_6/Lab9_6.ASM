;=============================================================================
; Lab9_6.ASM  -  Laboratornaya rabota N9, punkt 6
;
; Po nazhatiju vybrannyh klavish zazhigaem/gasim indikatory klaviatury.
;   F1  - perekljuchit CapsLock   (bit 2 maski, 04h)
;   F2  - perekljuchit NumLock    (bit 1 maski, 02h)
;   F3  - perekljuchit ScrollLock (bit 0 maski, 01h)
;   Esc - vyhod
;
; Komanda klaviature 0EDh + maski (vtoroj bajt):
;   bit2 = CapsLock, bit1 = NumLock, bit0 = ScrollLock (1 = zazhech).
; Posle kazhdogo bajta klaviatura otvechaet ACK = 0FAh cherez port 60h;
; hotja by odin iz dvuh ACK ne prishel - pechataem "NO ACK".
;
; Na vremja obmena IRQ1 zapreshchen (cli), inache obrabotchik BIOS perehvatit
; bajt-otvet i ACK poteryaetsja.
;
; Sborka: tasm /zi /dNOWAIT Lab9_6.ASM ; tlink /v /t Lab9_6
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        push 40h
        pop  es
        mov  dx,offset MsgHead
        call PrintStr
        mov  byte ptr [LedMask],0

IFDEF NOWAIT
        mov  dx,offset MsgNowait
        call PrintStr
        mov  al,07h                ; vse tri indikatora vzat
        call SetLeds
        call ShowState
        mov  al,00h                ; vse tri pogasit
        call SetLeds
        call ShowState
        jmp  Finish
ENDIF

MainLoop:
        push 40h                   ; vosstanovit ES (BDA)
        pop  es
        mov  bx,es:[41Ch]
        cmp  bx,es:[41Ah]
        je   CheckEsc
        mov  ax,es:[bx]            ; AL=ASCII, AH=skan
        add  word ptr es:[41Ch],2
        cmp  al,1Bh                ; Esc
        je   Finish
        cmp  ah,3Bh                ; F1
        jne  .f2
        xor  byte ptr [LedMask],04h
        jmp  .apply
.f2:    cmp  ah,3Ch                ; F2
        jne  .f3
        xor  byte ptr [LedMask],02h
        jmp  .apply
.f3:    cmp  ah,3Dh                ; F3
        jne  MainLoop
        xor  byte ptr [LedMask],01h
.apply:
        mov  al,[LedMask]
        call SetLeds
        call ShowState
        jmp  MainLoop

CheckEsc:
        jmp  MainLoop

Finish:
        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; SetLeds: AL = maska indikatorov (04h Caps, 02h Num, 01h Scroll)
;-----------------------------------------------------------------------------
SetLeds:
        push ax
        push cx
        mov  [LedMask],al
        mov  byte ptr [AckRes],0
        cli
        mov  cx,0FFFFh
.in1:   in   al,64h                ; zhdem, poka vhodnoj bufer pust
        test al,02h
        jz   .send1
        loop .in1
        jmp  .Out
.send1: mov  al,0EDh               ; komanda "upravlenie indikatorami"
        out  60h,al
        mov  cx,0FFFFh
.out1:  in   al,64h                ; zhdem ACK
        test al,01h
        jnz  .ack1
        loop .out1
        jmp  .Out
.ack1:  in   al,60h
        cmp  al,0FAh
        jne  .Out
        mov  cx,0FFFFh
.in2:   in   al,64h
        test al,02h
        jz   .send2
        loop .in2
        jmp  .Out
.send2: mov  al,[LedMask]
        out  60h,al
        mov  cx,0FFFFh
.out2:  in   al,64h
        test al,01h
        jnz  .ack2
        loop .out2
        jmp  .Out
.ack2:  in   al,60h
        cmp  al,0FAh
        jne  .Out
        mov  byte ptr [AckRes],1
.Out:
        sti
        pop  cx
        pop  ax
        ret

ShowState:
        push ax
        push dx
        mov  dx,offset MsgMask
        call PrintStr
        mov  al,[LedMask]
        call PrintHexByte
        mov  dx,offset MsgAck
        call PrintStr
        cmp  byte ptr [AckRes],0
        je   .no
        mov  dx,offset MsgAckOk
        jmp  .prA
.no:    mov  dx,offset MsgAckNo
.prA:    call PrintStr
        pop  dx
        pop  ax
        ret

LedMask DB 0
AckRes  DB 0

MsgHead    DB 13,10,"LED control: command 0EDh + mask (Caps=04,Num=02,Scroll=01)",13,10,"$"
MsgNowait  DB "[NOWAIT] all on, then all off:",13,10,"$"
MsgMask    DB "mask=$"
MsgAck     DB "  ACK=$"
MsgAckOk   DB "0FAh (ok)",13,10,"$"
MsgAckNo   DB "no answer (emulator did not accept command)",13,10,"$"
MsgDone    DB 13,10,"DONE",13,10,"$"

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
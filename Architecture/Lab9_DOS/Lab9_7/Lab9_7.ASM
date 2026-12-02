;=============================================================================
; Lab9_7.ASM  -  Laboratornaya rabota N9, punkt 7
;
; Zaprashivaem zaderzhku i chastotu avtopovtora i ustanavlivaem ih.
; Komanda 0F3h, vtoroj bajt:
;   bity 6-5 = kod zaderzhki (0:250ms, 1:500ms, 2:750ms, 3:1000ms),
;   bity 4-0 = kod chastoty (0:30 znakov/s ... 31:2 znaka/s).
; Pod /dNOWAIT vvod ne trebuetsja: berutsja kod zaderzhki 0 i chastoty 0
; (250 ms, 30 znakov/s) - chtoby proverit sam protokol obmena.
;
; Sborka: tasm /zi /dNOWAIT Lab9_7.ASM ; tlink /v /t Lab9_7
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        mov  dx,offset MsgHead
        call PrintStr

IFDEF NOWAIT
        mov  byte ptr [DelayC],0
        mov  byte ptr [RateC],0
        mov  dx,offset MsgNowait
        call PrintStr
ELSE
        mov  dx,offset MsgAskDelay
        call PrintStr
        call ReadNum
        mov  [DelayC],al
        mov  dx,offset MsgAskRate
        call PrintStr
        call ReadNum
        mov  [RateC],al
ENDIF

        mov  al,[DelayC]           ; parametr = (zaderzhka<<5) | chastota
        and  al,3
        mov  cl,5
        shl  al,cl
        mov  ah,[RateC]
        and  ah,1Fh
        or   al,ah
        mov  [Param],al

        mov  dx,offset MsgParam
        call PrintStr
        mov  al,[Param]
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

        mov  al,[Param]
        call SetRate

        mov  dx,offset MsgAck
        call PrintStr
        cmp  byte ptr [AckRes],0
        je   .no
        mov  dx,offset MsgAckOk
        jmp  .prA
.no:    mov  dx,offset MsgAckNo
.prA:    call PrintStr
        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; ReadNum: vvod chisla s klaviatury (cifry i Enter), rezultat v AL
;-----------------------------------------------------------------------------
ReadNum:
        mov  dx,offset InBuf
        mov  ah,0Ah
        int  21h
        mov  cl,[InBuf+1]          ; skolko simvolov vveli
        xor  ch,ch
        xor  ax,ax
        mov  si,offset InBuf+2
        jcxz .done
.next:  mov  bl,[si]
        cmp  bl,30h
        jb   .done
        cmp  bl,39h
        ja   .done
        sub  bl,30h
        mov  dx,10
        mul  dx
        xor  bh,bh
        add  ax,bx
        inc  si
        loop .next
.done:  ret

;-----------------------------------------------------------------------------
; SetRate: AL = parametr avtopovtora, otpravljaem 0F3h + parametr
;-----------------------------------------------------------------------------
SetRate:
        push cx
        mov  [Param],al
        mov  byte ptr [AckRes],0
        cli
        mov  cx,0FFFFh
.in1:   in   al,64h
        test al,02h
        jz   .send1
        loop .in1
        jmp  .Out
.send1: mov  al,0F3h
        out  60h,al
        mov  cx,0FFFFh
.out1:  in   al,64h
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
.send2: mov  al,[Param]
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
        ret

InBuf   DB 6,0,8 DUP(0)
DelayC  DB 0
RateC   DB 0
Param   DB 0
AckRes  DB 0

MsgHead     DB 13,10,"autorepeat: command 0F3h + (delay<<5)|rate",13,10,"$"
MsgNowait   DB "[NOWAIT] default: delay code 0 (250 ms), rate code 0 (30/s)",13,10,"$"
MsgAskDelay DB 13,10,"delay code 0..3 (0=250ms,1=500,2=750,3=1000): $"
MsgAskRate  DB 13,10,"rate code 0..31 (0=30/s ... 31=2/s): $"
MsgParam    DB "param byte=$"
MsgAck      DB "ACK=$"
MsgAckOk    DB "0FAh (ok)",13,10,"$"
MsgAckNo    DB "no answer (emulator did not accept command)",13,10,"$"
MsgEol      DB 13,10,"$"
MsgDone     DB "DONE",13,10,"$"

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
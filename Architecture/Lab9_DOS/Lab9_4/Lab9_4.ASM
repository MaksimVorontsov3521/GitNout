.286
.MODEL TINY
.CODE
ORG 100h

Start:
        mov  ax,3509h
        int  21h
        mov  word ptr [OldVec],bx
        mov  word ptr [OldVec+2],es

        mov  dx,offset MsgHead
        call PrintStr
        mov  dx,offset MsgVecBefore
        call PrintStr
        call ShowVec

        mov  ax,2509h              
        mov  dx,offset KbdIsr
        int  21h

MainLoop:
        mov  al,[RingHead]
        cmp  al,[RingTail]
        je   CheckExit
        mov  bl,[RingTail]
        xor  bh,bh
        mov  al,[RingBuf+bx]      
        inc  byte ptr [RingTail]
        and  byte ptr [RingTail],0Fh
        mov  dx,offset MsgScan
        call PrintStr
        call PrintHexByte
        
        mov  bl,[RingTail]
        xor  bh,bh
        mov  al,[RingBuf+bx]
        inc  byte ptr [RingTail]
        and  byte ptr [RingTail],0Fh
        mov  dx,offset MsgFlags
        call PrintStr
        call PrintHexByte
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
        mov  ah,00h
        call PutPair                
        mov  al,1Eh
        mov  ah,02h
        call PutPair                
        mov  al,1Eh
        mov  ah,04h
        call PutPair                
        mov  al,1Eh
        mov  ah,08h
        call PutPair                
        mov  byte ptr [ExitFlag],1
ENDIF
        jmp  MainLoop

Finish:
        mov  ax,2509h              
        mov  dx,word ptr [OldVec]
        push word ptr [OldVec+2]
        pop  ds
        int  21h
        push cs
        pop  ds
        mov  dx,offset MsgVecAfter
        call PrintStr
        call ShowVec
        mov  dx,offset MsgDone
        call PrintStr
        call PauseEnter            
        mov  ax,4C00h
        int  21h

ShowVec:                           
        push ax
        push bx
        push es
        mov  ax,3509h
        int  21h
        mov  ax,es
        call PrintHex16
        mov  dl,3Ah
        mov  ah,02h
        int  21h
        mov  ax,bx
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr
        pop  es
        pop  bx
        pop  ax
        ret

PutPair:                           
        push bx
        push ax
        mov  bl,[RingHead]
        xor  bh,bh
        pop  ax
        mov  [RingBuf+bx],al
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
        mov  bl,[RingHead]
        xor  bh,bh
        mov  [RingBuf+bx],ah
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
        pop  bx
        ret

KbdIsr:
        push ax
        push bx
        push ds
        in   al,60h
        mov  bx,cs
        mov  ds,bx
        cmp  al,01h
        jne  .Keep
        mov  byte ptr [ExitFlag],1
.Keep:
        mov  bl,[RingHead]
        xor  bh,bh
        mov  [RingBuf+bx],al
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
        mov  bl,[RingHead]
        xor  bh,bh
        push es
        push 40h                   
        pop  es
        mov  al,es:[17h]
        pop  es
        mov  [ShiftFlags],al
        mov  [RingBuf+bx],al
        inc  byte ptr [RingHead]
        and  byte ptr [RingHead],0Fh
        pop  ds
        pop  bx
        pop  ax
        pushf                      
        call dword ptr [OldVec]
        iret

RingHead  DB 0
RingTail  DB 0
ExitFlag  DB 0
Injected  DB 0
ShiftFlags DB 0
RingBuf   DB 16 DUP(0)
OldVec    DD 0

MsgHead       DB 13,10,"int 09h hook: scan code + shift flags on each IRQ1",13,10,"$"
MsgVecBefore  DB "vector 09h before=$"
MsgVecAfter   DB "vector 09h after =$"
MsgScan       DB "IRQ1: scan=$"
MsgFlags      DB "  flags=$"
MsgInject     DB 13,10,"[NOWAIT] synthetic IRQ1 events:",13,10,"$"
MsgEol        DB 13,10,"$"
MsgDone       DB 13,10,"vector 09h restored, DONE",13,10,"$"
MsgPauseEnter DB 13,10,"--- Press Enter to Continue ---",13,10,"$"

PauseEnter PROC
IFNDEF NOWAIT
        push ax
        push dx
        mov  dx,offset MsgPauseEnter
        mov  ah,09h
        int  21h
@@wait_enter:
        xor  ax,ax
        int  16h
        cmp  al,0Dh
        jne  @@wait_enter
        pop  dx
        pop  ax
ENDIF
        ret
PauseEnter ENDP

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

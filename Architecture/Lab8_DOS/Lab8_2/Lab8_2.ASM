.286
.MODEL TINY
.CODE
        ORG 100h

Start:
        mov  ax,3501h              
        int  21h
        mov  OldOfs,bx
        mov  OldSeg,es

        mov  ax,2501h              
        mov  dx,offset DbgHandler
        int  21h

        mov  StepCount,0
        mov  dx,offset MsgHead
        call PrintStr

        xor  ax,ax                 

        pushf                      
        push offset Finish
        pushf                      
        pop  dx
        or   dh,01h                
        push dx
        push cs                    
        push offset Thread         
        iret                       

Finish:
        popf                       
        mov  ResAX,ax

        mov  ax,2501h              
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
        call PauseEnter            

        mov  ax,4C00h
        int  21h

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

        mov  ax,[bp+14]            
        cmp  ax,offset Finish
        je   .Stop                 

        inc  StepCount
        mov  dx,offset MsgAx       
        call PrintStr
        mov  ax,[bp+12]            
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr

IFNDEF NOWAIT
        sti                        
        mov  ah,00h
        int  16h
        cli
ENDIF
        jmp  .Done

.Stop:
        and  word ptr [bp+18],0FEFFh   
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




Thread:
        add  ax,1
        add  ax,2
        ret                        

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

StepCount DW 0
ResAX     DW 0
OldOfs    DW 0
OldSeg    DW 0

MsgHead  DB 13,10,"Debugger: vector 01h, prints AX after each instruction",13,10,"$"
MsgAx    DB "AX=$"
MsgEol   DB 13,10,"$"
MsgSum   DB 13,10,"--- summary ---",13,10,"Steps = $"
MsgAxIs  DB "  AX=$"
MsgCheck DB 13,10,"Check: add ax,1 -> AX=0001
MsgDone  DB "DONE",13,10,"$"
MsgPauseEnter DB 13,10,"--- Press Enter to Continue ---",13,10,"$"

        END Start

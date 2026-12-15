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

        
        mov  al, 75h
        mov  ah, 35h                    
        int  21h
        mov  word ptr Old75, bx
        mov  word ptr Old75 + 2, es
        mov  dx, offset ISR75
        mov  al, 75h
        mov  ah, 25h                    
        int  21h
        ShowS MsgInst
        mov  ax, cs
        call Phex16
        ShowS MsgColon
        mov  ax, offset ISR75
        call Phex16
        ShowS MsgCr

        
        fstcw CWsave                    
        mov  ax, CWsave
        and  ax, 0FFFBh                 
        mov  CWunm, ax
        fldcw CWunm
        ShowS MsgCw
        mov  ax, CWsave
        call Phex16
        ShowS MsgArrow
        mov  ax, CWunm
        call Phex16
        ShowS MsgHCr

        
        fild word ptr OneI
        fild word ptr ZeroI
        fdivp                           
        fwait                           
        fstsw SWv
        ShowS MsgSw
        call PrintSW
        mov  ax, SWv
        call DecodeClass
        ShowS MsgClass
        call ShowCls

        
        ShowS MsgCnt0
        mov  al, byte ptr Hcnt
        mov  dl, al
        call Pnib
        ShowS MsgNote
        int  75h                        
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

        
        push ds
        lds  dx, Old75                  
        mov  al, 75h
        mov  ah, 25h
        int  21h
        pop  ds
        finit                           
IFNDEF NOWAIT
        ShowS MsgPause
        mov  ah, 00h
        int  16h
ENDIF
        mov  ax, 4C00h
        int  21h


ISR75 PROC
        push ax bx
        inc  word ptr Hcnt
        fldcw CWsave                    
        fstsw SW75v                     
        mov  ax, SW75v                  
        call DecodeClass
        mov  CL75v, bx
        fclex                           
        mov  al, 20h
        out  20h, al                    
        pop  bx ax
        iret
ISR75 ENDP


DecodeClass PROC
        push ax cx si
        mov  DCw, ax
        lea  si, PrioBits
        xor  bx, bx
L_dc:   mov  cl, byte ptr [bx + si]
        mov  ax, DCw
        shr  ax, cl
        test al, 1
        jnz  L_dc_end                   
        inc  bx
        cmp  bx, 7
        jb   L_dc
L_dc_end:
        pop  si cx ax
        ret
DecodeClass ENDP

ShowCls PROC                          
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

Pnib PROC                             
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


Old75   DD  ?                         
CWsave  DW  ?                         
CWunm   DW  ?                         
SWv     DW  ?                         
SW75v   DW  ?                         
CL75v   DW  ?                         
DCw     DW  ?                         
Hcnt    DW  ?                         
OneI    DW  1
ZeroI   DW  0
PrioBits DB 6, 0, 2, 1, 3, 4, 5       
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

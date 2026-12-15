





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

IFDEF NOWAIT                    
        lea  dx, FName
        mov  ax, 3D00h          
        int  21h
        jc   L_useDefault
        mov  bx, ax
        lea  dx, Line + 2
        mov  ah, 3Fh
        mov  cx, 80
        int  21h
        mov  byte ptr Line + 1, al      
        mov  ah, 3Eh
        int  21h                        
        mov  byte ptr Line, 80
        jmp  L_close_line
L_useDefault:                           
        lea  si, DefLine
        lea  di, Line + 2
        mov  cx, DefLen
        rep  movsb
        mov  byte ptr Line, 80
        mov  byte ptr Line + 1, DefLen
ELSE
        ShowS MsgPrompt
        mov  byte ptr Line, 80
        mov  byte ptr Line + 1, 0
        lea  dx, Line
        mov  ah, 0Ah
        int  21h
ENDIF

L_close_line:
        lea  si, Line + 2
        mov  al, Line + 1
        mov  ah, 0
        add  si, ax
        mov  byte ptr [si], 0   
        mov  EndPtr, si
        lea  si, Line + 2

        
        call ParseNum
        fstp tbyte ptr NumA
        ShowS MsgA
        fld  tbyte ptr NumA
        call Pfloat
        call ParseNum
        fstp tbyte ptr NumB
        ShowS MsgB
        fld  tbyte ptr NumB
        call Pfloat
        call ParseNum
        fstp tbyte ptr NumC
        ShowS MsgC
        fld  tbyte ptr NumC
        call Pfloat

        
        
        finit
        fld  tbyte ptr NumA
        fld  tbyte ptr NumB
        fld  tbyte ptr NumC
        fstsw SWv
        ShowS MsgSw
        mov  ax, SWv
        call Phex16
        ShowS MsgTop
        mov  ax, SWv
        mov  cl, 11
        shr  ax, cl
        and  al, 7
        mov  dl, al
        call Pnib
        ShowS MsgCr
        faddp                   
        faddp                   
        ShowS MsgSum
        call Pfloat
        ShowS MsgCr

        
        ShowS MsgHead2
        mov  word ptr CWt, 007Fh        
        call MantPC
        mov  word ptr CWt, 037Fh        
        call MantPC

IFNDEF NOWAIT
        ShowS MsgPause
        mov  ah, 00h
        int  16h
ENDIF
        mov  ax, 4C00h
        int  21h




MantPC PROC
        fldcw CWt
        ShowS MsgCwLbl
        mov  ax, CWt
        call Phex16
        ShowS MsgCr
        fild dword ptr Ten8             
        fld1
        faddp
        fild dword ptr Ten8
        fsubp                           
        ShowS MsgM1
        call Pfloat
        ShowS MsgCr
        fild dword ptr Ten8
        fild word ptr OneI
        fild word ptr CentI
        fdivp                           
        faddp
        fild dword ptr Ten8
        fsubp                           
        ShowS MsgM2
        call Pfloat
        ShowS MsgCr
        ret
MantPC ENDP





ParseNum PROC
        mov  word ptr SignFlag, 0
        mov  word ptr IntP, 0
        mov  word ptr Frac, 0
        mov  word ptr Scale, 1
L_pn_skip:
        cmp  si, EndPtr
        jb   L_pn_go
        jmp  near ptr L_pn_build        
L_pn_go:
        mov  al, [si]
        cmp  al, 20h
        je   L_pn_adv
        cmp  al, 09h
        je   L_pn_adv
        cmp  al, 0Dh
        je   L_pn_adv
        cmp  al, 0Ah
        je   L_pn_adv
        jmp  L_pn_sign
L_pn_adv:
        inc  si
        jmp  L_pn_skip
L_pn_sign:
        cmp  al, 2Dh                    
        jne  L_pn_plus
        mov  word ptr SignFlag, 1
        inc  si
        jmp  L_pn_int
L_pn_plus:
        cmp  al, 2Bh                    
        jne  L_pn_int
        inc  si
L_pn_int:
        cmp  si, EndPtr
        jb   L_pn_go_i
        jmp  near ptr L_pn_dot
L_pn_go_i:
        mov  al, [si]
        cmp  al, 30h
        jb   L_pn_dot
        cmp  al, 39h
        ja   L_pn_dot
        and  al, 0Fh
        mov  bx, ax
        mov  bh, 0
        mov  ax, word ptr IntP
        mov  cx, 10
        mul  cx
        add  ax, bx
        mov  word ptr IntP, ax
        inc  si
        jmp  L_pn_int
L_pn_dot:
        cmp  al, 2Eh                    
        jne  L_pn_build
        inc  si
L_pn_frac:
        cmp  si, EndPtr
        jb   L_pn_go_f
        jmp  near ptr L_pn_build
L_pn_go_f:
        mov  al, [si]
        cmp  al, 30h
        jb   L_pn_build
        cmp  al, 39h
        ja   L_pn_build
        and  al, 0Fh
        mov  bx, ax
        mov  bh, 0
        mov  ax, word ptr Frac
        cmp  ax, 6553
        ja   L_pn_fskip                 
        mov  cx, 10
        mul  cx
        add  ax, bx
        mov  word ptr Frac, ax
        mov  ax, word ptr Scale
        cmp  ax, 6553
        ja   L_pn_fskip
        mov  cx, 10
        mul  cx
        mov  word ptr Scale, ax
L_pn_fskip:
        inc  si
        jmp  L_pn_frac
L_pn_build:
        fild word ptr Frac              
        fild word ptr Scale             
        fdivp                           
        fild word ptr IntP
        faddp                           
        cmp  word ptr SignFlag, 0
        je   L_pn_ret
        fchs
L_pn_ret:
        ret
ParseNum ENDP






Pfloat PROC
        push si                         
        fild dword ptr Ten8
        fmulp                           
        fistp dword ptr MIC             
        mov  ax, word ptr MIC
        mov  dx, word ptr MIC + 2
        test dx, 8000h
        jz   L_pf_pos
        mov  dl, 2Dh                    
        mov  ah, 02h
        int  21h
        mov  ax, word ptr MIC
        mov  dx, word ptr MIC + 2
        not  ax
        not  dx
        add  ax, 1
        adc  dx, 0
L_pf_pos:
        mov  word ptr MIC, ax           
        mov  word ptr MIC + 2, dx
        lea  di, DigBuf + 11
        mov  si, 10
        mov  bx, 0                      
L_pf_div:
        mov  ax, word ptr MIC           
        mov  dx, word ptr MIC + 2
        mov  cx, ax                     
        mov  ax, dx
        xor  dx, dx
        div  si                         
        xchg ax, cx                     
        div  si                         
        mov  word ptr MIC, ax
        mov  word ptr MIC + 2, cx
        add  dl, 30h
        dec  di
        mov  [di], dl
        inc  bx
        cmp  word ptr MIC + 2, 0
        jne  L_pf_div
        cmp  word ptr MIC, 0
        jne  L_pf_div
L_pf_pad:
        cmp  bx, 9
        jae  L_pf_pr
        dec  di
        mov  byte ptr [di], 30h
        inc  bx
        jmp  L_pf_pad
L_pf_pr:
        mov  si, bx
        sub  si, 8                      
        jns  L_pf_int
        xor  si, si
L_pf_int:
        or   si, si
        jz   L_pf_dot
        mov  dl, [di]
        mov  ah, 02h
        int  21h
        inc  di
        dec  si
        jmp  L_pf_int
L_pf_dot:
        mov  dl, 2Eh                    
        mov  ah, 02h
        int  21h
        mov  cx, 8
L_pf_fr:
        mov  dl, [di]
        mov  ah, 02h
        int  21h
        inc  di
        loop L_pf_fr
        pop  si
        ret
Pfloat ENDP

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




NumA      DB  10 DUP(?)         
NumB      DB  10 DUP(?)
NumC      DB  10 DUP(?)
SignFlag  DW  ?
IntP      DW  ?                 
Frac      DW  ?                 
Scale     DW  ?                 
SWv       DW  ?                 
CWt       DW  ?                 
MIC       DD  ?                 
DigBuf    DB  12 DUP(?)
Ten8      DD  100000000         
OneI      DW  1
CentI     DW  100
Line      DB  84 DUP(?)         
EndPtr    DW  ?
DefLen    EQU 16
DefLine   DB  16h, 2Eh, 30h, 32h, 20h, 33h, 2Eh, 35h, 20h, 2Dh, 30h, 2Eh, 31h, 32h, 35h, 0Dh
FName     DB  64h, 3Ah, 5Ch, 69h, 6Eh, 2Eh, 74h, 78h, 74h, 0    

MsgHead   DB  '--- 1) THREE NUMBERS INTO FPU, SUM ---',13,10,'$'
MsgPrompt DB  '  enter three numbers separated by spaces: ','$'
MsgA      DB  '  A = ','$'
MsgB      DB  13,10,'  B = ','$'
MsgC      DB  13,10,'  C = ','$'
MsgSw     DB  13,10,'  SW after three FLD = ','$'
MsgTop    DB  'h   TOP = ','$'
MsgSum    DB  '  A + B + C = ','$'
MsgHead2  DB  13,10,'--- 2) MANTISSA WIDTH LIMIT ---',13,10,'$'
MsgCwLbl  DB  '  CW = ','$'
MsgM1     DB  '    (1.0e8 + 1.00) - 1.0e8 = ','$'
MsgM2     DB  '    (1.0e8 + 0.01) - 1.0e8 = ','$'
MsgCr     DB  13,10,'$'
MsgPause  DB  13,10,'>>> Press any key to finish... ','$'

END START

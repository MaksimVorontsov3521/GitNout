.286
.MODEL TINY
.CODE
ORG 100h

Start:
        jmp  Interact

SubCore:
        cmp  al,1Eh
        jne  .scNotA
        mov  al,30h
        jmp  .scMakeB
.scNotA:
        cmp  al,9Eh
        jne  .scNotRelA
        stc
        ret
.scNotRelA:
        cmp  al,30h
        jne  .scNotB
.scMakeB:
        call BuildWord
        call RingPut
        stc
        ret
.scNotB:
        cmp  al,0B0h
        jne  .scForeign
        stc
        ret
.scForeign:
        clc
        ret

BuildWord:
        push bx
        mov  bl,ds:[17h]
        mov  al,62h
        test bl,08h
        jz   .bwNotAlt
        mov  al,00h
        jmp  .bwDone
.bwNotAlt:
        test bl,04h
        jz   .bwNotCtrl
        mov  al,02h
        jmp  .bwDone
.bwNotCtrl:
        mov  ah,bl
        and  ah,41h
        cmp  ah,40h
        je   .bwUpper
        cmp  ah,01h
        je   .bwUpper
        jmp  .bwDone
.bwUpper:
        mov  al,42h
.bwDone:
        mov  ah,30h
        pop  bx
        ret

RingPut:
        push bx
        push si
        mov  bx,ds:[1Ch]
        mov  si,bx
        add  si,2
        cmp  si,3Eh
        jb   .rpOk
        mov  si,1Eh
.rpOk:
        cmp  si,ds:[1Ah]
        je   .rpFull
        mov  [bx],ax
        mov  ds:[1Ch],si
.rpFull:
        pop  si
        pop  bx
        ret

New09:
        push ax
        push ds
        mov  ax,40h
        mov  ds,ax
        in   al,60h
        call SubCore
        pop  ds
        jc   .n9Handled
        pop  ax
        jmp  dword ptr cs:[Old09]
.n9Handled:
        mov  al,20h
        out  20h,al
        pop  ax
        iret

New08:
        inc  word ptr cs:[EntryCnt]
        cmp  word ptr cs:[EntryCnt],100
        jb   .n8Suppress
        mov  word ptr cs:[EntryCnt],0
        jmp  dword ptr cs:[Old08]
.n8Suppress:
        push ax
        mov  al,20h
        out  20h,al
        pop  ax
        iret

Old08      DD 0
Old09      DD 0
EntryCnt   DW 0

Install:
        cli
        mov  ax,3508h
        int  21h
        mov  word ptr [Old08],bx
        mov  word ptr [Old08+2],es
        mov  ax,3509h
        int  21h
        mov  word ptr [Old09],bx
        mov  word ptr [Old09+2],es
        mov  ax,2508h
        mov  dx,offset New08
        int  21h
        mov  ax,2509h
        mov  dx,offset New09
        int  21h
        sti
        ret

ResidentEnd:

Interact:
        mov  dx,offset M_HeadI
        call PrintStr
        call Install
        mov  dx,offset M_Ok09
        call PrintStr
        mov  dx,offset M_Ok08
        call PrintStr
        mov  dx,offset M_How
        call PrintStr
        mov  dx,offset ResidentEnd
        add  dx,15
        shr  dx,4
        mov  ax,3100h
        int  21h

PrintStr:
        push ax
        mov  ah,09h
        int  21h
        pop  ax
        ret

M_HeadI  DB "KR7: TSR ustanovlen",13,10,"$"
M_Ok09   DB "  INT 09h -> New09: A pechataetsja kak B",13,10,"$"
M_Ok08   DB "  INT 08h -> New08: 99 tikov iz 100 gasjatsja",13,10,"$"
M_How    DB "  Naberte a, Shift+A, s, Enter. Ctrl+Alt+Del - perezagruzka.",13,10,"$"

        END Start
